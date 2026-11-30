# Why the kiosk browses in a normal window, not incognito

Porteus Kiosk keeps applicants private by running the browser in incognito mode. This kiosk gets
the same result a different way: the browser runs a normal window, but its whole profile is
thrown away after every session. Incognito itself is turned off.

No written reason for this choice was found in the commits or pull requests; the reasons below
are what the design does and the usual case for it.

## How a session is wiped

| When | What happens | Where |
| --- | --- | --- |
| The applicant presses **Home** and then **Yes, end my session** | Chromium is closed and started again with an empty profile | `agent/kiosk-sessiond` (End session page), `agent/kiosk-browser` |
| No keyboard, mouse or touch input for `idle_minutes` (6 by default) | Same as above | `agent/kiosk-sessiond`, `[session] idle_minutes` in the group |
| The browser crashes or is closed | `kiosk-browser` deletes the profile before it starts Chromium again | `agent/kiosk-browser` |
| The kiosk service stops, or the PC restarts | systemd deletes the profile folder | `RuntimeDirectory=kiosk` in `system/kiosk.service` |

The profile lives in `/run/kiosk/chromium`, which is in memory (tmpfs), so cookies, sign-ins,
cache and form data are never written to the disk or the stick. On top of that the browser
policy (`policies/kiosk.json`) turns off saved passwords, autofill, browser history, browser
sign-in and sync, and blocks incognito, guest mode and extra profiles, so nobody can open a window
that the wipe doesn't cover.

## Why not incognito

- **Incognito only forgets when the last incognito window closes.** On a kiosk the window never
  closes by itself, so Porteus also relies on restarting the browser after an idle time. The wipe
  is what protects the next person in both systems, and ours throws away the whole profile, not
  just the incognito part of it.
- **Sites behave like on a normal PC.** Incognito blocks third-party cookies, which breaks some
  sign-ins and embedded forms (for example document signing or payroll pages shown inside another
  site).
- **Kiosk settings apply in full.** Start pages, the Home button, the allowed sites list, autoplay
  for the looping videos and the other policies are tested in a normal window.
- **One kind of window only.** With incognito turned off, Ctrl+Shift+N does nothing, so there is
  no second window that could escape the session wipe.

## What is less private than incognito

Nothing stays after a session ends, so the next applicant can't see anything once the session is
wiped. The gaps are the same in both systems, between the moment an applicant walks away and the
wipe:

- If an applicant leaves without pressing **End session**, their pages stay open until the idle
  time runs out (6 minutes by default). Someone who sits down sooner sees them, just as with
  incognito on Porteus.
- A group with `idle_minutes = 0` never wipes on idle. Use 0 only for screens nobody signs in on.
- There is no on-screen countdown before an idle wipe yet.

Explain session wiping and why the kiosk does not use incognito 2026_11_30 -Aria (Via Claude)
