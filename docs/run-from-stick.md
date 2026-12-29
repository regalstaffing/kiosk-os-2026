# Run-from-stick kiosk

The whole kiosk runs from a USB stick. The PC's own drive is never used: its
drivers are not even loaded, so Windows (or the hard-drive kiosk) stays exactly
as it was. Every restart starts a fresh, clean system.

## PC requirements

| | Minimum | Recommended |
| --- | --- | --- |
| USB stick | 4 GB | 8 GB, USB 3 |
| RAM | 2 GB (estimate) | 4 GB (estimate) |
| CPU | Any 64-bit dual core, about 2010 or newer (estimate) | Intel Core i3 4th gen (2013) or newer, or AMD equivalent (estimate) |
| Start-up | UEFI (Secure Boot is fine) or legacy BIOS | Either |

- **Stick (measured):** the image is 3.6 GB, so a true 4 GB stick works, but some
  "4 GB" sticks are a bit smaller: use 8 GB. The stick keeps **two** system copies
  (about 0.85 GB each): the one in use and the last one that worked, for automatic
  roll-back. While an update downloads, a third copy needs room too. The image does
  not grow to fill a bigger stick, so more than 8 GB gives nothing extra.
- **RAM (estimate):** Debian + Chromium use about 1 to 1.5 GB. Everything the kiosk
  writes (including the browser profile) is kept in memory until restart, so it
  needs headroom. Looping videos and heavy sites push use toward 3 GB. The automated
  boot test uses 3 GB.
- **CPU (estimate):** 32-bit PCs can't run it. Sites run fine on old dual cores;
  looping video is the heavy part. Chips from about 2013 on play HD video in hardware,
  older ones may stutter.
- **USB 3:** the system is read from the stick while it runs (it isn't copied into
  memory), so a USB 3 port and stick make start-up and pages faster. USB 2 works.

The RAM and CPU figures are estimates from what the system runs, not yet tested on
real low-end PCs. Minimum PC requirements 2026_11_30 -Aria (Via Claude)

## Make a stick

