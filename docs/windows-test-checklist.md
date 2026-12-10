# Manual test checklist (Windows 10 or 11 PC)

The Windows agent has only been checked on a Mac so far: its own logic has tests, but every call into Windows needs
a real PC. Go through this list with the iPad, then the rest of [the iPad checklist](ipad-test-checklist.md).

## Setup
- [ ] Install Python 3 from python.org (tick "Add python.exe to PATH") and Git for Windows, which brings OpenSSL
- [ ] `git clone` the repository, then `python -m agent` in it: it prints the https:// address with the PC's IP
- [ ] Windows Defender Firewall asks about Python on the first run: allow it on private networks
- [ ] `https://<IP>:8765/setup.html` on the iPad installs the certificate, and the Desk page loads
- [ ] The page has square corners and Windows' blue, and the text says "PC" instead of "Mac" (English and Spanish)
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
- [ ] Video, GitHub (`winget install GitHub.cli`, then `gh auth login`), Weather and the checklist work as on the Mac
