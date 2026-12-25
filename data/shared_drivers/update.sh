#!/bin/sh
# Download the latest drivers from GitHub and install them over the old ones.
# Run ON THE PI (works from a phone/iPad SSH app, no computer needed):
#   sh /data/shared_drivers/update.sh
# config.ini is not part of the download, so your settings are kept.
# Services that are running are restarted afterwards.

set -e

# run from a copy: this file is replaced while it runs (sh reads a script as it goes)
case "$0" in
    /tmp/*) ;;
    *) cp "$0" /tmp/venusosmods-update.sh && exec sh /tmp/venusosmods-update.sh "$@" ;;
esac

REPO=mich-crypto/Venusosmods
TMP=/tmp/venusosmods-update

# only the Pi's files (dist/pi.tar.gz, ~0.4 MB) at the newest commit; the whole repository (24 MB: firmware,
# hardware, the app) only if that fails
fetch() {
    if command -v wget >/dev/null 2>&1; then wget -q -T 60 -O "$2" "$1" && return 0; fi
    command -v curl >/dev/null 2>&1 && curl -fsSL -m 300 -o "$2" "$1"
}
rm -rf "$TMP"
mkdir -p "$TMP"
T0=$(date +%s)
SHA=$( (wget -q -T 10 -O - https://api.github.com/repos/$REPO/commits/master 2>/dev/null \
        || curl -fsSL -m 10 https://api.github.com/repos/$REPO/commits/master 2>/dev/null) \
      | sed -n 's/.*"sha": *"\([0-9a-f]\{40\}\)".*/\1/p' | head -n 1)
echo "Downloading the Venus OS mods${SHA:+ (${SHA%"${SHA#???????}"})} ..."
if fetch "https://raw.githubusercontent.com/$REPO/${SHA:-master}/dist/pi.tar.gz" "$TMP/pi.tar.gz" \
        && tar -xzf "$TMP/pi.tar.gz" -C "$TMP" && [ -f "$TMP/data/shared_drivers/web_ui.py" ]; then
    SRC=$TMP
else
    echo "The small download did not work: downloading the whole repository (slower)"
    rm -rf "$TMP"; mkdir -p "$TMP"
    fetch "https://github.com/$REPO/archive/refs/heads/master.tar.gz" "$TMP/src.tar.gz"
    tar -xzf "$TMP/src.tar.gz" -C "$TMP"
    SRC=$(ls -d "$TMP"/Venusosmods-*)
fi
echo "Downloaded in $(( $(date +%s) - T0 )) s"

# a full disk would leave half-copied drivers behind: stop here, everything still runs the old version
FREE=$(df -Pk /data 2>/dev/null | awk 'NR==2 {print $4}') || FREE=
if [ -n "$FREE" ] && [ "$FREE" -lt 8192 ]; then
    echo "Not enough space on /data ($FREE kB free, 8192 needed): nothing was changed"
    rm -rf "$TMP"
    exit 1
fi

# the settings are not in the download, but keep a copy next to them in case anything goes wrong
[ -f /data/shared_drivers/config.ini ] && cp -p /data/shared_drivers/config.ini /data/shared_drivers/config.ini.pre-update

cp -r "$SRC/data/shared_drivers" "$SRC/data/etc" /data/
[ -f /data/shared_drivers/config.ini ] || { [ -f /data/shared_drivers/config.ini.pre-update ] && cp -p /data/shared_drivers/config.ini.pre-update /data/shared_drivers/config.ini; }
chmod +x /data/shared_drivers/*.sh /data/shared_drivers/*.py \
         /data/shared_drivers/diagnostics/*.py /data/etc/init.d/*/run /data/etc/init.d/*/log/run
sync                                           # on the card before anything restarts (power cut)
rm -rf "$TMP"
echo "Files updated in /data/shared_drivers and /data/etc/init.d"

# remember which commit this is, for the "update available" check on the settings page
[ -n "$SHA" ] && echo "$SHA" > /data/shared_drivers/.version

# Restart every running driver so it runs the new code: stop it, wait until it is really
# down (a busy driver may take a moment), kill it after 10 s if it still runs, start it again.
# This page (web_ui) last: the update runs in its own session and goes on meanwhile.
restart() {
    s=/service/$1
    svc -d "$s"
    i=0
    while svstat "$s" 2>/dev/null | grep -q ': up'; do
        i=$((i + 1))
        if [ $i -eq 10 ]; then
            pid=$(svstat "$s" | sed -n 's/.*(pid \([0-9]*\)).*/\1/p')
            [ -n "$pid" ] && kill -9 "$pid" 2>/dev/null && echo "$1 did not stop by itself: killed"
        fi
        [ $i -ge 15 ] && break
        sleep 1
    done
    svc -u "$s" && echo "Restarted $1"
}
for svc in /data/etc/init.d/*; do
    name=$(basename "$svc")
    [ "$name" = web_ui ] && continue
    [ -e "/service/$name" ] && restart "$name"
done
[ -e /service/web_ui ] && restart web_ui
echo "Update finished"

# Nothing may stay switched off after this script: a service still down here is started again,
# and the state of each goes into the log. (Only appended: a running older copy of this script
# reads on into the new file, so the lines above must stay as they are.)
sleep 3
for svc in /data/etc/init.d/*; do
    name=$(basename "$svc")
    [ -e "/service/$name" ] || continue
    if ! svstat "/service/$name" 2>/dev/null | grep -q ": up"; then
        svc -u "/service/$name"
        echo "$name was not running: started it"
    fi
    svstat "/service/$name" 2>/dev/null || true
done

# Is the settings page answering again? If not: its state into this log, and it is restarted.
[ -f /data/shared_drivers/after_update.sh ] && sh /data/shared_drivers/after_update.sh || true