1. Download `kiosk-os-live.img.xz` from the
   [live-latest release](https://github.com/regalstaffing/kiosk-os-2026/releases/tag/live-latest).
2. Write it to a USB stick (8 GB or larger, see [PC requirements](#pc-requirements); everything on the stick is erased)
   with [balenaEtcher](https://etcher.balena.io/) (it reads the .xz file directly) or Rufus.

## Start a PC from the stick

1. Plug the stick into a back port and turn the PC on.
2. Open the one-time boot menu (Dell: F12, HP: F9, Lenovo: F12) and pick the USB stick.
   To make it permanent, put USB first in the boot order in the BIOS settings.
3. **First start only:** set the admin password. It is saved on the stick (scrambled).
4. The kiosk starts. Wi-Fi: Ctrl+Alt+Shift+A > Wi-Fi (typed again after each restart).

Remove the stick and restart to get the PC's normal system back.

## What is saved on the stick

Only: the admin password (scrambled), the device ID, the group and its last
working settings, the kiosk manager key and the settings it last sent, and the
device settings (sound, microphone, camera, brightness) as plain values, and, when the
manager has usage stats on, the last 31 days of usage counts (`usage.json`). The full
list is `SAVED` in `agent/kiosk-live`. Browser data, logs and Wi-Fi passwords live
in memory and are gone after a restart.

Device settings are saved as checked values in `devices.json`, never as config
files (config files can run programs). At start-up `kiosk-devices.service` checks
them and writes the sound and camera config itself; a value that doesn't check out
is ignored, and an unreadable camera choice turns the camera off.

## Usage stats

When a group's **Usage stats** are switched on in the Kiosk Manager, `kiosk-sessiond` counts each
day's sessions: how many, how long (from the first touch to End session, or to the last touch before
an idle wipe), how they ended (End session button, idle wipe, restart or power off) and the hour they
started, in US Central time. Touches under 10 seconds count as brief touches, not sessions; use of the
admin menu isn't counted. Counts only: nothing typed, no addresses, nothing about who used the kiosk.

Other kinds, each with its own switch in the manager, are read once a minute from small files in
`/proc` and `/sys` (no extra programs): **power** (minutes on, first and last minute on, start-ups,
on between 2 and 4 am = left on overnight), **browser** (times Chromium closed on its own and was
restarted; End session and idle wipes leave a note so they aren't counted), **network** (drops,
minutes without a connection after the first one, average Wi-Fi signal), **admin** (admin menu
logins and wrong passwords, from `/run/kiosk-events`), **stick** (free and total space, once a day)
and **hardware** (peak temperature and memory use). USB sticks don't report wear, so there is no
wear figure. More kinds 2026_12_15 -Aria (Via Claude)

The counts are in `/etc/kiosk/usage.json`, copied to the stick every 2 hours when they change and at
shutdown, and go to the manager with each start-up check-in. A kiosk left on for days also sends them
once a day. Switched off in the manager, the kiosk deletes its counts. Usage stats 2026_12_14 -Aria (Via Claude)

**The clock.** Many office PCs keep their own clock in local time for Windows, so the kiosk used to
start up to 6 hours behind and count sessions on the wrong hours. The kiosk now sets its clock from
the internet (chrony) and, where an office network blocks that, from the Kiosk Manager's time at each
check-in (when it is more than 2 minutes off). It changes only its own clock, never the PC's, so
Windows keeps its time. Nothing is counted until the clock has been checked (or after 15 minutes
without the manager). Counts made before this fix are cleared (`usage.json` without `"v": 2`), on
the kiosk and in the manager. Kiosk clock fix 2026_12_29 -Aria (Via Claude)

## Device settings

Admin menu (Ctrl+Alt+Shift+A) > **Device settings**: pick the speakers and the
microphone, set the volume, turn the camera on or off, and set the screen
brightness. Changes are used right away and kept after a restart.

## Looping videos

`http://127.0.0.1:8099/loop?v=VIDEO&start=S&end=E` is the kiosk's own looping
video page (served by `kiosk-sessiond`): YouTube's player with full screen allowed,
looping from S to E seconds inside one play, so an ad plays at most once. VIDEO is
the 11 characters after `v=` in a YouTube link. Set it as a home page in the Kiosk
Manager with *Add looping video*. Looper websites can't go full screen on the kiosk.

## Updates

GitHub builds a new image when the software changes, and also when Debian has a newer
Chromium or kernel (security fixes): the build watcher checks every 3 hours. Every image
includes Debian's security updates as of its build. Each kiosk checks 3 minutes
after it starts and then every 2 hours, downloads the new version (about 0.85 GB) to a
spare slot on the stick, and starts it at the **next** restart. So a kiosk needs to be
on, with a network, long enough to finish the download (usually 5 to 30 minutes), and
then be restarted once more. If the kiosk is switched off during the download, the
download carries on where it stopped next time.

A new version is on trial until the browser has run for a minute and the Kiosk Manager
has answered a check-in; only then does it become the default. If it fails to start, or
starts but the browser, the screen or the network doesn't work, the next restart brings
back the previous one by itself (it is tried again later). While a version is on trial,
no newer one is downloaded. The boot menu also has "Kiosk (previous version)".
Smarter roll-back and build watcher 2026_12_07 -Aria (Via Claude)

Each check-in tells the Kiosk Manager which version is in each slot, so the manager
can show "downloaded, starts at the next restart" for a kiosk that still runs an old
version. Updates check 2026_12_02 -Aria (Via Claude)

Each step of an update also shows in the kiosk's **Log** in the Kiosk Manager: update
found, downloading (or carrying on), download stopped (and why), downloaded, restarted
into it on trial, installed (kept), and went back to the previous version. `kiosk-live`
notes each step in memory (`/run/kiosk-update-notes`) and `kiosk-checkin report` sends
them right away when the manager can be reached; otherwise they go with a later
check-in. To tell "went back" from "installed" after a restart, the boot settings keep
`tried=VERSION` from the moment an update is set to start until it is kept or the
previous version comes back. GRUB ignores it. Nothing else is written to the stick.
Update activity in the device log 2026_12_14 -Aria (Via Claude)
On the admin console, `kiosk update` fetches the newest version and restarts now;
`kiosk check` shows the versions on the stick.

**Check for updates now (from the Kiosk Manager).** On the Devices page or a kiosk's page, a
manager can ask some or all kiosks to check for a new version straight away, and optionally to
restart into it when nobody is using them. Every 5 minutes (`kiosk-config.timer`, after the
start-up check-in) `kiosk-checkin` reads `GET /api/update-now`: one short list for every kiosk,
cached by Vercel, naming kiosks only by a hash of the request and their manager ID (saved in
`/run/kiosk-checkin.json` at check-in). A matching request made since this start-up runs
`kiosk-live update-now` once. It answers the manager straight away with an update note (shown in the
kiosk's Log): a newer version is out and it is downloading it, it is already downloaded, the kiosk is
up to date, the running version is still on trial, or the update site can't be reached; and whether
it will restart when free. Then it runs the normal update. With "restart when free" it also writes
`/run/kiosk-restart-when-free` (until when, and the request); `kiosk-sessiond` then restarts the
kiosk only if a new version is ready (`/run/kiosk-update-ready`), the browser is on screen, no
session is running and nobody has touched it for 3 minutes, never in the admin menu. Everything in
the list is checked as data; nothing in it is run. Check for updates now 2026_12_18 -Aria (Via Claude)

**Test builds.** A build from any branch other than `usb-live` is published as the
`live-test` release, with an image named `kiosk-os-TEST-<branch>-<version>.img.xz`.
A stick made from it updates only from `live-test`, never from `live-latest`.
Its version starts with `TEST-` (`TEST-20261214-1551-cbec351`), so the Kiosk Manager
shows it as a test build and never counts it as the newest office version.
Re-make it from `kiosk-os-live.img.xz` when testing is over.

## Power cuts

Pulling the plug or a power cut is safe on sticks made from an image built on or
after 2026-12-02: the kiosk never writes to the stick's boot partition (KIOSKEFI),
and writes to the data partition (KIOSKDATA, which has a journal) only when a
setting changes or an update downloads. Older PCs (legacy BIOS) start from the data
partition alone, so even a damaged boot partition can't stop them.

Sticks made before then wrote to the boot partition at every start. A power cut at
the wrong moment could wipe its first sector, and the PC then stops at
`error: unknown filesystem. Entering rescue mode... grub rescue>`. Once the fix is
in `live-latest` these sticks write there only after an update, but **re-make them**
to be fully protected. `kiosk check` in the Text console shows which kind a stick is.

**A stick stuck at `grub rescue>`:** re-make it (the device ID and admin password are
then new). To keep them, repair it on any Linux PC instead (a Linux live USB works):
`sudo sh live/repair-stick.sh /dev/sdX`, where `lsblk -o NAME,SIZE,LABEL` shows the
stick as sdX with KIOSKEFI and KIOSKDATA. It restores the boot partition's first
sector from the spare copy FAT keeps and checks both partitions; if that isn't
enough it says so, and the stick has to be re-made.

Power cuts 2026_12_02 -Aria (Via Claude)

## USB sticks

Only the stick the kiosk started from is allowed. Any other USB stick is blocked.

## Kiosk manager

Once each time it starts up, the kiosk checks in with the kiosk manager at kiosks.regalstaffing.com. (If the network isn't up yet, for example because the Wi-Fi password still has to be typed in, it tries again every 5 minutes until the manager answers.) It sends who it is: its PC ID, model, software and browser versions, and stick ID. In return it gets its group's settings.

- **A new kiosk** shows up in the manager as *New* and keeps the default settings. A manager approves it by saving it on its page or by moving it into a group. Only approved kiosks receive the admin password, and they get it only in its scrambled form.
- **Its key.** The first time a kiosk checks in, it makes its own random key (`/etc/kiosk/manager.key`). The key is kept on the stick, and the manager won't accept that PC with any other key. If a stick is replaced or re-made, use *Forget device* in the manager so the PC can register again.
- **When the manager can't be reached.** A kiosk that has had settings from the manager keeps using the last ones it received. A kiosk that has never reached the manager follows its group file on GitHub, as before.
- **Getting changes.** Changes made in the manager reach a kiosk the next time it starts up. To get them right away, open the admin menu (Ctrl+Alt+Shift+A) and press *Check for settings now*. Kiosks check in only at start-up to keep the manager's database use low.
- **Troubleshooting.** `kiosk check` shows the last check-in. `sudo kiosk-checkin` checks in right away.
