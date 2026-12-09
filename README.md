# Afterdeck

Turn an iPad, even an old one stuck on **iOS 9.3.5**, into a desk dashboard and control deck for your Mac.

The iPad side is a plain web page in Safari. A small agent on your Mac (Python 3 standard library only,
no `pip install`) serves that page and a JSON API over your Wi-Fi. The USB cable is only for power.

```
 iPad (Safari 9, home-screen web app)  ── HTTP polling over Wi-Fi ──▶  Mac agent (python3 -m agent)
   ES5 JavaScript, no build step                                       stats, music, calendar, apps…
```

## Built with

No frameworks, no build step, nothing to install on the iPad:

- **iPad:** hand-written HTML, CSS and ES5 JavaScript (`XMLHttpRequest` polling, inline SVG icons). It is *not* React Native
  or any other app framework: the page has to run in Safari 9, which predates ES2015, `fetch`, Promises and CSS grid.
- **Mac:** Python 3 standard library (`http.server`, `subprocess`, `zoneinfo`, `plistlib`) calling macOS tools:
  AppleScript/JXA via `osascript` (players, volume, EventKit calendars, app icons), `top`, `vm_stat`, `pmset`, `ps`.
- **Development:** ESLint (configured as ES5 with the APIs Safari 9 lacks forbidden) and `unittest`.

## Which iPads?

Any iPad that has Safari: iOS 9.3.5 (iPad 2, 3, 4, mini 1) is the oldest target, and every later iPadOS works too.
Layouts are designed for 1024×768 points in either orientation and scale to larger screens.

Why a web app and not a native iPad app? For this project a web app is the better fit:

- **Old iPads can't run new apps.** Xcode has not been able to target iOS 9 since Xcode 14 (iOS 11 became the minimum),
  so a native app would drop exactly the iPads this project exists to rescue.
- **Free to install and to share.** A native app costs every user either the $99/year Apple Developer Program (App Store or
  TestFlight) or re-signing it from Xcode every 7 days. A web page costs nothing and updates itself.
- **The Mac does the work anyway.** Every widget gets its data from the agent; a native shell would only wrap the same page.

The one thing a native app would add is keeping the screen awake by itself, which Guided Access and Auto-Lock already cover (see below).

