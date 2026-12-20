#!/bin/sh
# Go back to the version that ran before the last update. The settings page saves it in
# /data/venusosmods-previous just before each update; this copies it back and restarts the drivers.
# Run ON THE PI:  sh /data/shared_drivers/rollback.sh
# config.ini and the history in state/ are not touched.

set -e
PREV=${1:-/data/venusosmods-previous}
[ -f "$PREV/shared_drivers/web_ui.py" ] || { echo "No previous version saved in $PREV"; exit 1; }
VER=$(sed -n "s/^VERSION = '\(.*\)'/\1/p" "$PREV/shared_drivers/web_ui.py" | head -n 1)
echo "Going back to ${VER:-the previous version}"
cp -rp "$PREV/shared_drivers/." /data/shared_drivers/
[ -d "$PREV/init.d" ] && cp -rp "$PREV/init.d/." /data/etc/init.d/
chmod +x /data/shared_drivers/*.sh /data/shared_drivers/*.py /data/etc/init.d/*/run /data/etc/init.d/*/log/run 2>/dev/null || true
echo "Files of ${VER:-the previous version} are back in /data/shared_drivers"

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
echo "Back on ${VER:-the previous version}"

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
