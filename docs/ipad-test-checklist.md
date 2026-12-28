# Manual test checklist (real iPad on iOS 9.3.5)

Run `npm run check` first, then go through this list on the iPad with the agent running on the Mac.

## Setup
- [ ] `https://<Mac>.local:8765/setup.html`: Continue at the warning, Install Certificate opens Settings and the profile installs
- [ ] After that, the https:// URL printed by the agent opens with no warning and the Desk page loads
- [ ] An old `http://` bookmark lands on the setup page
- [ ] Share › Add to Home Screen shows the Afterdeck icon and name
- [ ] Launched from the home screen: full screen (no Safari bars), splash screen shows, black status bar
- [ ] Clear Safari history and website data, then open from the home screen again: still connects (token is in the bookmark)
- [ ] Remove `?t=` from the URL in Safari: the token prompt appears, and typing the token connects

## Layout
- [ ] Landscape: 6x4 grid fills the screen, nothing cut off, bottom bar fully visible
- [ ] Portrait: same, after rotating while open
- [ ] Swipe left/right changes page; tapping the bottom-bar tabs changes page
- [ ] Vertical scrolling inside lists (Running apps, Checklist) does not change page
- [ ] Tap feedback (:active) shows on buttons; no 300 ms lag on taps

## Edit mode
- [ ] Edit › + Widget lists every widget type by name with its icon; types turned off in config.json are greyed out
- [ ] Drag a widget: it snaps to cells and won't overlap others
- [ ] Drag the corner handle: it resizes, and the content re-lays out on release
- [ ] ⚙ opens settings; Save applies them (e.g. clock time zone, weather city, refresh interval)
- [ ] ✕ asks before removing
- [ ] + Page (blank and each template), Page › rename / move / delete
- [ ] Reload the page: everything is as you left it
- [ ] Pages › a page's clock: set it for the current hour; within 30 s the dashboard switches to it. Swipe to another page: it stays there. The page's time and days show under its name; Never removes them

