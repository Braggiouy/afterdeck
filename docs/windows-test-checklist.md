# Manual test checklist (Windows 10 or 11 PC)

The Windows agent has only been checked on a Mac so far: its own logic has tests, but every call into Windows needs
a real PC. Go through this list with the iPad, then the rest of [the iPad checklist](ipad-test-checklist.md).

## Setup
- [ ] Install Python 3 from python.org (tick "Add python.exe to PATH") and Git for Windows, which brings OpenSSL
- [ ] `git clone` the repository, then `python -m agent` in it: it prints the https:// address with the PC's IP
- [ ] Windows Defender Firewall asks about Python on the first run: allow it on private networks
- [ ] `https://<IP>:8765/setup.html` on the iPad installs the certificate, and the Desk page loads
- [ ] The text says "PC" instead of "Mac" (English and Spanish)

## Windows 11 look
- [ ] The font is Segoe-like, corners are slightly rounded, and the accent is Windows' blue (lighter in dark mode)
- [ ] The dock is a full-width taskbar at the bottom: buttons on the left, page tabs in the middle with a blue bar
      under the current one, and the PC's time and date on the right, which change each minute
- [ ] Widgets don't sit under the taskbar on any page, in portrait and landscape
- [ ] Settings opens as a centred dialog: title at the top left, each setting its own card, Done (blue) and Cancel
      at the bottom; Cancel closes without saving
- [ ] Switches are Windows toggles (outlined when off, blue with a white knob when on); sliders have a round thumb
- [ ] Alerts (removing a widget, deleting a page) are left-aligned with the main button in blue on the right
- [ ] Notifications and short messages (such as "No room left on this page") appear at the bottom right, above the taskbar
- [ ] Edit mode: widgets get an outline instead of wobbling, with a red close button at the top right
- [ ] Switch to light appearance: the taskbar, dialogs, cards and buttons all turn light with readable text
- [ ] `python -m agent --install`: after signing out and in again the agent is running, with no console window;
      `--uninstall` removes the task
- [ ] `python -m agent --trust`, then another network: the port closes there

## Widgets
- [ ] System stats: CPU, memory, disk (C:) and network change while busy; a laptop shows its battery, a desktop doesn't
- [ ] Volume: the slider and Mute follow and change the PC's volume, and changes made on the PC show within 2 seconds
- [ ] Mic (Meeting widget and dock): mutes the default microphone in Windows' sound settings, and unmutes it
- [ ] Teams (new and classic): mic, camera and Leave press Ctrl+Shift+M, O and H in the meeting window;
      Zoom and Webex mic and camera work; with nothing open the message says so
- [ ] Now Playing with Spotify, Media Player and a YouTube tab in Edge: title, artist, artwork, progress,
      play/pause/next/previous; the volume slider changes the PC's volume
- [ ] Running apps: lists the apps with windows, with their icons; Force quit closes one
- [ ] Launcher: an app by its Start menu name ("Spotify", "Microsoft Teams") opens, and shows its icon;
      a URL opens in the default browser
- [ ] Calendar and Next Meeting with classic Outlook: today's events, recurring ones included, at the right times;
      Join opens the Teams link. Without classic Outlook the widget explains what it needs
- [ ] WhatsApp: Open brings the WhatsApp app forward; a favourite opens that chat
- [ ] Paste from PC: copied text fills the Video widget's link; an image gives a clear message
- [ ] Controls: Lock locks the PC; Screen off turns the display off; Sleep sleeps it
- [ ] Dim When PC Is Idle: leave the PC alone and the iPad dims; use it and the iPad wakes within 15 seconds
- [ ] Shortcuts and Apple Reminders show greyed out; the Focus switch explains that Windows doesn't allow it
- [ ] Quick Settings, Command, Internet Speed, Bluetooth Batteries, Time Machine, Mac Screen, Downloads, Drives, Unread Mail, Photo Frame and Trackpad show greyed out; While Idle, Show › Photo Frame falls back to dimming
- [ ] Sound Output says it only works on macOS for now; the Clock's Other City 1 and 2 and pages by time of day (Edit › Pages › a page's clock) work as on a Mac
- [ ] Clipboard: From PC brings the PC's copied text (accents intact); To PC puts the box's text on the PC's clipboard
- [ ] The PC's low battery alert says "PC battery low" (and "Batería de PC baja" in Spanish)
- [ ] Video, GitHub (`winget install GitHub.cli`, then `gh auth login`), Weather and the checklist work as on the Mac
- [ ] No action says "PC unreachable" while the PC is on, even the first one after a restart: the iPad waits 10 seconds
      for most answers, and PowerShell can be slow to start
