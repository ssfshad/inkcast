# InkCast

### Draw on your Windows screen from any tablet. Turn your phone into a wireless camera.

![A tablet draws on a Windows PC while a phone, used as its camera, puts the presenter on the screen in a blast of fire](screenshots/demo.gif)

**InkCast is a free, open-source Windows app that lets you draw on your PC screen from an iPad or Android tablet, and use your phone as a wireless camera.** Everything runs in the browser of your tablet or phone: no app to install there, no cable, no account, no subscription. Scan a QR code and start.

### **[⬇ Download InkCast for Windows](https://github.com/ssfshad/inkcast/releases/latest/download/InkCast-windows-x64.zip)**

[<img src="https://raw.githubusercontent.com/ssfshad/inkcast/stats/downloads.svg" width="330" alt="How many times InkCast has been downloaded">](https://github.com/ssfshad/inkcast/releases/latest) <img src="https://raw.githubusercontent.com/ssfshad/inkcast/stats/views.svg" width="330" alt="How many times this page has been viewed"><img src="https://komarev.com/ghpvc/?username=ssfshad-inkcast&style=pixel" width="1" height="1" alt="">

[![Latest release](https://img.shields.io/github/v/release/ssfshad/inkcast?label=version&color=ff3b30)](https://github.com/ssfshad/inkcast/releases/latest)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
![Platform: Windows](https://img.shields.io/badge/PC-Windows%2010%20%7C%2011-0078d4)
![Tablets: iPad and Android](https://img.shields.io/badge/draw%20with-iPad%20%7C%20Android-34c759)
![Camera: Android, iPhone and iPad](https://img.shields.io/badge/camera-Android%20%7C%20iPhone%20%7C%20iPad-ff9f0a)

| ✏️ Draw on anything | 📷 Use your phone as a camera | 🔥 Look like a pro |
|---|---|---|
| Pens, arrows, shapes, text, laser pointer and a whiteboard, on top of slides, PDFs, code or video | A face cam or document cam over WiFi, from any Android phone, iPhone or iPad | Float in a circle over your slides, remove your background, and appear in a blast of fire |

**Made for** teachers and tutors, YouTubers, course creators, streamers, and anyone who explains things on a screen. It works with OBS, Zoom, Google Meet, Teams and any screen recorder.

[How to start](#getting-started) · [Phone camera](#use-your-phone-as-a-camera-over-wifi-no-app-no-cable) · [Shortcuts](#pc-shortcuts) · [FAQ](#faq)

---

## ✏️ Draw on your screen from a tablet

Write on top of **anything** on your PC with an Apple Pencil, Samsung S Pen, any stylus, or your finger. The ink appears on the PC almost instantly, and your mouse and keyboard keep working normally underneath.

![Annotating a lesson slide live from a tablet](screenshots/annotate.png)

- **Pens:** pen, marker, highlighter, glowing neon, and a laser pointer that fades away on its own
- **Shapes and text:** line, arrow, curved arrow, box, circle, and text in three fonts
- **Whiteboard:** white, grid, black or green chalkboard, one tap away
- **Select and change:** draw a loop around things, then move, resize or recolor them together
- **Images:** paste, drag and drop, or pick from your tablet
- **Live view of your PC** on the tablet, so you see where you draw. Pinch to zoom in for fine detail
- **Natural gestures:** two fingers to undo, three to redo, and your palm can rest on the screen while you use a pencil
- **More than one monitor?** Choose which one to draw on

| Circle to select | Edit many things at once |
|---|---|
| ![Lasso selection](screenshots/lasso.png) | ![Selected items recolored](screenshots/select.png) |

![Whiteboard mode](screenshots/whiteboard.png)

## 📷 Turn your phone into a wireless camera

You already own a good camera: it's in your pocket. Scan a QR code, tap **Allow**, and it's live on your PC.

![Four ways to use the camera: in a frame, only you without a background, appearing in a blast, and a pause screen](screenshots/camera-studio.png)

- **Over any app:** put yourself in a **circle, square or rounded frame** on top of your slides. Drag it anywhere, scroll to resize
- **No green screen needed:** **blur** your background, make it **one color**, or **remove it** so only you are left
- **Make an entrance:** viewers see your empty room, then a **blast of fire or smoke**, and there you are
- **Test before you go live:** a private preview shows your face, light and frame first. Nothing goes on air until you press **Go live**
- **Step away:** an animated pause screen with your own words, like "Back in 5 minutes"
- **Ready for OBS:** one address gives you a clean picture with a see-through background
- **In control from the PC:** zoom, rotate, mirror, filters, phone light, up to 1080p, or 720p at 60 pictures a second
- **Private:** the video goes straight from the phone to your PC over your own WiFi, never through the internet

**It's a document camera too.** Point the phone at a notebook, a book or a circuit, and draw on top of the live picture:

![A phone filming a notebook, shown live on a Windows PC with InkCast drawings on top](screenshots/phone-camera.png)

[Set it up in a minute →](#use-your-phone-as-a-camera-over-wifi-no-app-no-cable)

## ⚡ And also

- **Control it from the keyboard** in any app, with [shortcuts](#pc-shortcuts) for undo, clear, whiteboard, go live and more
- **Android tablet over USB:** plug it in for steadier, lower lag than WiFi ([details](#connect-an-android-tablet-over-usb-lowest-lag))
- **Android phone camera over USB:** for the steadiest picture in a long recording ([details](#use-your-android-phone-as-a-camera-usb-no-app))
- **Your own colors:** a palette of up to 16 that InkCast remembers

## Requirements

- Windows 10 or 11
- Nothing else if you use the [download](#easiest-download-inkcastexe). To run from source: [Python 3.10+](https://www.python.org/downloads/) (tick **"Add python.exe to PATH"** during install)
- To draw: a tablet (iPad or Android) on the **same WiFi network** as the PC, using Safari, Chrome or another modern browser
- For the phone camera: an Android phone, iPhone or iPad on the same WiFi, and **Edge, Chrome or Brave** on the PC (most Windows PCs already have Edge)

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
| `Ctrl+Alt+G` | Phone camera: go live / end |
| `Ctrl+Alt+P` | Phone camera: pause / resume |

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

## Use your phone as a camera over WiFi (no app, no cable)

Works with Android phones, iPhones and iPads. Use it as a **face cam**, a **document camera**, or a **full-screen camera you can draw over** with InkCast.

1. In the InkCast tray menu, choose **Phone camera (WiFi)**. A window opens with a QR code.
2. Scan the code with the phone and open the link. The phone must be on the same WiFi as the PC.
3. **The first time, the phone says the page is not private.** This is expected: browsers only allow the camera on secure pages, so InkCast makes its own certificate on your PC, and the phone doesn't know it yet.
   - **Android (Chrome):** tap **Advanced → Proceed**.
   - **iPhone, iPad (Safari):** tap **Show Details → visit this website**.
4. Tap **Allow** for the camera. The picture appears on the PC. Keep the page open on the phone.

**You start in a private preview.** Only the camera window shows you; the desktop and OBS show nothing until you press **Go live** (or `Ctrl+Alt+G` in any app). Check your face, light and frame first. Press **End** to go off air.

**Appear in a blast:** click **Entrance**, choose **Fire** or **Smoke**, and **Try it, only for me** to see it. To appear in an empty room, put the phone on a stand, click **Take empty photo** and step out of the picture. When you go live, viewers see the empty room during a private 3-2-1, then the blast, then you. Choose **None** to go live at once.

Move the mouse over the picture for the controls: switch camera, light, rotate, mirror, fit window, zoom, 1080p / 720p and full screen. Shortcuts: **R** rotate, **M** mirror, **W** fit window, **F** or double-click full screen, mouse wheel zoom.

**Pause** (or **Space**, or `Ctrl+Alt+P` in any app) hides you behind an animated **PAUSED** screen until you press **Resume**. It's on the phone too. Write your own text, like "Back in 5 minutes", in **Entrance → Pause text**.

**Effects** has filters (warm, cool, vivid, black and white, and *Paper* for clearer notes), brightness, contrast, and four backgrounds: **Normal**, **Blur** (with a strength slider), **Color** (a solid color, for example a green screen) and **None**. This runs on your PC, not on the internet, and needs a little extra work from it. OBS shows the same effects, and with **None** its background is see-through.

**Frame** cuts the picture into a **Circle**, a **Square** or a **Rounded** shape, with a border in any color. Zoom and drag the picture to fit your face inside.

**On top of any app:** when you go live, the camera appears on the desktop in its frame (or, with background **None**, only you) above your slides, PDF or browser. Drag to move, and near an edge or corner it lines up by itself. Scroll to resize, double-click to hide. Your ink is drawn over it. If you only use OBS, switch **On the desktop** off in **Effects**. You can minimize the camera window, but don't close it.

**Fit window** shapes the window like the picture, so there are no black bars. When zoom cuts off the edges, **drag the picture** (or use the arrow keys) to choose which part shows. OBS follows the same rotate, mirror, zoom and position. If the picture stutters on a weak WiFi, choose **720p**. For the least delay choose **720p 60** (if your phone supports 60 pictures a second) and use 5 GHz WiFi. Press **I** to see where any delay comes from.

**In OBS**, add a **Browser Source** with the address `http://localhost:8765/camera?obs` (1920 × 1080). It shows only the picture, with no buttons, and stays empty until you press **Go live**.

The video goes straight from the phone to your PC over your own WiFi and never to the internet. Only the PC that runs InkCast can open the camera window. The phone page uses port `8766` (always one above InkCast's port).

## Use your Android phone as a camera (USB, no app)

> **Most people don't need this.** The [WiFi camera](#use-your-phone-as-a-camera-over-wifi-no-app-no-cable) is easier to set up and works with iPhones too. Use USB if your WiFi is weak, or for the steadiest picture in a long recording.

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
- The ink draws on your primary monitor by default. With more than one monitor, pick another from **Display** in the tray menu; the tablet's live view follows, and InkCast remembers your choice.

## How InkCast compares

**For drawing on the screen**

| | InkCast | Screen-drawing apps (Epic Pen, ZoomIt, gInk) | Tablet-as-monitor apps (Spacedesk, Duet, Astropad) |
|---|---|---|---|
| Draw from a tablet | Yes | No, you draw with the PC's mouse or pen | Yes |
| Mouse keeps working while you draw | Yes, the tablet has its own ink layer | No, drawing takes over the cursor | No, the pencil moves the PC's cursor |
| Works on iPad and Android | Both | n/a | Varies by app |
| Price | Free and open source | Free / paid | Free to subscription |

**For using a phone as a camera**

| | InkCast | Phone webcam apps (DroidCam, Iriun, Camo) |
|---|---|---|
| App on the phone | None, it runs in the browser | Needed |
| Draw on top of the camera from a tablet | Yes | No |
| Float over your slides in a circle, or without a background | Yes | Usually needs OBS or another program |
| Shows up as a webcam in Zoom, Meet or Teams | Through [OBS Virtual Camera](#can-i-use-my-phone-as-a-webcam-in-zoom-google-meet-or-teams), or by sharing your screen | Yes, directly |
| Price | Free and open source | Free to paid |

## FAQ

### What is InkCast?

InkCast is a free, open-source app for Windows 10 and 11 (Apache 2.0 license). It does two things: it lets you **draw live on your PC screen from an iPad, Android tablet or phone**, and it turns **an Android phone, iPhone or iPad into a wireless camera** for the PC. Teachers, YouTubers, streamers and course creators use it to explain things on screen. The tablet and phone need no app, only a browser on the same WiFi.

### How can I draw on my Windows screen from an iPad for free?

[Download InkCast](https://github.com/ssfshad/inkcast/releases/latest), start it on the PC, and scan the QR code with the iPad. Draw with an Apple Pencil, another stylus or your finger, and the ink appears on your Windows screen live, on top of any program.

### Does it work with Android tablets and the Samsung S Pen?

Yes. Open the page in Chrome on any Android tablet. S Pen, other styluses and fingers all work.

### How can I use my phone as a wireless camera on Windows without installing an app?

Start InkCast, choose **Phone camera (WiFi)** in its tray menu, scan the QR code with the phone, and tap **Allow**. The phone's camera is then live on the PC. It works with [Android phones, iPhones and iPads](#use-your-phone-as-a-camera-over-wifi-no-app-no-cable). For the steadiest picture on Android there is also a [USB mode](#use-your-android-phone-as-a-camera-usb-no-app).

### Can I use my iPhone as a camera in OBS on Windows?

Yes. Connect the iPhone as above, then add a **Browser Source** in OBS with the address `http://localhost:8765/camera?obs`. You get a clean picture with no buttons, and a see-through background if you remove yours.

### Can I use my phone as a webcam in Zoom, Google Meet or Teams?

Yes, in two ways. Share your screen with the InkCast camera floating on it, or add the camera to OBS, click **Start Virtual Camera**, and choose *OBS Virtual Camera* as your webcam in the meeting app.

### How do I put my face in a circle over PowerPoint or a PDF?

In the InkCast camera window, open **Effects**, choose the frame **Circle**, and click **Go live**. Your camera floats in a circle on top of PowerPoint, a PDF, a browser or any other program. Drag it anywhere and scroll to resize.

### Can I remove my background without a green screen?

Yes. In **Effects**, choose the background **None** to show only you, **Blur** to blur the room, or **Color** for a solid color. It runs on your PC, and nothing is uploaded.

### Is there a free Epic Pen alternative that works with an iPad or Android tablet?

InkCast does the same job of drawing on top of your screen, but you draw from a tablet instead of with the PC's mouse. Your mouse and keyboard stay free while you draw.

### Does the ink show up in OBS, Zoom or screen recordings?

Yes. The ink is drawn on your real screen, so anything that captures the screen (OBS, Streamlabs, Zoom, Teams, Google Meet, the Xbox Game Bar recorder) captures it too.

### Can I use it as a whiteboard for online teaching?

Yes. Tap **Board** and pick a white, grid, black or green chalkboard background, and tap **Screen** to go back. Each keeps its own drawings.

### Do I need to install an app on the tablet or phone?

No. Both run in the browser. You can add the page to the tablet's home screen to open it full screen like an app.

### Is InkCast private? Does it need the internet?

It needs the internet only to download it. After that the PC, tablet and phone talk directly over your own WiFi: drawings and video are never sent to the cloud. (Pasting an image link is the exception: the PC downloads that image.)

### Is there lag?

Very little on a normal home network. For drawing, only pen coordinates travel over WiFi, not video. A cable from the PC to the router and 5 GHz WiFi on the tablet or phone give the best results, and an Android tablet can [connect over USB](#connect-an-android-tablet-over-usb-lowest-lag) to skip WiFi entirely.

### Why can an Android tablet connect over USB but an iPad can't?

Android has a built-in developer tool called adb. When USB debugging is on, adb can pass network traffic through the cable: the tablet opens `http://localhost:8765` and adb carries it to InkCast on the PC. iPads have nothing like that for Windows. Apple only lets iPads talk to a PC over USB through its own apps (like iTunes), and those can't forward a web page. The one exception is a cellular iPad with **Personal Hotspot**, which can share a network over the cable, but that needs a mobile data plan. On iPad, the best setup is the PC wired to the router and the iPad on 5 GHz WiFi.

### Does it work on Mac or Linux?

Not officially. The PC side is built and tested for Windows 10 and 11. Most of it is cross-platform Python, but keyboard shortcuts and fonts are Windows-specific for now.

## Building InkCast.exe

To build the download yourself, install [Python from python.org](https://www.python.org/downloads/) (not Anaconda) and run:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

It makes a clean environment in `build\`, then puts `InkCast.exe` in `dist\InkCast\` and the zip for a release in `dist\InkCast-windows-x64.zip`.

## How it works

`inkcast.py` runs three things (the phone camera is in `wificam.py`, and its window on the desktop in `camfloat.py`):

1. A transparent, always-on-top window that ignores mouse input and renders the ink with Qt. Only the part of the screen that changed is repainted.
2. A small web server that serves the tablet page and receives pen input over a WebSocket. Strokes are sent the moment they happen, and moving or resizing a selection sends a single tiny transform instead of all the points.
3. A screen capture that sends a low-resolution preview back to the tablet. It slows down while you draw so the pen gets the network first.

Text uses the same font files on both ends (the PC shares its fonts with the tablet), so text looks the same in both places.

## Built with

The USB camera and USB tablet features (both optional) use [scrcpy](https://github.com/Genymobile/scrcpy) by Genymobile (Apache License 2.0). It's downloaded from its official release on first use and isn't bundled with InkCast.

The background effects use [MediaPipe Selfie Segmentation](https://www.npmjs.com/package/@mediapipe/selfie_segmentation) by Google (Apache License 2.0), included in `vendor/`.

## License

[Apache License 2.0](LICENSE)

## Thank you

InkCast gets better because people share their work. ❤️

- **[Sarath Divakaran](https://github.com/Sarath-D)** added [drawing on any monitor](https://github.com/ssfshad/inkcast/pull/2), the first pull request merged into InkCast.

Want to help too? [Report a problem or suggest an idea](https://github.com/ssfshad/inkcast/issues), or send a pull request. If InkCast helps you, a ⭐ helps other people find it.
