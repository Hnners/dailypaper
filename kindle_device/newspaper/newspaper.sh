#!/bin/sh
# Kindle 4 (D01100): fetch the house newspaper and draw it on screen.
# Run from cron. Pass "force" to redraw even if the image hasn't changed.

# >>> Set this to your Home Assistant's IP address <<<
URL="http://192.168.1.183:8099/kindle.png"

DIR=/mnt/us/newspaper
NEW=$DIR/new.png
CUR=$DIR/current.png
LOG=$DIR/newspaper.log

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"; }

# keep the log small
[ -f "$LOG" ] && [ "$(wc -l < "$LOG")" -gt 500 ] && tail -n 200 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"

# Stop the screensaver (also keeps Wi-Fi up). Resets on reboot, so set it every run.
lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null

# Stop the Kindle UI so its status bar doesn't draw over the paper (it comes back on reboot)
ps | grep -v grep | grep -q "[c]vm" && /etc/init.d/framework stop >/dev/null 2>&1 && sleep 5

# Wait up to ~60s for Wi-Fi
i=0
while [ $i -lt 30 ]; do
    lipc-get-prop com.lab126.wifid cmState 2>/dev/null | grep -q CONNECTED && break
    sleep 2
    i=$((i + 1))
done

BATT=$(lipc-get-prop com.lab126.powerd battLevel 2>/dev/null | tr -dc '0-9')

if ! wget -q -O "$NEW" "$URL?battery=$BATT"; then
    log "fetch failed (wifi state: $(lipc-get-prop com.lab126.wifid cmState 2>/dev/null))"
    rm -f "$NEW"
    exit 1
fi

if [ "$1" = "force" ] || ! cmp -s "$NEW" "$CUR"; then
    mv "$NEW" "$CUR"
    eips -c
    eips -c
    eips -g "$CUR"
    log "drew new edition (battery $BATT%)"
else
    rm -f "$NEW"
fi
