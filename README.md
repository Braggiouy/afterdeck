# Afterdeck

[![iPad](https://img.shields.io/badge/iPad-iOS%209.3.5%2B-000000?style=flat-square&logo=apple)](#which-ipads-work)
[![Mac agent](https://img.shields.io/badge/Mac%20agent-Python%203%20stdlib-3776AB?style=flat-square&logo=python&logoColor=white)](#-quick-start)
[![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen?style=flat-square)](#-development)
[![Checks](https://img.shields.io/github/actions/workflow/status/Braggiouy/afterdeck/ci.yml?branch=main&style=flat-square&label=checks)](https://github.com/Braggiouy/afterdeck/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-MIT-blue?style=flat-square)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg?style=flat-square)](CONTRIBUTING.md)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-support%20the%20project-FF5E5B?style=flat-square&logo=ko-fi&logoColor=white)](https://ko-fi.com/braggio)

**Turn any iPad, even one stuck on iOS 9, into a desk dashboard and control deck for your Mac.**

Afterdeck is a web app for the iPad and a small agent for the Mac. The agent uses only Python's standard library: nothing
to `pip install`, nothing to build, nothing to install on the iPad, and everything stays on your own network.

<p align="center">
  <img src=".github/assets/desk.jpg" width="85%" alt="The Desk page: a clock with two other cities, weather with air quality, Mac stats, Now Playing and the next meeting" />
</p>

<p align="center">
  <img src=".github/assets/work.jpg" width="42%" alt="The Work page: calendar, meeting controls, a focus timer, habits and headlines" />
  <img src=".github/assets/control.jpg" width="42%" alt="The Control page: the iPad as the Mac's trackpad and keyboard, volume and power controls, and an app launcher" />
</p>

## ✨ What it does

- **Pages you arrange on the iPad**: add, move and resize widgets in an edit mode like the Home Screen's, and have a
  page show up by itself at a set time, such as Work at 9:00 on weekdays.
- **Live**: music, volume, microphone, stats and notifications update the moment they change on the Mac.
- **Meetings**: a countdown to your next meeting, **Join** in one tap, and one mute button for every app.
- **Control the Mac**: volume, lock, sleep, keep awake, dark mode, apps, Shortcuts and your own commands, or use the
  iPad as its trackpad and keyboard.
- **Your day**: a focus timer that turns on the Mac's Focus, daily habits with streaks, and headlines from any news feed.
- **A calm screen when you're away**: a photo frame, a night clock, night dimming and pixel shift for an always-on iPad.
- **Secure by default**: HTTPS, a token on every request, and a switch for each feature.
- **Light**: about 26 MB of memory and 0.3% of one CPU core on the Mac. English and Spanish.

### 36 widgets

| | |
| --- | --- |
| **At a glance** | Clock, World Clocks, Weather, Sky, Calendar, Countdowns, Headlines, System Stats, Photo Frame |
| **Work** | Focus Timer, Habits, Next Meeting, Meeting controls, Notifications, Reminders, Unread Mail, GitHub, WhatsApp |
| **Control** | Trackpad, Mac Controls, Sound Output, Quick Settings, Launcher, Running Apps, Shortcuts, Command, Clipboard |
| **Your Mac** | Downloads, Drives, Time Machine, Bluetooth Batteries, Internet Speed, Mac Screen |
| **Fun** | Now Playing (Spotify, Apple Music), Video (MP4 and live streams), Football (live scores) |

What each one does is in the [guide](docs/guide.md#widgets).

## 🚀 Quick start

You need a Mac with **macOS 12 or later** and **Python 3.9+**. Python comes with the Xcode Command Line Tools
(`xcode-select --install`), or get it from [python.org](https://www.python.org/downloads/macos/).

**1. Install the agent on the Mac**

```sh
curl -fsSL https://raw.githubusercontent.com/Braggiouy/afterdeck/main/install.sh | sh
```

It installs the latest release, starts it now and at every login, and prints two addresses: one to set up the iPad, and
your dashboard. Run the same command again to update.

<details>
<summary>Or run it from a clone, to change the code</summary>

```sh
git clone https://github.com/Braggiouy/afterdeck.git
cd afterdeck
python3 -m agent              # runs until you press Ctrl+C
python3 -m agent --install    # or: start it at login instead
```

</details>

**2. Trust the Mac on the iPad (once)**

In Safari on the iPad, open the setup address, such as `https://My-Mac.local:8765/setup.html`. Tap **Continue** at the
warning, then **Install Certificate**, and install the profile in **Settings**.

**3. Open the dashboard**

Open the dashboard address, such as `https://My-Mac.local:8765/?t=k3m9xq2abc`, then tap **Share › Add to Home Screen**.
Open Afterdeck from the Home Screen and it runs full screen.

The first time a widget needs it, macOS asks for a permission, such as Calendars or Automation; see
[which ones](docs/guide.md#macos-permissions). To keep the iPad's screen on, set **Settings › General › Auto-Lock** to
**Never** and leave it on a charger.

## ⌨️ Commands

Run these in the agent's folder: `cd ~/Library/Application\ Support/Afterdeck` if you used the installer, or your clone.

| Command | What it does |
| --- | --- |
| `python3 -m agent` | Start the agent (`--port 9000` for another port, `--verbose` to log requests) |
| `python3 -m agent --install` | Start the agent at login; logs go to `~/.afterdeck/agent.log` |
| `python3 -m agent --uninstall` | Stop starting it at login |
| `python3 -m agent --trust Home` | Only listen on this network, and others you trust later |
| `python3 -m agent --new-token` | Replace the token, for example if someone has seen it |
| `python3 -m agent --notify "Build done" --body "All tests passed"` | Show a notification on the iPad |
| `curl -fsSL https://raw.githubusercontent.com/Braggiouy/afterdeck/main/install.sh \| sh` | Update to the latest release (from a clone: `git pull`, then restart the agent). The iPad reloads by itself |
| `… install.sh \| sh -s -- --uninstall` | Remove the agent; your settings in `~/.afterdeck` stay |

Settings live in `~/.afterdeck/config.json`: turn features off under `permissions`, list the commands the Command widget
may run, or choose the Photo Frame folder. Restart the agent after editing it (`python3 -m agent --install` restarts the one started at login). All the options are in the
[guide](docs/guide.md#configuration).

## 🔒 Security

- **Encrypted**: HTTPS with a certificate made on your Mac. The key that signed it is deleted, so the certificate can't
  vouch for any other site.
- **Authenticated**: every request needs the token in your dashboard address.
- **Limited**: the iPad can only use the features turned on in `config.json`, and can't send scripts of its own. It only
  runs the commands you list and the Shortcuts in your **Afterdeck** folder.
- **Local**: nothing is reachable from the internet unless you forward the port. `--trust` closes the port on networks
  other than yours, such as a café.

Details are in the [guide](docs/guide.md#security). To report a vulnerability, see the [Security Policy](SECURITY.md).

## ❓ FAQ

### Which iPads work?

Any iPad with Safari. iOS 9.3.5 (iPad 2, 3, 4 and mini 1) is the oldest target, and every later iPadOS works too.

**Why a web app and not a native app?**
Xcode can no longer build for iOS 9, so a native app would leave out exactly the iPads this project exists to rescue.
A web page is free, updates itself, and the Mac does the work anyway.

**Does it need the internet?**
Only for weather, air quality, location names, album art, site icons, headlines, football, speed tests and videos. Everything else stays between
the iPad and the Mac.

**Can I add my own widget?**
Yes. A widget is one small ES5 file; see [docs/widgets.md](docs/widgets.md).

## 👨‍💻 Development

No frameworks, no build step, no dependencies. The iPad side is hand-written HTML, CSS and ES5, because Safari 9 predates
ES2015, `fetch` and CSS grid. The Mac side is the Python 3 standard library calling macOS tools such as AppleScript.

```sh
npm install      # ESLint only
npm run check    # lint with the Safari 9 rules, then the Python and JavaScript tests (CI runs it on every pull request)
```

```
agent/        the Mac agent: server, actions, live events, notifications, HTTPS
agent/mac/    everything that talks to macOS, reached only through agent/host.py
web/          what the iPad loads: index.html, css/, js/core.js (UI kit), js/app.js, js/widgets/, js/i18n/
tests/        Python tests (unittest) and tests/js (node --test)
docs/         the guide, the widget guide and the iPad test checklist
```

No browser emulates iOS 9 reliably, so before each release go through the
[iPad test checklist](docs/ipad-test-checklist.md) on a real iPad. Contributions are welcome: see the
[Contributing Guide](CONTRIBUTING.md).

Inspired by [phonebox](https://github.com/ersinkoc/phonebox), which does the same with Android phones.

## ⭐ Support the project

- **⭐ Star the repository** so other people with an old iPad in a drawer find it
- **🐛 [Report bugs or suggest features](https://github.com/Braggiouy/afterdeck/issues)**
- **☕ [Buy me a coffee](https://ko-fi.com/braggio)** if Afterdeck gave your iPad a second life

## 📄 License

[MIT](LICENSE). Afterdeck will always be free and open source.
