# InkCast: draw on your Windows screen from an iPad or Android tablet

![InkCast: draw live on your Windows screen from an iPad or Android tablet](screenshots/banner.png)

[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
![Platform: Windows](https://img.shields.io/badge/PC-Windows%2010%20%7C%2011-0078d4)
![Tablets: iPad and Android](https://img.shields.io/badge/tablet-iPad%20%7C%20Android-34c759)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-ffcc00)

**InkCast is a free, open-source screen annotation tool that turns your iPad or Android tablet into a wireless drawing pad for your Windows PC.** Write, highlight, draw arrows and point with a laser on top of anything on your screen (slides, code, browser, PDFs, videos) using an Apple Pencil, Samsung S Pen, any stylus, or just your finger.

Your PC gets an invisible, click-through ink layer on top of everything. Open a page in your tablet's browser, and whatever you draw there shows up on the PC instantly, while your mouse and keyboard keep working normally underneath. Screen recorders and streaming software like OBS capture the ink, which makes it ideal for teaching, online classes, tutorial videos and live streams.

No tablet app to install. No subscription. No account.

![Annotating a lesson slide live from a tablet](screenshots/annotate.png)

## Who it's for

- **Teachers and tutors** recording lessons or teaching online over Zoom, Google Meet or Teams
- **YouTubers and course creators** who want to draw on screen while recording
- **Streamers** who want to sketch, circle and point during a live stream
- **Anyone presenting** who wants a laser pointer and whiteboard without buying a drawing tablet

## Features

- **Pens:** pen, marker, highlighter, neon (glowing ink) and a laser pointer that fades away on its own
- **Shapes:** line, arrow, **curved arrow**, box, circle
- **Text** in three fonts (sans, handwriting, serif); tap existing text to edit it
- **Images:** pick from your tablet, paste from the clipboard, drag and drop, or copy an image on the PC and press `Ctrl+Alt+V`
- **Select:** tap one thing, or draw a loop around several (the ends join up automatically, so a rough curve is enough). Then move them, resize them from the corner dots, or change their color, size or font together
- **Colors:** a palette of quick colors plus a full color picker. Tap **+** to add a color, or tap the selected color again to change or delete it (up to 16 colors); your palette is remembered
- **Whiteboard:** tap **Board** and pick a white, grid, black or green chalkboard board; each keeps its own drawings
- **Undo / redo, eraser, clear.** Tap with **two fingers to undo** and **three fingers to redo**
- **Works with fingers or a pencil.** When a pencil is detected, fingers stop drawing automatically so your palm can rest on the screen (toggle with **Fingers**)
- **Pinch to zoom** with two fingers for fine detail, and drag with one finger (or two) to move around while zoomed; pinch back out to return to the full view
- **Live screen preview** on the tablet so you can see where you're drawing
- **PC keyboard shortcuts** so you can control it without touching the tablet
- **Android tablet over USB:** plug the tablet into the PC for steadier, lower lag than WiFi ([details](#connect-an-android-tablet-over-usb-lowest-lag))
- **Phone camera over USB:** use your Android phone as a face cam or document cam, with no app on the phone ([details](#use-your-android-phone-as-a-camera-usb-no-app))

| Circle to select | Edit many things at once |
|---|---|
| ![Lasso selection](screenshots/lasso.png) | ![Selected items recolored](screenshots/select.png) |

![Whiteboard mode](screenshots/whiteboard.png)

## Requirements

- Windows 10 or 11
- Nothing else if you use the [download](#easiest-download-inkcastexe). To run from source: [Python 3.10+](https://www.python.org/downloads/) (tick **"Add python.exe to PATH"** during install)
- A tablet (iPad or Android) on the **same WiFi network** as the PC, using Safari, Chrome or another modern browser

## Getting started

### Easiest: download InkCast.exe

No Python, no terminal.

1. **[Download InkCast-windows-x64.zip](https://github.com/ssfshad/inkcast/releases/latest/download/InkCast-windows-x64.zip)** from the latest release.
2. Right-click the zip → **Extract All**, and open the `InkCast` folder.
3. Double-click **`InkCast.exe`**.
   - If Windows shows **"Windows protected your PC"**, click **More info → Run anyway**. This appears because InkCast is a new, free app without a paid code-signing certificate.
   - If Windows asks about the firewall, click **Allow** so the tablet can connect.
4. Scan the **QR code** with your tablet's camera and tap the link. The tablet must be on the same WiFi.

Next time, just double-click `InkCast.exe` again. `InkCast USB.bat` and the `camera` folder are in the same place.

### From source (with Python)

**Before you start:** install [Python](https://www.python.org/downloads/) if you don't have it. On the first screen of the installer, tick **"Add python.exe to PATH"**.

#### First time (about 2 minutes)

1. **Make a folder** for InkCast anywhere, for example on your Desktop, and open it.
2. **Open a terminal in that folder:** click the address bar at the top of the window, type `powershell`, and press **Enter**.
3. **Download InkCast** by pasting this and pressing Enter:
   ```powershell
   Invoke-WebRequest https://github.com/ssfshad/inkcast/archive/refs/heads/main.zip -OutFile inkcast.zip; Expand-Archive inkcast.zip .; Remove-Item inkcast.zip; cd inkcast-main
   ```
   This puts InkCast in a new `inkcast-main` folder and moves the terminal into it.
4. **Install what it needs:**
   ```powershell
   pip install -r requirements.txt
   ```
5. **Start InkCast:**
   ```powershell
   python inkcast.py
   ```
6. If Windows asks about the firewall, click **Allow**.
7. InkCast opens a window with a **QR code**. **Scan it with your tablet's camera** and tap the link. Or type the address shown under it (like `http://192.168.0.105:8765`) into the tablet's browser. The tablet must be on the same WiFi. The window closes by itself once the tablet connects.

#### Every time after that

Open the `inkcast-main` folder and double-click **`Start InkCast.bat`**. No terminal needed.

> **Tip:** add the page to your tablet's home screen (Safari: **Share → Add to Home Screen**; Chrome: **⋮ → Add to Home screen**) so it opens full screen like an app.

### Troubleshooting

- **`No such file or directory: 'requirements.txt'`** or **`can't open file 'inkcast.py'`**: the terminal isn't inside the `inkcast-main` folder. Run `cd inkcast-main` and try again.
- **`python` is not recognized:** Python isn't installed or wasn't added to PATH. Reinstall it and tick **"Add python.exe to PATH"**.
- **The tablet can't open the address:** make sure both devices are on the same WiFi, turn off any VPN on the PC, and check that you clicked **Allow** on the firewall message.
- **InkCast closes right away with an "address already in use" error:** another program is using port 8765. [Change the port](#change-the-port).

### Change the port

InkCast uses port **8765** by default, so the address looks like `http://192.168.0.105:8765` on WiFi and `http://localhost:8765` in [USB mode](#connect-an-android-tablet-over-usb-lowest-lag). To use a different number, for example 6969:

1. Open PowerShell and run:
   ```powershell
   setx INKCAST_PORT 6969
   ```
2. Quit InkCast from the tray icon and start it again. (Windows only gives the new setting to programs started after you run `setx`.)
3. Use the new address on the tablet: the QR code and the WiFi address now end in `:6969`, and USB mode opens `http://localhost:6969`. If you added the page to your home screen, add it again with the new address.

Pick a number between 1024 and 65535 that nothing else uses. To go back to 8765, run:
```powershell
reg delete HKCU\Environment /v INKCAST_PORT /f
```
then restart InkCast.

## PC shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+Alt+Z` / `Ctrl+Alt+Y` | Undo / Redo |
| `Ctrl+Alt+C` | Clear ink |
| `Ctrl+Alt+H` | Hide / show ink |
| `Ctrl+Alt+L` | Laser pointer on / off |
| `Ctrl+Alt+W` | Whiteboard on / off |
| `Ctrl+Alt+B` | Change whiteboard background |
| `Ctrl+Alt+V` | Paste the image you copied on the PC |

The tray icon (red circle near the clock) also has Paste, Clear, Whiteboard, Hide, Display and Quit. Click it to show the QR code again.

## Pasting images

- **On the PC:** right-click any image in your browser → **Copy image**, then press `Ctrl+Alt+V`. It appears in the middle of the screen, already selected so you can drag and resize it.
- **On the tablet:** copy an image in your browser, tap **Paste** in the tool bar, then long-press the box and choose **Paste**. If only a link was copied, the PC downloads the image for you.
- You can also tap **Image** to pick from your photos, or drag an image onto the page.

## Connect an Android tablet over USB (lowest lag)

WiFi can briefly stall and make the ink jump. With a USB cable, the pen data goes straight down the wire, so the ink stays steady. Nothing gets installed on the tablet.

**Needs:** an Android tablet and a USB cable that carries data (not a charge-only cable). iPads can't do this from a Windows PC; see [Tips](#tips) for the best iPad setup.

1. **On the tablet, once:** go to **Settings → About tablet** and tap **Build number** 7 times. Then open **Developer options** and turn on **USB debugging**.
2. Start InkCast as usual and plug the tablet into the PC.
3. Double-click **`InkCast USB.bat`**, or choose **Android tablet over USB** in the InkCast tray menu. The first time, it offers to download adb (it comes with [scrcpy](https://github.com/Genymobile/scrcpy), from its official GitHub release, with the checksum checked).
4. On the tablet, tap **Allow** on "Allow USB debugging?" (tick *Always allow*).
5. InkCast opens on the tablet at `http://localhost:8765`. Keep the USB window open while you draw. If you unplug the cable, plug it back in and it reconnects by itself.

> The `localhost` page keeps its own settings (palette, Fingers), separate from the WiFi address. If you [changed the port](#change-the-port), USB mode uses the new one automatically.

## Use your Android phone as a camera (USB, no app)

Turn your Android phone into a smooth, low-lag camera for your recordings: a **face cam** in the corner, a **document camera** pointed at paper or a book, or a **full-screen live camera you can draw over** with InkCast. It runs over a USB cable, so it doesn't depend on WiFi, and nothing gets installed on the phone.

**Needs:** Android 12 or newer and a USB cable.

1. **On the phone, once:** go to **Settings → About phone** and tap **Build number** 7 times. Then open **Developer options** and turn on **USB debugging**.
2. Plug the phone into the PC.
3. Double-click **`camera\InkCast Camera.bat`**, or choose **Phone camera (USB)** in the InkCast tray menu. The first time, it offers to download [scrcpy](https://github.com/Genymobile/scrcpy) from its official GitHub release and checks the download's checksum.
4. On the phone, tap **Allow** on "Allow USB debugging?" (tick *Always allow*).
5. Pick a mode, rotation and zoom. Your choices are remembered, so next time you just press Enter.

| Mode | Use it for |
|---|---|
| **1 · Front camera, window** | Face cam. Add it in OBS with **Window Capture → [scrcpy.exe]: Camera** |
| **2 · Back camera, window** | Document cam: paper, books, circuits, handwriting |
| **3 · Back camera, full screen** | Draw over the live camera with InkCast, captured by your normal screen recording |

While it runs: **Alt + ↑ / ↓** zoom, **Alt + ← / →** rotate, **Alt + F** full screen.

> Want it as a webcam in Zoom, Meet or Teams? Add the camera window to OBS and click **Start Virtual Camera**, then pick *OBS Virtual Camera* as your webcam in the meeting app.

## Tips

- For the lowest lag on an Android tablet, [connect it over USB](#connect-an-android-tablet-over-usb-lowest-lag). On WiFi (and on iPad), connect the PC to the router with a cable and put the tablet on 5 GHz WiFi.
- Turn off any VPN on the PC; it can stop the tablet from reaching it.
- **Fingers** on = fingers draw. Off = only the pencil draws. It switches off automatically the first time a pencil is used.
- **Preview** turns the live PC picture on the tablet on or off. **Screen** and **Board** switch where you're drawing.
- The ink draws on your primary monitor by default. With more than one monitor, pick another from **Display** in the tray menu; the tablet's live view follows.

## How InkCast compares

| | InkCast | Screen-drawing apps (Epic Pen, ZoomIt, gInk) | Tablet-as-monitor apps (Spacedesk, Duet, Astropad) |
|---|---|---|---|
| Draw from a tablet | Yes | No, you draw with the PC's mouse or pen | Yes |
| Mouse keeps working while you draw | Yes, the tablet has its own ink layer | No, drawing takes over the cursor | No, the pencil moves the PC's cursor |
| Works on iPad and Android | Both | n/a | Varies by app |
| Price | Free and open source | Free / paid | Free to subscription |

## FAQ

**Can I use my iPad as a drawing tablet for Windows?**
Yes. Run InkCast on the PC, open the address it shows in Safari on the iPad, and draw with an Apple Pencil (or your finger). The ink appears on your Windows screen live.

**Does it work with Android tablets and the Samsung S Pen?**
Yes. Open the page in Chrome on any Android tablet. S Pen, other styluses and fingers all work.

**Does the ink show up in OBS, Zoom or screen recordings?**
Yes. The ink is drawn on your real screen, so anything that captures the screen (OBS, Streamlabs, Zoom, Teams, Google Meet, the Xbox Game Bar recorder) captures it too.

**Do I need to install an app on the tablet?**
No. It runs in the tablet's browser. You can add it to the home screen to open it full screen like an app.

**Does it need the internet?**
Only for the first install. After that the PC and tablet talk directly over your local WiFi; nothing is sent to the cloud. (Pasting an image link is the exception: the PC downloads that image.)

**Is there lag?**
Very little on a normal home network. Only pen coordinates travel over WiFi, not video. A cable from the PC to the router and 5 GHz WiFi on the tablet give the best results, and an Android tablet can [connect over USB](#connect-an-android-tablet-over-usb-lowest-lag) to skip WiFi entirely.

**Why can an Android tablet connect over USB but an iPad can't?**
Android has a built-in developer tool called adb. When USB debugging is on, adb can pass network traffic through the cable: the tablet opens `http://localhost:8765` and adb carries it to InkCast on the PC. iPads have nothing like that for Windows. Apple only lets iPads talk to a PC over USB through its own apps (like iTunes), and those can't forward a web page. The one exception is a cellular iPad with **Personal Hotspot**, which can share a network over the cable, but that needs a mobile data plan. On iPad, the best setup is the PC wired to the router and the iPad on 5 GHz WiFi.

**Can I use it as a whiteboard?**
Yes. Tap **Board** and pick a white, grid, black or green chalkboard background from the menu, and tap **Screen** to go back. Each keeps its own drawings.

**Can I use my Android phone as a webcam without installing an app?**
Yes. InkCast's camera launcher streams your phone's camera to the PC over USB using scrcpy, with nothing installed on the phone. It needs Android 12 or newer with USB debugging turned on. See [Use your Android phone as a camera](#use-your-android-phone-as-a-camera-usb-no-app).

**Does it work on Mac or Linux?**
The PC side is built and tested for Windows 10 and 11. Most of it is cross-platform Python, but keyboard shortcuts and fonts are Windows-specific for now.

## Building InkCast.exe

To build the download yourself, install [Python from python.org](https://www.python.org/downloads/) (not Anaconda) and run:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

It makes a clean environment in `build\`, then puts `InkCast.exe` in `dist\InkCast\` and the zip for a release in `dist\InkCast-windows-x64.zip`.

## How it works

`inkcast.py` runs three things:

1. A transparent, always-on-top window that ignores mouse input and renders the ink with Qt. Only the part of the screen that changed is repainted.
2. A small web server that serves the tablet page and receives pen input over a WebSocket. Strokes are sent the moment they happen, and moving or resizing a selection sends a single tiny transform instead of all the points.
3. A screen capture that sends a low-resolution preview back to the tablet. It slows down while you draw so the pen gets the network first.

Text uses the same font files on both ends (the PC shares its fonts with the tablet), so text looks the same in both places.

## Credits

The phone camera and USB tablet features use [scrcpy](https://github.com/Genymobile/scrcpy) by Genymobile (Apache License 2.0). It's downloaded from its official release on first use and isn't bundled with InkCast.

## License

[Apache License 2.0](LICENSE)
