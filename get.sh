#!/bin/sh
# One-command install for Venus OS (Raspberry Pi or any GX device).
#
# Open an SSH session to the device as root (Termius works) and paste:
#
#   wget -qO- https://raw.githubusercontent.com/mich-crypto/Venusosmods/master/get.sh | sh
#
# It downloads the mods, runs a pre-flight check, switches on the settings page and prints
# its address and PIN. Everything else (gas sensor, fridge, water tank, Starlink) is
# added from that page, step by step. Run it again at any time to update: your settings stay.

set -e

[ "$(id -u)" = 0 ] || { echo "Please run this as root (ssh root@<device>)."; exit 1; }
[ -d /data ] || { echo "There is no /data folder: this does not look like Venus OS."; exit 1; }

REPO=mich-crypto/Venusosmods
TMP=/tmp/venusosmods-get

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

# a previous config.ini stays untouched: it is not part of the download
[ -f /data/shared_drivers/config.ini ] && cp -p /data/shared_drivers/config.ini /data/shared_drivers/config.ini.pre-update
cp -r "$SRC/data/shared_drivers" "$SRC/data/etc" /data/
rm -rf "$TMP"
chmod +x /data/shared_drivers/*.sh /data/shared_drivers/*.py /data/shared_drivers/diagnostics/*.py \
         /data/etc/init.d/*/run /data/etc/init.d/*/log/run

# remember the version for the update check on the settings page
[ -n "$SHA" ] && echo "$SHA" > /data/shared_drivers/.version

# switch on the settings page (install.sh restarts it, or the services named). On an update the new files are in
# place already: a FAIL of the pre-flight check (e.g. Bluetooth off) must not stop the restart, or the old version
# keeps running until a reboot. The check still prints what it found.
FORCE=
[ -e /service/web_ui ] && FORCE=--force
sh /data/shared_drivers/install.sh $FORCE "$@" || { [ -n "$FORCE" ] || exit 1; echo "install.sh reported a problem (see above): restarting the services anyway"; }

# An update: every other driver that runs still has the old code in memory until it is restarted (before, only
# a reboot did that: a new page with old drivers). Restarted here like update.sh does; supervise starts them again.
for dir in /data/etc/init.d/*; do
    name=$(basename "$dir")
    case " web_ui $* " in *" $name "*) continue ;; esac
    if svstat "/service/$name" 2>/dev/null | grep -q ': up'; then
        svc -t "/service/$name" && echo "Restarted $name" || true
    fi
done

# Is the settings page answering again? If not, what it shows goes on screen and it is restarted.
[ -f /data/shared_drivers/after_update.sh ] && sh /data/shared_drivers/after_update.sh || true
echo "Installed: Venus OS mods $(sed -n "s/^VERSION = '\([^']*\)'.*/\1/p" /data/shared_drivers/web_ui.py)"