## Widgets
- [ ] Clock: local time; a second clock with `America/New_York` shows that time; 12 h mode shows AM/PM
- [ ] Weather: city name, temperature and 3-day forecast; °F option works; glyphs are monochrome, not emoji; *Show Air Quality and UV* adds an "Air: Good 28 · UV 3" line on a 2-row widget
- [ ] System stats: values update every refresh interval; battery hidden on a desktop Mac
- [ ] Running apps: list matches the Dock; Force quit asks first and then quits the app
- [ ] Now Playing (Spotify and Apple Music): player logo, title, artist, album art (served by the agent); progress advances every half second; play/pause/prev/next; volume slider has rounded ends
- [ ] Now Playing with no player open: shows "Not Playing", and polling does **not** launch Spotify or Music
- [ ] Music widget corners are rounded from the first frame (no square corners while the artwork fades in)
- [ ] Launcher and Running Apps show the real app icons; URL tiles show the site icon; an unknown app keeps its lettered tile
- [ ] Calendar: events appear with their calendar colours; times match the Mac's time zone
- [ ] WhatsApp: Open brings WhatsApp forward on the Mac; a favourite chat opens that conversation
- [ ] Shortcuts: tiles list the Shortcuts in the Afterdeck folder; tapping one runs it and shows a checkmark
- [ ] Video: Apple's test stream (https://devstreaming-cdn.apple.com/videos/streaming/examples/bipbop_4x3/bipbop_4x3_variant.m3u8)
      plays after a tap and fills the widget at every size; a spinner shows until it plays and while seeking; a DASH (.mpd) link, a protected (DRM) DASH link, a YouTube link and a link to the Mac itself (http://127.0.0.1:8765/) each show a clear message, and the settings show what plays under the link; dimming pauses it
- [ ] Video through a VPN: connect the Mac to a VPN in another country; a stream only available there plays on the iPad,
      and with trusted networks on, the agent keeps listening
- [ ] Video controls: play/pause, seek and the settings button work; they fade while playing and come back on a tap;
      there is no way into full screen. There is no mute button or Sound setting (iOS 9 can't mute a video): the volume
      buttons and side switch control the sound. On a live stream (https://demo.unified-streaming.com/k8s/live/stable/live.isml/.m3u8)
      (its certificate is Let's Encrypt, which iOS 9 can't verify, so it only plays through the Mac)
      the Live badge is red, turns grey with the time behind after seeking back, and tapping it returns to live
- [ ] Focus Timer: Start counts down from 25:00 and turns the Mac's Focus on; at 0:00 it chimes (after a first tap), shows "1 today" and starts a green break; Stop ends it and turns Focus off; a reload keeps the time; the one-row size puts the button beside the ring
- [ ] Habits: tapping a habit ticks it and the count goes up (e.g. 1/3); "Streak: 1" appears, and ticking it the next day makes it 2; tapping again unticks it; a reload keeps the ticks; tapping the title opens the settings
- [ ] Trackpad: the first touch asks for Accessibility (the widget names the setting); once allowed, one finger moves the pointer smoothly, two scroll, a tap clicks, a quick second tap double-clicks, a two-finger tap right-clicks; dragging across it never changes page; typing appears on the Mac, Return and Delete work, and esc, tab and the arrows press those keys
- [ ] Headlines: BBC News headlines with their times; another feed address (a blog, or GitHub releases ending in `.atom`) shows its own title and items; a normal web page says it is not a news feed; tapping a headline opens it on the Mac
- [ ] GitHub: lists review requests and your open pull requests with a green, orange or red checks dot; tapping one opens it on the Mac
- [ ] Next Meeting: counts down to the next event; Join works any time today (green two minutes before) and opens the link on the Mac,
      turns Focus on (off again when the meeting ends) and pauses the music
- [ ] Edit mode: opening Pages and Settings doesn't flicker or freeze (iPad 3)
- [ ] Pages: rename a page with the pencil; move pages up and down (the first can't go up, the last can't go down)
- [ ] Settings: the Appearance, Dimming and General tabs switch; Done saves changes made on every tab; Cancel restores the wallpaper
- [ ] Paste from Mac: a link copied on the Mac fills the Video widget's link field; an image on the clipboard shows a clear message
- [ ] Focus switch: the first flip offers to set up the Shortcuts; after adding them it turns Do Not Disturb on and off
- [ ] Tapping the clock or weather opens its settings; **Use Current Location** prompts for location and then shows your city
- [ ] Live updates: change the volume or pause music on the Mac; the iPad follows within about 2 seconds without reloading
- [ ] Turn Wi-Fi off and on: the banner appears, then the live stream reconnects by itself
- [ ] Meeting: mic button turns red and the Mac's input volume goes to 0; tapping again restores it. In a Teams call and
      in Google Meet in Chrome it also mutes in the meeting, and the camera button turns the camera off and on
- [ ] Meeting: Leave asks to confirm, then hangs up in Teams or closes the Meet tab
- [ ] During a calendar meeting the dock shows a mic button that mutes and turns red; it goes away when the meeting ends
- [ ] When dimmed, a tap only wakes the screen (nothing underneath is pressed) and it dims again 5 minutes later
- [ ] Dim When Mac Is Idle set to 5 min: leave the Mac alone and the iPad dims; touch the Mac and it wakes within 15 seconds
- [ ] While Idle, Show set to Photo Frame: leave the Mac alone and the iPad shows the photos full screen with the time and date; a tap brings the dashboard back for 5 minutes; at night hours it dims instead
- [ ] Night dimming follows the Mac's clock: set the iPad to another time zone and the dimming doesn't change
- [ ] At Night, Show set to Night Clock: during night hours (and with ☾) the iPad shows a large amber clock, the date and the next timed event, softer with a higher Strength; a tap brings the dashboard back for 5 minutes
- [ ] A meeting reminder with a link shows **Tap to join**; tapping the banner or the card opens the meeting on the Mac
- [ ] Notifications: `python3 -m agent --notify "Test"` shows a banner and a card; Clear empties the list; with *Banner Sound* on and the screen tapped once, the banner chimes
- [ ] Reminders widget with Source = Apple Reminders: shows the list, adds, completes and deletes in Reminders on the Mac
- [ ] Edit › Settings › Appearance: Light, Dark and Auto all readable; opening Pages or Settings in edit mode doesn't flicker
- [ ] Mac controls: slider changes volume; Mute toggles; Lock locks the Mac; Screen off sleeps the display
- [ ] Command: with `"commands"` in config.json, the widget shows the first one (or the one named in its settings); ▶ runs it and shows its output and the time; a failing one shows its exit code in red; `sleep 60` stops after 30 seconds; Run Every runs it again on time; with no commands it explains what to add
- [ ] Internet Speed: Test shows "Testing…" and after about 20 seconds the download and upload in Mbps, responsiveness and latency, with the time; it never runs by itself
- [ ] Bluetooth Batteries: connected devices listed lowest battery first; AirPods show left, right and case; a device without a level says so and sorts last
- [ ] Time Machine: shows the last backup's day and time; Back Up Now starts one and shows its progress; on a Mac without Time Machine it says it isn't set up and the button is off
- [ ] Mac Screen: the Mac's display updates every refresh interval; it stops while dimmed or on another page; without Screen Recording it explains what to allow
- [ ] Downloads: newest files first with size and day; tapping one opens it on the Mac; Show selects it in Finder; an app or installer only shows
- [ ] Drives: the startup disk and any external disk, disk image or share with free space; Eject removes it from the list (a busy disk explains why it can't)
- [ ] Clipboard: From Mac fills the box with the Mac's copied text (accents intact); To Mac puts the box's text on the Mac's clipboard; an empty box explains
- [ ] Unread Mail: total and per-account counts; newest unread first with sender, subject and time; tapping one opens it in Mail; with Mail closed it says so and doesn't open Mail
- [ ] Photo Frame: with photos in Pictures/Afterdeck it fades to a new one at the chosen interval, portrait photos upright and HEIC photos shown; an empty folder says where to add photos
- [ ] Countdowns: dates are listed nearest first with the days left; today's says Today; an every-year date (12-25) rolls over to next year once passed; a past one-off date disappears; a date written wrong explains the format; the count changes at midnight on the Mac's clock
- [ ] Sky: the place name, sunrise and sunset within a couple of minutes of a weather app, the sun on its arc during the day and gone after sunset, and the moon phase and percent lit matching a moon calendar
- [ ] Clock with Other City 1 and 2: both cities show small and digital under the clock, in the digital and analog styles and at one row tall; None hides one
- [ ] World Clocks: each chosen city's time, a sun by day and a moon by night, Today/Tomorrow/Yesterday and the difference from the Mac (+5:30 h for Mumbai); None hides a row; no cities explains how to choose them
- [ ] Sound Output: every speaker, headphone and AirPlay output the Mac has, the one playing ticked; tap AirPods or another output and the Mac's sound moves there; plug in headphones and the list updates within a few seconds
- [ ] Quick Settings: Keep Awake shows "Until" the right time and the Mac doesn't sleep until then (`pmset -g assertions` lists caffeinate); turning it off, or stopping the agent, lets it sleep again. Dark Mode switches the Mac's appearance, and a change made on the Mac shows within 30 seconds
- [ ] Launcher: app buttons open apps, URL buttons open in the Mac's default browser
- [ ] Checklist: add (button and Return key), tick, delete, Clear done; survives a reload

## Resilience
- [ ] Stop the agent: the red "Mac unreachable" banner appears within a few seconds
- [ ] Start the agent again: the banner disappears and widgets resume with no reload
- [ ] Turn the iPad's Wi-Fi off and on: same recovery
- [ ] Leave it running overnight: still updating in the morning, and memory isn't growing (Safari doesn't reload)

## Language
- [ ] Settings › General › Language › Español: the dock, sheets, every widget and its settings switch to Spanish without a reload;
      dates read like "Jueves, 10 de diciembre"; switching back to English restores everything
- [ ] Messages written by the Mac (errors, notification texts) stay in English

## Display
- [ ] ☾ dims and undims; while dimmed, the first tap only wakes the screen (for 5 minutes) and presses nothing
- [ ] Night dimming starts and ends at the configured hours (test with a start hour = the current hour)
- [ ] Pixel shift: the UI moves by about 2 px every 2 minutes (compare the edge of a widget against the bezel)
- [ ] With Auto-Lock set to Never, the screen stays on; Guided Access keeps it in the app
