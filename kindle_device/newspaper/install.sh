#!/bin/sh
# Run once over SSH on the Kindle:  sh /mnt/us/newspaper/install.sh
set -e
chmod +x /mnt/us/newspaper/newspaper.sh

mntroot rw
CRON=/etc/crontab/root
sed -i '/newspaper.sh/d' "$CRON"
# Check every 30 minutes (only redraws if the paper changed); full redraw each morning.
echo '*/30 * * * * /mnt/us/newspaper/newspaper.sh' >> "$CRON"
echo '45 5 * * * /mnt/us/newspaper/newspaper.sh force' >> "$CRON"
# Optional: stop Amazon firmware updates wiping the jailbreak
[ -d /etc/uks ] && mv /etc/uks /etc/uks.disabled && echo "Firmware updates disabled"
mntroot ro

/etc/init.d/cron restart
/mnt/us/newspaper/newspaper.sh force && echo "Done - the paper should be on screen."
