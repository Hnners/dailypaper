# Kindle Paper

A daily house newspaper for an old Kindle 4 (model D01100). Each morning a Home Assistant add-on builds a 600×800 front page with the weather, today's diary, the next few days, house notes (energy, car, M.A.S.H. jobs, shopping list) and BBC headlines. The jailbroken Kindle fetches the page and shows it.

```
Home Assistant add-on ──05:30 builds──▶ kindle.png  ◀──wget every 30 min── Kindle 4 (cron + eips)
   │  calendar, weather, sensors, todo                    sends its battery % back
   └─ BBC RSS                                              → sensor.kindle_paper_battery
```

---

## Part 1: Home Assistant

### 1. Install the add-on
1. The repo is `https://github.com/Hnners/dailypaper`.
2. In HA go to **Settings → Add-ons → Add-on Store → ⋮ → Repositories**, add the repo URL, then install **Kindle Paper**.
   (Alternatively, copy the `kindle_paper` folder into `/addons/` with the Samba or SSH add-on. It then appears under *Local add-ons*.)
3. Start it and click **Open Web UI**. You'll see a preview of today's paper and a **Print a fresh edition now** button.

The first build takes a minute while it installs Pillow.

### 2. Add your Google Calendar to HA
HA's Google Calendar integration needs your own Google Cloud OAuth credentials (one-off, about 10 minutes):
1. Follow HA's guide: **Settings → Devices & services → Add integration → Google Calendar**. It links to the steps for creating a Google Cloud project, enabling the *Google Calendar API* and creating an OAuth client of type **TVs and Limited Input devices**.
2. Paste the client ID and secret into HA, then approve access with the code it shows.
3. Each calendar becomes a `calendar.*` entity.

The add-on uses **every calendar automatically** except those in `exclude_calendars` (the Roomba schedule is already excluded). To use only some calendars, list them under `calendars`. To tag whose event it is, add entries to `calendar_labels`, e.g. `{entity: calendar.gabbie_work, label: Gabbie}`.

### 3. Configure (Add-on → Configuration)
Your sensors are already filled in: Solis energy and battery, I-Pace, `sensor.mash_*` jobs due within 30 days, and the shopping list. Other options you may want to change:

| Option | What it does |
|---|---|
| `title` | Masthead name |
| `edition_times` | When the paper is built (default `05:30`). Add more times to update during the day |
| `news_feeds` | RSS feeds. For local news, add your BBC region feed, e.g. `https://feeds.bbci.co.uk/news/england/<region>/rss.xml` |
| `house.extra` | Extra lines from any entity, e.g. `{label: Bins, entity: sensor.next_bin, template: "{state}"}` |

You can also rebuild from an automation: `rest_command` → `http://<HA-IP>:8099/generate`.

---

## Part 2: The Kindle 4

> Back up your Kindle's files before starting. Jailbreaking is at your own risk.

### 1. Jailbreak
This works on firmware **4.0.0 to 4.1.4**. Check yours under *Menu → Settings → Menu → Device Info*.
1. Download the K4 jailbreak from the MobileRead thread linked at <https://kindlemodding.org/jailbreaking/Legacy/K4-Jailbreak/> (or <https://wiki.mobileread.com/wiki/Kindle4NTHacking>).
2. Unzip it and copy `data.tar.gz`, `ENABLE_DIAGS` and the `diagnostic_logs` folder to the root of the Kindle's USB drive. Eject.
3. Restart the Kindle (*Menu → Settings → Menu → Restart*). It boots into **diagnostics**.
4. Choose **D) Exit, Reboot or Disable Diags → R) Reboot System → Q) To continue**. When it mentions "FW Left", press **left** on the 5-way pad.
5. After about 20 seconds it reboots normally. A book called **"You are Jailbroken"** means it worked.

### 2. Install USBNetwork (SSH)
1. From the USBNetwork thread (<https://www.mobileread.com/forums/showthread.php?t=88004>), get `kindle-usbnetwork-*-k4.zip` and follow its `README_FIRST.txt` to install.
2. In `usbnet/etc/config` set `K3_WIFI="true"` and `K3_WIFI_SSHD_ONLY="true"`, and create an empty file `usbnet/auto` so SSH starts on boot.
3. The Kindle's dropbear is too old for ed25519 keys. Make an RSA key (`ssh-keygen -t rsa -b 2048 -f ~/.ssh/id_rsa_kindle`), put the `.pub` line in `usbnet/etc/authorized_keys`, unplug, restart, then connect with `ssh -i ~/.ssh/id_rsa_kindle -o PubkeyAcceptedAlgorithms=+ssh-rsa -o HostKeyAlgorithms=+ssh-rsa root@<kindle-ip>`. SSH only runs while the Kindle is **not** plugged in as a USB drive.

### 3. Install the newspaper script
1. With the Kindle on USB, copy the `kindle_device/newspaper` folder to the Kindle drive root, so you have `/mnt/us/newspaper/newspaper.sh`.
2. Check `URL` in `newspaper.sh` points at your HA's IP (currently `http://192.168.1.183:8099/kindle.png`). Use the IP, because the Kindle can't resolve `.local` names.
3. Eject, SSH in and run:
   ```sh
   sh /mnt/us/newspaper/install.sh
   ```
   This adds two cron jobs (check every 30 min, forced redraw at 05:45), disables firmware updates so the jailbreak survives, and draws the first paper.

### Tips
- **Power:** keep it on a **wall USB charger**. With the screensaver off, Wi-Fi stays on and the battery lasts only a few days. A computer's USB port will put it into USB-drive mode.
- The script stops the Kindle's own UI (the "framework") so its status bar doesn't draw over the paper. The buttons do nothing while it's stopped. Run `reboot` to get the normal Kindle back temporarily: the next scheduled run stops the UI again.
- Logs are in `/mnt/us/newspaper/newspaper.log`.
- `sensor.kindle_paper_battery` appears in HA after the first fetch. It's useful for a "Kindle unplugged" alert.
- To undo: remove the two `newspaper.sh` lines from `/etc/crontab/root` (after `mntroot rw`), and run `lipc-set-prop com.lab126.powerd preventScreenSaver 0`.

Fonts: UnifrakturMaguntia, PT Serif, Oswald and Playfair Display (SIL Open Font License).