Inspired by [phonebox](https://github.com/ersinkoc/phonebox), which does the same with Android phones.

## Features

- Pages you swipe between or pick from the bottom bar. Four starter templates: **Desk**, **Control**, **Work**, **Focus**.
- Edit mode on the iPad: add, remove, drag to move, drag the corner to resize, and configure widgets.
  The layout is saved on the Mac (`~/.afterdeck/layout.json`), so clearing Safari data doesn't lose it.
- Widgets:
  - **Clock**: digital or analog, any city or your current location, 12/24 h
  - **Weather**: any city or your current location, from Open-Meteo (no API key)
  - **Calendar**: today's and upcoming events from every account in the Mac's Calendar (iCloud, Google, Exchange…)
  - **Next Meeting**: a countdown to your next meeting; two minutes before it starts, **Upcoming** turns into **Join**,
    which opens the Zoom, Teams, Google Meet or Webex link on the Mac. Only links found in the calendar event can be opened.
  - **System stats**: CPU, memory, disk, battery, network
  - **Running apps**: with their real icons; force quit, with a confirmation step
  - **Now Playing**: Spotify or Apple Music, whichever is playing, with the player's logo, album art, live progress, controls and volume
  - **Mac controls**: volume, mute, lock screen, screen off, sleep
  - **Meeting**: a big microphone mute for every app at once, and a camera button for Teams, Zoom or Webex
  - **Notifications**: a notification centre with a Focus switch; new notifications also slide in as banners
  - **Launcher**: open apps (shown with their real icons) or URLs (shown with the site's own icon)
  - **Macros**: sequences of steps defined on the Mac
  - **Shortcuts**: run the Mac's Shortcuts, including HomeKit scenes, from tiles. Only the ones in a Shortcuts folder named **Afterdeck** are offered,
    because a Shortcut can run shell scripts
  - **WhatsApp**: open WhatsApp, or a favourite chat, on the Mac. WhatsApp has no API, so messages and unread counts can't be shown
  - **Reminders**: kept by Afterdeck or synced with a list in Apple Reminders
- Tap the clock or weather to change its city, or switch on **Use Current Location**.
- Live updates: music, volume, microphone, system stats and notifications are pushed by the Mac the moment they change
  (server-sent events, which Safari has supported since iOS 4), so controls react instantly and the iPad polls less.
- Dark, light or automatic appearance (light by day, dark during your night hours).
- Apple-style design: dark frosted glass over a choice of four wallpapers, plus a home-screen-style edit mode and
  iOS Settings-style sheets. App and site icons are fetched from your own Mac and the sites themselves, so the repository ships no third-party logos. The glass is a pre-blurred wallpaper slice painted behind each card, which an iPad 3 can draw cheaply.
- A "Mac unreachable" banner that reconnects by itself, night dimming, and a slow pixel shift against burn-in.

## Quick start

On the Mac (macOS ships `python3` with the Xcode Command Line Tools, or install it from python.org):

```sh
git clone <this repo> afterdeck && cd afterdeck
python3 -m agent
```

The agent prints two URLs, such as `http://My-Mac.local:8765/?t=k3m9xq2abc` and `http://192.168.1.20:8765/?t=k3m9xq2abc`. On the iPad:

1. Open the `.local` one in Safari. It uses Bonjour, so it keeps working when your router gives the Mac a new IP address.
   (A QR code wouldn't help: the iOS 9 camera can't scan them.)
2. Tap **Share › Add to Home Screen**. The saved bookmark keeps the `?t=` token, so it survives clearing Safari data.
3. Open Afterdeck from the home screen. It runs full screen. (A page open in Safari can't hide Safari's bars,
   so Afterdeck reminds you of this step when it's opened there.)

If the token is ever lost, the iPad asks you to type it in again. It is stored in `~/.afterdeck/config.json`.

### No cables, no terminal

The iPad only talks to the Mac over Wi-Fi. Plug it into any USB charger, wherever you want it.
For the agent to be there whenever the Mac is, start it at login:

```sh
python3 -m agent --install     # launchd LaunchAgent; restarts it if it ever stops
python3 -m agent --uninstall   # undo
```

It logs to `~/.afterdeck/agent.log`. macOS asks for the Automation and Accessibility permissions again, this time for Python.

### Keep the iPad screen on

**Yes, the screen can stay on permanently**, but it is set on the iPad, not in Afterdeck: Safari gives web pages no way to keep
the screen awake. Do this once:

1. **Settings › Display & Brightness › Auto-Lock › Never** (on iOS 9: **Settings › General › Auto-Lock › Never**).
   This alone keeps the screen on for as long as the iPad is awake. Keep it plugged into a charger.
2. Optional, to lock the iPad to the dashboard so nobody leaves it by accident:
   **Settings › General › Accessibility › Guided Access › On**, and set a passcode.
   Open Afterdeck and triple-click the Home button to start Guided Access; triple-click again and enter the passcode to leave.
   Under **Guided Access › Display Auto-Lock** (iOS 10+), choose **Never** as well.
3. In Afterdeck, tap **Edit › Display** to set night dimming hours and strength. The moon button dims or undims straight away.
   Pixel shift moves the whole UI by a couple of pixels every 2 minutes to reduce burn-in on an always-on screen.

The Home button, sleep button and **Settings** still turn the screen off as usual.

### macOS permissions

The first time a feature needs one of these, macOS asks the app that runs the agent (Terminal, iTerm…) for permission:

| Feature | Permission |
| --- | --- |
| Now Playing | Automation › Spotify and/or Music |
| Reminders synced with Apple Reminders | Automation › Reminders |
| Meeting camera button | Accessibility (it presses the meeting app's own shortcut: Teams ⌘⇧O, Zoom and Webex ⌘⇧V) |
| Calendar | Calendars (full access); macOS asks the first time the widget loads |
| Running apps / force quit | Automation › System Events |
| Lock screen | Accessibility (it sends ⌃⌘Q) |
| Weather, location, album art, site icons | Outgoing HTTPS. On python.org builds, run `Install Certificates.command` once if you see certificate errors. |
| iPad connections | Allow incoming connections if the macOS firewall asks. On macOS 15+, also allow **Local Network**. |

## Configuration

`~/.afterdeck/config.json` is created on first run. Restart the agent after editing it.

```json
{
  "token": "k3m9xq2abc",
  "port": 8765,
  "permissions": {
    "stats": true, "weather": true, "music": true, "calendar": true, "processes": true, "processes.kill": true,
    "volume": true, "power": true, "open": true, "macros": true, "notes": true, "meeting": true,
    "reminders": true, "notifications": true, "whatsapp": true, "shortcuts": true
  },
  "trusted_networks": [{"id": "12:34:56:78:9a:bc", "name": "Home"}],
  "macros": [
    {"id": "focus", "name": "Focus mode", "steps": [
      {"action": "music", "value": "playpause"},
      {"action": "volume", "value": 25}
    ]}
  ]
}
```

- **permissions**: switch off anything you don't want the iPad to do. Widgets that need a permission you've switched off show a notice instead.
- **macros**: each step's `action` is one of `volume` (0–100), `mute` (true/false), `music` (`playpause` / `next` / `previous`, sent to whichever player is active),
  `open_app`, `open_url`, `lock`, `display_sleep`, `wait` (seconds, up to 10), `applescript` or `shell`.
  Macros can only be defined in this file, never from the iPad.
- **trusted_networks**: added by `--trust` (see Security). Remove it to listen on every network again.
- To change the token, delete the `token` line and restart the agent. Then open the new URL on the iPad.

Command-line options: `python3 -m agent --port 9000 --verbose`, `--trust NAME`, `--notify TITLE --body TEXT`, `--install`, `--uninstall`. Set `AFTERDECK_HOME` to use a different config folder.

### Notifications

The Notifications widget and the banners show Afterdeck's own notifications:

- **Meetings**: 5 minutes before each event in your calendars (needs the `calendar` permission).
- **Battery**: when the Mac's battery drops to 15% while unplugged.
- **Your own**: anything you send from a script, a cron job or a Shortcut (*Run Shell Script* action):

  ```sh
  python3 -m agent --notify "Build finished" --body "All tests passed"
  # or from anywhere that can make an HTTP request:
  curl -X POST -H "X-Token: <token>" -d '{"title": "Build finished", "app": "Terminal"}' http://localhost:8765/api/notify
  ```

Notifications from other Mac apps are not mirrored: macOS keeps them in a database that only apps with Full Disk Access can read,
and giving Python Full Disk Access would let every Python script on the Mac read your mail, messages and browsing history.

The **Focus** switch runs two Shortcuts, **Afterdeck Focus On** and **Afterdeck Focus Off**, because macOS has no other way for apps
to change Focus. The first time you flip it, Afterdeck offers to create them: two prompts open on the Mac, and you click
**Add Shortcut** on each. They turn Do Not Disturb on and off; edit them in the Shortcuts app to use another Focus.

### Meeting controls

The microphone button sets the Mac's input volume to 0, which silences the microphone for every app at once, and restores
the previous level when tapped again. Its state updates live, even if you change the input volume on the Mac.
There is no system-wide camera switch on macOS, so the camera button brings Teams, Zoom or Webex to the front and presses
that app's own camera shortcut. Google Meet in a browser isn't supported.

### Music players

Spotify and Apple Music are supported because both can be controlled with AppleScript. YouTube Music, SoundCloud and other
players running in a browser expose no such interface on macOS (and since macOS 15.4 apps can no longer read the system's
Now Playing info), so they can't be shown yet.

### Location

**Use Current Location** first asks the iPad for its position (Safari shows its usual permission prompt). iPadOS 10 and later
refuse location to plain-HTTP pages, so on those, or if you decline, the agent estimates the location from the Mac's public IP
address using [ipwho.is](https://ipwho.is). The coordinates, rounded to about 1 km, are turned into a place name with
[OpenStreetMap Nominatim](https://nominatim.org) and a time zone with Open-Meteo. Nothing is stored except an in-memory cache.

## Resource use

Measured on a MacBook Pro (M-series, 10 cores) with the iPad connected:

- **Agent:** about 26 MB of memory and 0.3% of one CPU core on average. It does nothing when no iPad is connected:
  stats collection stops 30 seconds after the last request, and live sources are only checked while someone is listening.
- **Mac checks:** reading the music players costs about 0.1 s of CPU, done every 2 s while music plays and every 5 s otherwise,
  once for all widgets and iPads together. Volume and stats are checked every 2 s, the calendar once a minute.
- **iPad:** one open connection for live updates, plus slow polling for weather (10 min), calendar (1 min) and reminders (30 s).

## Security

iOS 9 can't connect to modern HTTPS, so traffic between the iPad and the Mac is **plain HTTP on your local network**.
Every API call needs the token, and the agent only does what `permissions` allow. Even so, only run it on a network you trust.
Anyone who can see your traffic or your token can control what you've allowed.

What the iPad can and can't do:

- It can only call the actions listed in `permissions`. It can't run arbitrary commands: macros, which may contain
  shell or AppleScript steps, are defined only in `config.json` on the Mac. Force quit only accepts apps from the running-apps list.
- It reads the Mac's stats, calendar events, reminders and notes, and can change what the widgets change.
- It opens things on the Mac only in checked forms: apps by name (not by path), http(s) links, meeting links found in your
  calendar events, WhatsApp chats by phone number, and Shortcuts from the **Afterdeck** folder.
- Site icons are never fetched from the Mac itself, so services that listen only on the Mac stay unreachable.
- The page tells Safari not to send its address, which holds the token, to other sites (such as album-art servers).
- `~/.afterdeck`, with the token, the layout and the log, is readable only by your macOS user.
- The agent never opens ports on your router, and nothing is reachable from the internet unless you forward the port yourself.

### Trusted networks only

If you start the agent at login (`--install`), it also runs when your Mac joins other networks, such as a café or an office.
To stop that, run this once while on your home network (and again on any other network you trust):

```sh
python3 -m agent --trust Home
```

From then on the agent listens only on trusted networks. Elsewhere it closes its port within 10 seconds and ends open connections,
and opens it again when you're back. A network is recognised by its router's hardware address, as macOS itself does:
reading the Wi-Fi name would need Location Services. Remove `trusted_networks` from `config.json` to listen everywhere again.
To change the token, see Configuration above.

## Development

```sh
npm install      # ESLint only; used for development, not needed to run Afterdeck
npm run lint     # parses web/js as ES5 and rejects APIs that Safari 9 lacks
npm test         # Python unit tests, plus checks for CSS/HTML that Safari 9 can't handle
npm run check    # both
```

No browser can emulate iOS 9 reliably, so the linter and tests guard the compatibility rules.
Before each release, go through [docs/ipad-test-checklist.md](docs/ipad-test-checklist.md) on a real iPad.
To write a widget, see [docs/widgets.md](docs/widgets.md). To regenerate the wallpapers, icons and splash screens: `python3 tools/make_assets.py`.

```
agent/          Mac agent (stdlib only): server.py routes and event stream, live.py, macos.py stats, actions.py,
                weather.py, events.py, reminders.py, notifications.py, icons.py, network.py
agent/templates.json   starter pages
web/            what the iPad loads: index.html, css/, js/core.js, js/app.js, js/widgets/*.js
tests/          python3 -m unittest
```

## Roadmap

- More widgets: other music players, Home Assistant, clipboard, timers

## License

MIT
