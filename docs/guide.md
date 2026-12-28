# Afterdeck guide

Everything the [README](../README.md) leaves out: each widget, the macOS permissions, how the features work, the full
configuration and the security details.

- [Widgets](#widgets)
- [Pages](#pages)
- [Keep the iPad screen on](#keep-the-ipad-screen-on)
- [macOS permissions](#macos-permissions)
- [Notifications and Focus](#notifications-and-focus)
- [Meetings](#meetings)
- [Shortcuts and WhatsApp](#shortcuts-and-whatsapp)
- [Video](#video)
- [Football](#football)
- [Music players and location](#music-players-and-location)
- [Configuration](#configuration)
- [Security](#security)
- [On a Windows PC](#on-a-windows-pc)

## Widgets

| Widget | What it does |
| --- | --- |
| **Clock** | Digital or analog, any city or your current location, with up to two more cities shown small underneath |
| **Weather** | Current conditions and a 3-day forecast from Open-Meteo (no API key), with air quality and the UV index if you turn them on |
| **Calendar** | Today's and upcoming events from every account in the Mac's Calendar |
| **Next Meeting** | Countdown and **Join**, which opens the meeting link found in the event; it turns green two minutes before |
| **System Stats** | CPU, memory, disk, battery and network |
| **Now Playing** | Spotify or Apple Music with album art, progress, controls and volume |
| **Meeting** | Microphone mute for every app at once, and the mute, camera and leave buttons of Teams, Zoom, Webex or Google Meet |
| **Notifications** | Meeting, battery and Bluetooth battery alerts (tap a meeting's to join it), anything your scripts send, and a Focus switch |
| **Reminders** | A simple list, or synced with a list in Apple Reminders |
| **WhatsApp** | Open WhatsApp, or a favourite chat, on the Mac |
| **Shortcuts** | Run the Shortcuts you put in a folder named **Afterdeck** |
| **Mac Controls** | Volume, mute, lock, screen off, sleep |
| **Sound Output** | The Mac's speakers, headphones, AirPlay and display outputs, with the one playing ticked. Tap another to switch the Mac's sound to it |
| **Quick Settings** | **Keep Awake** stops the Mac from sleeping for an hour, three hours or until you turn it off (the screen can still turn off), and **Dark Mode** switches the Mac's appearance |
| **Launcher** | Open apps and sites, shown with their real icons |
| **Running Apps** | Every open app, with force quit |
| **Video** | An MP4 file or an HLS stream (`.m3u8`, live or on demand) from a link, with play, seek, a **Live** button and a loading spinner |
| **Football** | Live scores, fixtures and results for a competition, your team's next match and form, and the table. Tap a match for goals, cards, statistics and lineups. Goal alerts for your team |
| **Command** | Runs a command you list in `config.json` on the Mac (`docker ps`, a disk check, a build status) and shows its output, when tapped or every few minutes |
| **Internet Speed** | Download, upload, responsiveness and latency from macOS's own `networkQuality` test, run only when you tap **Test** |
| **Bluetooth Batteries** | Battery levels of connected Bluetooth devices, lowest first, with each AirPod and the case. Most non-Apple devices don't share their level with macOS |
| **Time Machine** | When the last backup ran, the progress of one running now, and **Back Up Now** |
| **Downloads** | The newest files in your Downloads folder, with size and when they arrived. Tap one to open it on the Mac, or **Show** it in Finder |
| **Drives** | The startup disk, external disks, disk images and network shares with their free space, and **Eject** for all but the startup disk |
| **Clipboard** | Both ways: bring the text copied on the Mac to the iPad, or type or paste on the iPad and send it to the Mac's clipboard |
| **Unread Mail** | Unread count for each Apple Mail account and the newest unread messages; tap one to open it in Mail on the Mac. Only while Mail is open |
| **Photo Frame** | A slideshow of the photos in **Pictures › Afterdeck** on the Mac, fading from one to the next. The Mac sends each one small and upright, HEIC included |
| **Countdowns** | Days left until the dates you add, nearest first: a trip on 2027-01-15, or a birthday on 03-22 that comes round every year |
| **Sky** | Sunrise, sunset and hours of daylight where the iPad is, the sun along its path, and tonight's moon phase (mirrored south of the equator). Worked out on the iPad: no account or key |
| **World Clocks** | The time in up to four cities, with whether it's day there and how far ahead or behind your Mac they are |
| **Mac Screen** | A live view of the Mac's main display, every few seconds while its page is showing and the iPad isn't dimmed |
| **Focus Timer** | Pomodoro-style focus sessions (25 minutes, then a 5-minute break, both adjustable) with a chime at each end and a count of today's sessions. It turns on the Mac's Focus until the session ends (see [Notifications and Focus](#notifications-and-focus)); a reload keeps the session going |
| **Habits** | The habits you want to keep, one per line in its settings (tap the title to change them). Tap one to tick it off for today and see how many days in a row you've kept it up; a habit not ticked yet today keeps its streak until midnight |
| **Trackpad** | The iPad as the Mac's trackpad and keyboard: one finger moves the pointer, two scroll, a tap clicks (twice for a double click), a two-finger tap right-clicks; the text field types into whatever is in front on the Mac, with esc, tab and arrow keys beside it. Needs Accessibility |
| **Headlines** | The latest headlines from any RSS or Atom feed (BBC News until you set one); tap one to open it on the Mac. Only public addresses are fetched |
| **GitHub** | Your open pull requests and review requests with their checks status; tap one to open it on the Mac. Uses the [GitHub CLI](https://cli.github.com) and its sign-in (`gh auth login`) |

## Pages

- Tap the pencil in the dock to edit: add widgets with **+**, drag them, resize them from the corner, and use a widget's ⚙ to
  change its settings. Afterdeck starts with four pages, **Desk**, **Work**, **Control** and **Football**, and
  **Pages › Add Page** also offers **Dev** and **Media**. Page names follow the iPad's language until you rename them.
- **Show a page by itself**: in **Pages**, tap a page's clock and choose a time and days, such as Work at 09:00 on
  weekdays and Desk at 18:00 every day. At that time on the Mac's clock, the dashboard switches to that page. You can
  still swipe to another one: it stays there until the next page's time comes round.

## Keep the iPad screen on

Safari gives web pages no way to keep the screen awake, so this is set on the iPad:

1. **Settings › General › Auto-Lock › Never** (on later iPadOS: **Settings › Display & Brightness**). Keep the iPad on a charger.
2. Optional: **Settings › General › Accessibility › Guided Access** locks the iPad to Afterdeck. Triple-click the Home
   button to start and stop it.
3. In Afterdeck, **Edit › Settings › Dimming** sets the night dimming hours, which follow the Mac's clock (an old iPad's may be off). The moon button dims straight away, and **Dim When Mac Is Idle** dims after a few minutes away from the Mac (never during a meeting). Set **At Night, Show** to **Night Clock** for a nightstand: a large, soft amber clock with your next event, as bright as **Strength** allows. Set **While Idle, Show** to **Photo Frame** and the iPad becomes a photo frame with the time instead. When dimmed, a tap wakes the screen for 5 minutes.
4. Afterdeck looks after itself: it reloads when the agent is updated and restarted, once a night while dimmed (old Safari
   slowly leaks memory on a page that never closes), and reconnects its live updates if they go quiet after Wi-Fi drops.


## macOS permissions

The first time a feature needs one, macOS asks the app that runs the agent (Terminal, or Python after `--install`):

| Feature | Permission |
| --- | --- |
| Now Playing | Automation › Spotify and/or Music |
| Calendar, Next Meeting | Calendars (full access) |
| Reminders synced with Apple Reminders | Automation › Reminders |
| Running Apps, force quit, Dark Mode | Automation › System Events |
| Lock screen, meeting mute and camera buttons | Accessibility (they press ⌃⌘Q, or the meeting's own shortcuts); for Google Meet also Automation › your browser |
| Mac Screen | Screen Recording |
| Trackpad | Accessibility (macOS offers to open the setting the first time) |
| Unread Mail | Automation › Mail |
| Downloads | Files and Folders › Downloads Folder (macOS asks the first time) |
| iPad connections | Allow incoming connections if the firewall asks; on macOS 15+, also **Local Network** |


## Notifications and Focus

Afterdeck shows its own notifications, in the iPad's language, and keeps them when the agent restarts: 5 minutes before
each meeting, when the Mac's or a Bluetooth device's battery drops to 15%, and anything you send:

```sh
python3 -m agent --notify "Build finished" --body "All tests passed"
curl -X POST -H "X-Token: <token>" -d '{"title": "Deploy done"}' https://My-Mac.local:8765/api/notify
```

Tack it onto a long command to hear when it ends: `make build; python3 -m agent --notify "Build finished"`. Turn on
*Edit › Settings › General › Banner Sound* for a chime with each banner. Safari plays sounds only after a tap, so the
chime starts once you've touched the screen since the dashboard opened.

Other apps' notifications aren't mirrored: macOS keeps them in a database only apps with Full Disk Access can read, and
giving that to Python would let every Python script read your mail and messages.

The **Focus** switch runs two Shortcuts, **Afterdeck Focus On** and **Afterdeck Focus Off**, because macOS has no other way for
apps to change Focus. The first time you flip it, Afterdeck offers to create them; click **Add Shortcut** twice on the Mac.


## Meetings

- **Join** opens the meeting link found in the calendar event (Zoom, Teams, Google Meet or Webex), turns Focus on until the
  meeting's end time (if Focus is set up and wasn't already on; it still turns off if the agent restarts in between, and
  flipping the Focus switch yourself cancels it) and pauses the music.
- To join with your microphone or camera off, use the meeting app's own setting, such as Zoom's "Mute my microphone when joining".
- The meeting reminder notification shows **Tap to join** when the event has a meeting link.
- The **mute** button sets the Mac's input volume to 0, which silences every app, and restores it when tapped again. If a
  meeting is open it also presses that meeting's own mute shortcut, so you show as muted there too. That shortcut toggles,
  so if you also mute in the meeting app itself, the two can get out of step: tap it in the app to line them up again.
- The **camera** button presses the camera shortcut of the open meeting: Teams, Zoom, Webex, or Google Meet in Chrome, Brave
  or Edge (a Meet tab is preferred, since Teams often stays open all day). Meet in Safari or Firefox isn't supported.
- **Leave** hangs up in Teams, and closes the Meet tab in Google Meet. Zoom and Webex ask to confirm leaving, so leave
  those in the app.
- While a meeting from your calendar is on, the dock shows a **mic** button, so you can mute from any page.


## Shortcuts and WhatsApp

- **Shortcuts**: in the Shortcuts app, make a folder named **Afterdeck** and put in it the Shortcuts you want as tiles.
  Only that folder is offered to the iPad, because a Shortcut can run scripts.
- **WhatsApp**: add favourites in the widget's settings, one per line, as `Name | +44 7700 900123`. WhatsApp has no API,
  so messages and unread counts can't be shown.


## Video

- Paste a link in the widget's settings (**Paste from Mac** fills it from the Mac's clipboard). The video fills the widget,
  at any size; there is no full screen. It pauses when the screen dims, and iOS 9 waits for a tap to start it. A spinner
  shows while the video starts, seeks or waits for more of the stream.
- The iPad plays MP4 files (H.264) and HLS streams with MPEG-TS segments. It can't play DASH (`.mpd`), HLS with fMP4
  segments (iOS 10+), HEVC (iOS 11+), DRM-protected video or a web page such as YouTube. When a link fails, the widget
  says which of these it is. The note under the link in the widget's settings sums this up.
- The Mac fetches the video and passes it on, because iOS 9 can't verify the certificates of many sites today (Let's
  Encrypt among them). A link on your local network, such as a NAS, works too, but not one to the Mac itself
  (`localhost` or `127.0.0.1`).
- A stream only available in another country plays when the Mac is connected to a VPN there (Surfshark, NordVPN…):
  the Mac fetches it, so the iPad needs nothing. The iPad itself stays on your normal connection; only what the Mac
  fetches for it goes through the VPN. If the iPad then shows *Mac unreachable*, allow local network (LAN) access in
  the VPN app, which a kill switch can block.
- On a live stream, **Live** is red at the live edge. After seeking back or pausing it turns grey and shows how far behind
  you are; tap it to catch up.
- Sound follows the iPad's volume buttons and side switch: iOS doesn't let a web page set the volume, and iOS 9 doesn't
  let it mute a video either. On iOS 10 and later the widget has a mute button, and a video starts silent unless
  **Sound** is on in its settings.


## Football

- In the widget's settings, pick what it **Shows** (*Matches*, *My Team* or the *Table*), the **Competition**, and your
  **Team** by name as ESPN writes it (part of it is enough: `Atletico`, `Real Madrid`, `Barcelona`).
- *Matches* lists the competition's games from yesterday to a week ahead, opened at what's on now. *My Team* shows the
  match on now or next, the team's place in the table and its last five results. A widget one row tall shows just that one
  match. Tap any match for its goals, cards, statistics and lineups; while it's on, they update every 30 seconds.
- **Goal Alerts** sends a notification when your team's match kicks off, when either side scores and at full time. It
  works while the iPad shows Afterdeck, on any page.
- The data comes from ESPN's public site API, the one espn.com itself uses: no account or key, live, and 20 competitions
  in the list (LaLiga, the Premier League, the Champions League, Liga Uruguaya and more). It is not an official API, so
  ESPN could change it. The Mac fetches it and the club crests, and caches them, so the iPad never contacts ESPN.


## Music players and location

- Spotify and Apple Music are supported because both can be controlled with AppleScript. Players in a browser expose no such
  interface on macOS.
- **Use Current Location** asks the iPad for its position. If you decline, the agent estimates it from the Mac's public IP
  with [ipwho.is](https://ipwho.is), rounded to about 1 km, and names it with [OpenStreetMap Nominatim](https://nominatim.org).

## Configuration

`~/.afterdeck/config.json` is created on first run. Restart the agent after editing it.

```json
{
  "token": "k3m9xq2abc",
  "port": 8765,
  "https": true,
  "permissions": {
    "stats": true, "weather": true, "music": true, "calendar": true, "processes": true, "processes.kill": true,
    "volume": true, "power": true, "open": true, "notes": true, "meeting": true,
    "reminders": true, "notifications": true, "whatsapp": true, "shortcuts": true, "github": true, "clipboard": true,
    "video": true, "football": true, "appearance": true, "commands": true, "speedtest": true,
    "bluetooth": true, "backup": true, "screen": true,
    "downloads": true, "drives": true, "mail": true, "photos": true, "news": true, "trackpad": true
  },
  "photos_folder": "~/Pictures/Afterdeck",
  "commands": [{"name": "Disk", "run": "df -h /"}, {"name": "Containers", "run": "docker ps"}],
  "trusted_networks": [{"id": "12:34:56:78:9a:bc", "name": "Home"}]
}
```

- **permissions**: switch off anything you don't want the iPad to do. Widgets that need it show a notice instead.
- **commands**: what the Command widget can run, each with a name. The iPad picks one by name and can't add or change
  them. A command runs in your login shell (so it finds what Terminal finds), gets 30 seconds, and shows the end of its
  output.
- **photos_folder**: where the Photo Frame finds its photos (default `~/Pictures/Afterdeck`).
- **https**: `false` goes back to plain HTTP, for example if an iPad can't install the certificate.
- **trusted_networks**: added by `--trust` (see [Security](#security)).

| Command | What it does |
| --- | --- |
| `python3 -m agent` | Start the agent (`--port 9000`, `--verbose`) |
| `--install` / `--uninstall` | Start the agent at login, or stop doing so |
| `--trust NAME` | Listen only on trusted networks, and trust the current one |
| `--new-token` | Replace the token, for example if someone has seen it |
| `--notify TITLE --body TEXT` | Show a notification on the iPad |

Set `AFTERDECK_HOME` to use another config folder.

## Security

- **Encrypted**: traffic between the iPad and the Mac uses HTTPS. iOS 9 can't reach many public HTTPS sites, but it speaks
  TLS 1.2, so the agent makes its own certificate authority, signs a certificate for your Mac, and **deletes the authority's
  key**. The certificate the iPad trusts can never vouch for any other site.
- **Authenticated**: every API call needs the token (about 50 random bits; run `--new-token` if it's ever seen).
- **Limited**: the iPad can only use the features switched on in `permissions`. It can't send commands or scripts of its
  own: it opens apps by name, http(s) links, meeting links from your own calendar, WhatsApp chats by number, runs only
  the commands you list in `config.json` and only the Shortcuts you put in the **Afterdeck** folder. Force quit only accepts apps from the running-apps list.
  Downloads only opens files that are in the folder, and never apps, installers or scripts: those it only shows in Finder.
  The Photo Frame only sends photos that are in its folder.
  Mac Screen shows whatever is on the display: switch off the `screen` permission if the iPad sits where others can see it.
  Trackpad can type into any app once you allow Accessibility, so it's as strong as the token: switch off `trackpad` if you
  don't use it.
- **Contained**: site icons are only fetched from public addresses, never from the Mac or your local network. Video links
  are fetched by the Mac too (only `http` and `https`, never the Mac itself, checked on every redirect; switch it off with
  the `video` permission); idle connections are closed after 20 seconds and each
  device can hold at most 12; `~/.afterdeck` is readable only by your macOS user; nothing is reachable from the internet
  unless you forward the port yourself.

**Trusted networks only.** If the agent starts at login, it also runs on other networks, such as a café. To prevent that,
run this once at home:

```sh
python3 -m agent --trust Home
```

The agent then listens only on trusted networks, recognised by the router's hardware address. Elsewhere it closes its port
within 10 seconds, and opens it again when you're back. A VPN on the Mac doesn't change this: the network under it is
still recognised.

If the Mac's name changes, delete `~/.afterdeck/tls`, restart the agent and install the new certificate (remove the old one
under **Settings › General › Profiles**). To report a vulnerability, see the [Security Policy](SECURITY.md).

## On a Windows PC

The agent runs on Windows 10 and 11 in preview; setting it up is in the [README](../README.md#-on-a-windows-pc-preview).
What's different on a PC:

- **The look** follows Windows 11: the dock becomes a taskbar along the bottom, with the pages in the middle and the
  PC's time and date on the right. Settings opens as a Windows dialog with **Done** and **Cancel** at the bottom and a
  card for each setting, switches and sliders look like Windows' own, notifications and messages slide in at the
  bottom right, and edit mode outlines each widget instead of making it wobble. Light and dark appearance both apply.
  The iPad says "PC" where it says "Mac".
- **Now Playing** shows whatever is in Windows' media controls (Spotify, Media Player, a browser tab), and its volume is the PC's.
- **Calendar** and **Next Meeting** read classic Outlook's calendar. The new Outlook for Windows has no way in yet.
- **Meeting** buttons work with Teams (new and classic), Zoom and Webex. Google Meet can't be found in a browser on Windows.
- **Shortcuts**, **Reminders** synced with Apple Reminders, and the **Focus** switch need a Mac, so they show greyed out.
  So do **Quick Settings**, **Command**, **Internet Speed**, **Bluetooth Batteries**, **Time Machine**, **Mac Screen**,
  **Downloads**, **Drives**, **Unread Mail**, the **Photo Frame** and the **Trackpad**, which have no Windows version yet. **Sound Output**
  says it only works on a Mac for now. **Clipboard** works both ways, and the Night Clock, Countdowns, Sky, World Clocks,
  the Clock's other cities, Headlines, Habits and pages by time of day work the same as on a Mac. The **Focus Timer** times
  sessions and breaks, but can't turn on Do Not Disturb.
- The one-line installer is for Macs; on a PC, run the agent from a clone as above.
