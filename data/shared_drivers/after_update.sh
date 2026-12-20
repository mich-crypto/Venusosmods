#!/bin/sh
# Run at the end of update.sh and rollback.sh: is the settings page really answering again?
# If not, what it shows goes into the update log (kept over a reboot), and the page is restarted,
# up to 3 times. Then a reboot is no longer needed to get the page back, and the log says why it hung.

DATA=${VENUS_DATA:-/data}                      # the overrides are for the tests
SVC=${VENUS_SERVICE_DIR:-/service}
LOGS=${VENUS_LOG_DIR:-/var/log}
WAIT=${AFTER_UPDATE_WAIT:-45}                  # seconds the page gets to answer, each try
CONF=$DATA/shared_drivers/config.ini

[ -e "$SVC/web_ui" ] || exit 0                 # the page is not switched on: nothing to check

PORT=$(sed -n '/^\[web\]/,/^\[/s/^port *= *\([0-9]*\).*/\1/p' "$CONF" 2>/dev/null | head -n 1)
PORT=${PORT:-8088}
URL=http://127.0.0.1:$PORT/api/state

# any HTTP answer counts (also "PIN needed"): the server is taking requests
answers() {
    if command -v curl >/dev/null 2>&1; then
        code=$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$URL" 2>/dev/null)
        [ -n "$code" ] && [ "$code" != 000 ] && return 0
    fi
    if command -v wget >/dev/null 2>&1; then
        wget -S -q -T 5 -O /dev/null "$URL" 2>&1 | grep -q 'HTTP/' && return 0
    fi
    return 1
}

wait_answer() {
    i=0
    while [ $i -lt "$WAIT" ]; do
        answers && return 0
        sleep 1
        i=$((i + 1))
    done
    return 1
}

show_state() {
    echo "--- svstat web_ui"
    svstat "$SVC/web_ui" 2>&1
    echo "--- who listens on port $PORT"
    (netstat -tlnp 2>/dev/null || netstat -tln 2>/dev/null) | grep ":$PORT " || echo "(nobody)"
    echo "--- last lines of the page's log"
    tail -n 60 "$LOGS/web_ui/current" 2>/dev/null | (tai64nlocal 2>/dev/null || cat)
    echo "---"
}

if wait_answer; then
    echo "Page answers on port $PORT"
    exit 0
fi
for try in 1 2 3; do
    echo "Page does not answer on port $PORT (try $try of 3): restarting it"
    show_state
    svc -k "$SVC/web_ui"                       # killed; supervise starts it again
    sleep 2
    svstat "$SVC/web_ui" 2>/dev/null | grep -q ': up' || svc -u "$SVC/web_ui"
    if wait_answer; then
        echo "Page answers again"
        exit 0
    fi
done
echo "Page still not answering: a reboot is needed. Please send this log."
show_state
exit 0
