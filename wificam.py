"""
InkCast phone camera over WiFi, with no app and no cable.

The phone opens https://<this PC>:8766 and shares its camera. The PC shows it at
http://localhost:8765/camera, in its own window or as an OBS Browser Source.
The video goes straight from the phone to that window (WebRTC). This file only
introduces the two to each other and never sees the picture.

- Browsers allow the camera on secure (https) pages only, so InkCast makes its own
  certificate on first use. That is why the phone shows a warning the first time.
- The https part starts only when the camera window is opened.
- The camera window works only on this PC. Other devices on the WiFi can't open it.
"""
import asyncio
import datetime
import io
import ipaddress
import json
import math
import os
import re
import secrets
import socket
import ssl
import subprocess
import sys
import threading
import time
import webbrowser

from aiohttp import web

POLL_SECONDS = 20       # how long a phone's "anything new?" request waits for an answer
AI_DIR = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))),
                      "vendor", "selfie_segmentation")     # finds the person, for background blur
AI_TYPES = {".js": "text/javascript", ".wasm": "application/wasm"}
ANSWER_SECONDS = 12     # how long the PC window gets to answer a phone


def data_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    d = os.path.join(base, "InkCast")
    os.makedirs(d, exist_ok=True)
    return d


def ensure_cert(folder, ips):
    """Path of a PEM file with this PC's own certificate and key, made on first use."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    path = os.path.join(folder, "camera-cert.pem")
    now = datetime.datetime.now(datetime.timezone.utc)
    try:
        with open(path, "rb") as f:
            old = x509.load_pem_x509_certificate(f.read())
        if old.not_valid_after_utc > now + datetime.timedelta(days=14):
            return path     # keep the same one, so phones that accepted it aren't asked again
    except (OSError, ValueError):
        pass

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "InkCast on this PC")])
    names = [x509.DNSName("localhost")] + [x509.IPAddress(ipaddress.ip_address(i)) for i in ips]
    cert = (x509.CertificateBuilder()
            .subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=800))    # iPhones refuse more than 825 days
            .add_extension(x509.SubjectAlternativeName(names), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    pem = (key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption())
           + cert.public_bytes(serialization.Encoding.PEM))
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)
    return path


def qr_svg(text):
    """QR code as an SVG string, or "" if the qrcode package isn't installed."""
    try:
        import qrcode
    except ImportError:
        return ""
    qr = qrcode.QRCode(border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(text)
    qr.make(fit=True)
    m = qr.get_matrix()
    path = "".join(f"M{x} {y}h1v1h-1z" for y, row in enumerate(m) for x, dark in enumerate(row) if dark)
    return (f'<svg viewBox="0 0 {len(m)} {len(m)}" shape-rendering="crispEdges">'
            f'<path fill="#fff" d="M0 0h{len(m)}v{len(m)}H0z"/><path d="{path}"/></svg>')


def show_real_ip(sdp, ip):
    """Browsers hide their address as <random>.local, which many phones can't look up. Put the real one in."""
    if not ip or ip.startswith("127."):
        return sdp
    return re.sub(r"(?m)^(a=candidate:\S+ \d+ \S+ \d+ )[0-9a-fA-F-]+\.local ", lambda m: m.group(1) + ip + " ", sdp)


class WifiCam:
    def __init__(self, port, local_ip, all_ips):
        self.port = port                # normal InkCast port; the phone page uses the next one
        self.https_port = int(os.environ.get("INKCAST_CAMERA_PORT") or port + 1)
        self.local_ip, self.all_ips = local_ip, all_ips
        self.viewers = {}               # id -> websocket of a PC window
        self.phone = None               # id of the phone in use; a newer phone takes over
        self.answers = {}               # offer id -> future
        self.loop = None
        self.obs = set()                # ids of the viewers that are OBS
        self.control = None             # id of the camera window in charge: the newest
        self.air = "live"               # preview, room or live: what OBS shows. Without a camera window OBS is simply live
        self.photo = None               # the room without the person, for OBS
        self.floating = None            # id of the window that puts the person on the desktop
        self.on_frame = lambda data: None   # set by inkcast.py: RGBA picture for the desktop, b"" to stop
        self.view = None                # rotate / zoom / position, shared by the window and OBS
        self.version = 0                # goes up whenever a waiting phone should look again
        self.changed = asyncio.Event()
        self.error = None
        self.runner = None
        self.lock = asyncio.Lock()

    def bump(self):
        self.version += 1
        self.changed.set()
        self.changed = asyncio.Event()

    # ---- https side, for the phone
    async def start_https(self):
        async with self.lock:
            if self.runner:
                return
            self.error = None
            runner = None
            try:
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.load_cert_chain(ensure_cert(data_dir(), sorted({self.local_ip(), *self.all_ips()})))
                app = web.Application(client_max_size=1024 * 1024)
                app.router.add_get("/", self.phone_page)
                app.router.add_get("/icon.png", self.icon)
                app.router.add_post("/hello", self.phone_hello)
                app.router.add_get("/poll", self.phone_poll)
                app.router.add_post("/offer", self.phone_offer)
                app.router.add_post("/bye", self.phone_bye)
                runner = web.AppRunner(app, access_log=None)
                await runner.setup()
                await web.TCPSite(runner, "0.0.0.0", self.https_port, ssl_context=ctx).start()
                self.runner = runner
            except Exception as e:
                if runner:
                    await runner.cleanup()
                if isinstance(e, ImportError):
                    self.error = (f"A part of InkCast is missing ({e}). Download InkCast again." if getattr(sys, "frozen", False)
                                  else "One package is missing. Close InkCast and run: python -m pip install cryptography")
                elif isinstance(e, OSError):
                    self.error = f"Port {self.https_port} could not be opened. Another program may be using it."
                else:
                    self.error = f"The camera could not start: {e}"
                print("Phone camera:", e)

    @staticmethod
    def _same_site(request):
        origin = request.headers.get("Origin")
        if origin and origin != f"https://{request.host}":
            raise web.HTTPForbidden()

    async def icon(self, _request):
        return web.Response(body=_png(256), content_type="image/png", headers={"Cache-Control": "max-age=86400"})

    async def phone_page(self, _request):
        return web.Response(text=PHONE_PAGE, content_type="text/html", headers={"Cache-Control": "no-store"})

    async def phone_hello(self, request):
        self._same_site(request)
        self.phone = secrets.token_hex(8)
        print("Phone camera connected:", request.remote)
        self.bump()
        return web.json_response({"sid": self.phone})

    async def phone_poll(self, request):
        """Tells the phone which PC windows want the picture. Waits until that changes."""
        sid = request.query.get("sid")
        try:
            seen = int(request.query.get("v", "-1"))
        except ValueError:
            seen = -1
        if sid == self.phone and seen == self.version:
            try:
                await asyncio.wait_for(self.changed.wait(), POLL_SECONDS)
            except asyncio.TimeoutError:
                pass
        if sid != self.phone:
            return web.json_response({"gone": True, "other": self.phone is not None})
        return web.json_response({"v": self.version, "viewers": list(self.viewers)})

    async def phone_offer(self, request):
        self._same_site(request)
        d = await request.json()
        ws = self.viewers.get(d.get("viewer"))
        if d.get("sid") != self.phone or ws is None:
            raise web.HTTPGone()
        oid = secrets.token_hex(8)
        fut = self.answers[oid] = asyncio.get_running_loop().create_future()
        try:
            await ws.send_json({"t": "offer", "oid": oid, "sdp": show_real_ip(str(d.get("sdp", "")), request.remote)})
            sdp = await asyncio.wait_for(fut, ANSWER_SECONDS)
        except (asyncio.TimeoutError, ConnectionError):
            raise web.HTTPGatewayTimeout()
        finally:
            self.answers.pop(oid, None)
        return web.json_response({"sdp": show_real_ip(sdp, self.local_ip())})

    async def phone_bye(self, request):
        self._same_site(request)
        if (await request.text()) == self.phone:
            self.phone = None
            self.bump()
        return web.Response()

    # ---- http side, for the window on this PC
    def add_routes(self, app):
        app.router.add_get("/camera", self.viewer_page)
        app.router.add_get("/camera/ws", self.viewer_ws)
        app.router.add_get("/camera/icon.png", self.icon)
        app.router.add_get("/camera/ai/{name}", self.ai_file)

    def _this_pc_only(self, request):
        """The camera picture is private: refuse other devices, and other websites open on this PC."""
        here = {f"{h}:{self.port}" for h in ("localhost", "127.0.0.1")}
        origin = request.headers.get("Origin")
        if (request.remote not in ("127.0.0.1", "::1") or request.host not in here
                or (origin and origin not in {"http://" + h for h in here})):
            raise web.HTTPForbidden(text="The camera window opens only on the PC that runs InkCast.")

    async def viewer_page(self, request):
        self._this_pc_only(request)
        return web.Response(text=VIEWER_PAGE, content_type="text/html",
                            headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"})

    async def ai_file(self, request):
        self._this_pc_only(request)
        name = request.match_info["name"]
        if not re.fullmatch(r"selfie_segmentation[a-z_]*\.(js|wasm|tflite|binarypb)", name):
            raise web.HTTPNotFound()
        path = os.path.join(AI_DIR, name)
        if not os.path.isfile(path):
            raise web.HTTPNotFound()
        kind = AI_TYPES.get(os.path.splitext(name)[1], "application/octet-stream")
        return web.FileResponse(path, headers={"Content-Type": kind})

    def press(self, button):
        """From the GUI thread (shortcuts): like the button "go" (Go live) or "hold" (Pause) in the camera window. False if no camera window is open."""
        ws = self.viewers.get(self.control)
        if ws is None or ws.closed or not self.loop:
            return False
        asyncio.run_coroutine_threadsafe(ws.send_json({"t": button}), self.loop)
        return True

    async def tell(self, msg, *skip):
        for vid, ws in list(self.viewers.items()):
            if vid not in skip and not ws.closed:
                await ws.send_json(msg)

    def tell_floating(self, **msg):
        """From the GUI thread to the window that sends the pictures."""
        ws = self.viewers.get(self.floating)
        if ws is not None and not ws.closed and self.loop:
            asyncio.run_coroutine_threadsafe(ws.send_json({"t": "float", "obs": len(self.obs), **msg}), self.loop)

    async def viewer_ws(self, request):
        self._this_pc_only(request)
        self.loop = asyncio.get_running_loop()
        ws = web.WebSocketResponse(heartbeat=15, compress=False, max_msg_size=17 * 1024 * 1024)
        await ws.prepare(request)
        await self.start_https()        # also covers OBS opening the page by itself
        ip = self.local_ip()
        url = f"https://{ip}:{self.https_port}"
        obs = "obs" in request.query
        if not obs and not (self.air == "live" and (self.obs or self.control)):
            # a new camera window starts with a private preview, unless something is on air already
            self.air, self.photo = "preview", None
            await self.tell({"t": "air", "air": self.air, "photo": None})
        await ws.send_json({"t": "hello", "air": self.air, "photo": self.photo, "url": url, "qr": qr_svg(url), "error": self.error, "view": self.view,
                            "others": [f"https://{i}:{self.https_port}" for i in self.all_ips() if i != ip]})
        vid = secrets.token_hex(8)
        self.viewers[vid] = ws
        if obs:
            self.obs.add(vid)
        else:
            old, self.control = self.viewers.get(self.control), vid
            if old is not None and not old.closed:
                await old.send_json({"t": "control", "on": False})
        self.bump()
        try:
            async for m in ws:
                if m.type == web.WSMsgType.BINARY and vid == self.floating:
                    self.on_frame(m.data)
                if m.type != web.WSMsgType.TEXT:
                    continue
                try:
                    d = json.loads(m.data)
                except ValueError:
                    continue
                if d.get("t") == "float":
                    if d.get("on"):
                        self.floating = vid
                    elif vid == self.floating:
                        self.floating = None
                        self.on_frame(b"")
                    continue
                if d.get("t") == "air":
                    if vid == self.control:
                        if d.get("air") in ("preview", "room", "live"):
                            self.air = d["air"]
                        if isinstance(d.get("run"), dict):
                            self.air = "live" if d["run"].get("to") == "live" else "room"
                        if "photo" in d:
                            self.photo = d["photo"]
                        await self.tell(d, vid)
                    continue
                if d.get("t") == "view" and isinstance(d.get("view"), dict):
                    self.view = d["view"]
                    for other in list(self.viewers.values()):
                        if other is not ws and not other.closed:
                            await other.send_json({"t": "view", "view": self.view})
                    continue
                fut = self.answers.get(d.get("oid"))
                if d.get("t") == "answer" and fut and not fut.done():
                    fut.set_result(str(d.get("sdp", "")))
        finally:
            self.viewers.pop(vid, None)
            self.obs.discard(vid)
            if vid == self.control:
                self.control = next((v for v in reversed(self.viewers) if v not in self.obs), None)
                last = self.viewers.get(self.control)
                if last is not None and not last.closed:
                    await last.send_json({"t": "control", "on": True})
            if vid == self.floating:
                self.floating = None
                self.on_frame(b"")
            self.bump()
        return ws


# --------------------------------------------------------------------------- the window on the PC

def camera_icon(size):
    """InkCast's red circle, with a camera that has a drawn line on it."""
    from PIL import Image, ImageDraw
    k = 16                          # drawn 16 times larger, then scaled down: smooth edges
    im = Image.new("RGBA", (64 * k, 64 * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    red = "#ff3b30"
    d.ellipse([k, k, 63 * k, 63 * k], fill=red)
    d.rounded_rectangle([12 * k, 20 * k, 41 * k, 44 * k], 6 * k, fill="white")
    d.polygon([(44 * k, 29 * k), (53 * k, 22.5 * k), (53 * k, 41.5 * k), (44 * k, 35 * k)], fill="white")
    d.line([(44 * k, 29 * k), (53 * k, 22.5 * k), (53 * k, 41.5 * k), (44 * k, 35 * k), (44 * k, 29 * k)], fill="white", width=2 * k, joint="curve")
    w = 4 * k                       # a line drawn by hand
    pts = [((18.5 + n * 0.2) * k, (32 - 4.6 * math.sin(n * 0.2 / 16 * 4 * math.pi)) * k) for n in range(81)]
    for x, y in pts:
        d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=red)
    return im.resize((size, size), Image.LANCZOS)


def _png(size):
    out = io.BytesIO()
    camera_icon(size).save(out, "PNG")
    return out.getvalue()


def _set_taskbar_icon():
    """The browser gives its window its own small icon: put InkCast's camera there. Only cosmetic, so errors don't matter."""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32")
        path = os.path.join(data_dir(), "camera.ico")
        sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
        camera_icon(256).save(path, sizes=[(s, s) for s in sizes], append_images=[camera_icon(s) for s in sizes])
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                               wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
        IMAGE_ICON, LR_LOADFROMFILE, WM_SETICON, SMTO_ABORTIFHUNG = 1, 0x10, 0x80, 2
        icons = [(0, user32.LoadImageW(None, path, IMAGE_ICON, 32, 32, LR_LOADFROMFILE)),       # title bar
                 (1, user32.LoadImageW(None, path, IMAGE_ICON, 64, 64, LR_LOADFROMFILE))]       # taskbar
        found = []
        title, kind = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def look(hwnd, _):
            user32.GetWindowTextW(hwnd, title, 64)
            user32.GetClassNameW(hwnd, kind, 64)
            # exactly this title: a tab in a normal browser window has the browser's name behind it
            if title.value == "InkCast Camera" and kind.value.startswith("Chrome_WidgetWin"):
                found.append(hwnd)
            return True

        for _ in range(40):             # the window needs a moment to open, and sets its own icon first
            time.sleep(0.5)
            found.clear()
            user32.EnumWindows(look, 0)
            for hwnd in found:
                for which, icon in icons:
                    if icon:
                        user32.SendMessageTimeoutW(hwnd, WM_SETICON, which, icon, SMTO_ABORTIFHUNG, 200, None)
    except Exception as e:
        print("Camera icon:", e)

# All of these can show a page as a plain window. Most Windows PCs have Edge, but not every one.
BROWSERS = (("msedge.exe", r"Microsoft\Edge\Application"), ("chrome.exe", r"Google\Chrome\Application"),
            ("brave.exe", r"BraveSoftware\Brave-Browser\Application"), ("vivaldi.exe", r"Vivaldi\Application"))


def _browser_exe():
    if sys.platform != "win32":
        return None
    import winreg
    folders = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "LOCALAPPDATA")]
    for exe, sub in BROWSERS:
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                    p = winreg.QueryValue(k, None).strip('"')
                if os.path.isfile(p):
                    return p
            except OSError:
                pass
        for folder in folders:
            p = os.path.join(folder, sub, exe) if folder else ""
            if p and os.path.isfile(p):
                return p
    return None


def open_window(port):
    url = f"http://localhost:{port}/camera"
    exe = _browser_exe()
    if exe:
        try:
            # Its own profile, so these switches always apply: without them Windows freezes the picture
            # whenever another window covers it, and OBS would record a still image.
            subprocess.Popen([exe, f"--app={url}", "--window-size=1180,740",
                              f"--user-data-dir={os.path.join(data_dir(), 'camera-window')}",
                              "--no-first-run", "--no-default-browser-check",
                              "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
                              "--disable-background-timer-throttling", "--autoplay-policy=no-user-gesture-required",
                              "--disable-features=CalculateNativeWinOcclusion"])
            threading.Thread(target=_set_taskbar_icon, daemon=True).start()
            return
        except OSError:
            pass
    webbrowser.open(url)


# --------------------------------------------------------------------------- page on the phone

PHONE_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover,user-scalable=no">
<title>InkCast Camera</title><link rel="icon" href="/icon.png"><link rel="apple-touch-icon" href="/icon.png">
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{margin:0;height:100%;background:#000;color:#f2f2f7;font:16px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;overflow:hidden}
video{position:fixed;inset:0;width:100%;height:100%;object-fit:contain}
#top{position:fixed;top:calc(env(safe-area-inset-top) + 12px);left:0;right:0;text-align:center;pointer-events:none}
#st{display:inline-block;padding:7px 14px;border-radius:99px;background:rgba(28,28,30,.85);font-weight:600;font-size:14px}
#st:before{content:"";display:inline-block;width:9px;height:9px;border-radius:9px;background:#ff9f0a;margin-right:8px}
#st.ok:before{background:#30d158}#st.live{background:#d92d3a}#st.live:before{background:#fff}#st.bad:before{background:#ff453a}
#bar{position:fixed;bottom:calc(env(safe-area-inset-bottom) + 14px);left:12px;right:12px;display:flex;flex-direction:column;align-items:center;gap:12px}
#btns{display:flex;gap:10px;flex-wrap:wrap;justify-content:center}
button{min-height:48px;padding:0 18px;border:0;border-radius:14px;background:rgba(44,44,46,.92);color:#fff;font:600 16px system-ui,-apple-system,sans-serif}
button.on{background:#ffd60a;color:#000}
#zoom{width:min(320px,80vw);height:32px;accent-color:#ffd60a}
#msg{position:fixed;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;padding:28px;text-align:center;background:#1c1c1e}
#msg h1{margin:0;font-size:22px}#msg p{margin:0;max-width:34em;color:#c7c7cc}
[hidden]{display:none!important}
</style></head><body>
<video id="v" playsinline muted autoplay></video>
<div id="top"><span id="st">Starting...</span></div>
<div id="bar" hidden>
  <input id="zoom" type="range" aria-label="Zoom" hidden>
  <div id="btns"><button id="hold">Pause</button><button id="flip">Switch camera</button><button id="light" hidden>Light</button><button id="q"></button></div>
</div>
<div id="msg"><h1>Tap Allow to share your camera</h1><p>The picture goes only to your PC, over your own WiFi.</p><button id="go" hidden>Try again</button></div>
<script>
const $=id=>document.getElementById(id), v=$('v');
const store=(k,d)=>{try{return localStorage.getItem(k)||d}catch(e){return d}}, save=(k,x)=>{try{localStorage.setItem(k,x)}catch(e){}};
const SIZES={'1080p':[1920,1080,12e6,30],'720p':[1280,720,7e6,30],'720p 60':[1280,720,10e6,60]};      // width, height, bits, pictures a second
let facing=store('facing','user'), q=store('q','1080p'), stream=null, track=null, light=false, hold=false, air='', sid=null, lock=null, busy=null, ended=false;
if(!SIZES[q])q='1080p';
const peers=new Map();      // viewer id -> {pc, dc}
let wanted=new Set();       // viewer ids the PC asked for

function say(title,text,retry){$('msg').hidden=false;$('msg').children[0].textContent=title;$('msg').children[1].textContent=text;$('go').hidden=!retry;$('bar').hidden=true}
function status(){
  const live=[...peers.values()].some(p=>p.pc.connectionState==='connected');
  $('st').className=live&&!hold?(air==='live'?'live':'ok'):'';
  $('st').textContent=live?(hold?'Paused on your PC':air==='live'?'LIVE':'Preview on your PC'):(sid?'Waiting for the camera window on your PC':'Connecting to your PC...');
}
const caps=()=>{try{return track&&track.getCapabilities?track.getCapabilities():{}}catch(e){return {}}};
const sets=()=>{try{return track?track.getSettings():{}}catch(e){return {}}};

// ---- camera
function startCam(){ return busy=(busy||Promise.resolve()).catch(()=>{}).then(openCam); }   // one at a time
async function openCam(){
  if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia){
    say('This browser can\u2019t share the camera','Open this address in Chrome (Android) or Safari (iPhone and iPad). It must start with https://');return}
  if(track){track.onended=null;track.stop()}          // phones can't open two cameras at once
  const [w,h,,fps]=SIZES[q];
  try{
    stream=await navigator.mediaDevices.getUserMedia({audio:false,video:{facingMode:{ideal:facing},width:{ideal:w},height:{ideal:h},frameRate:{ideal:fps}}});
  }catch(e){
    track=null;
    if(e.name==='NotAllowedError')say('The camera is blocked','Allow the camera for this page in your browser\u2019s settings, then tap Try again.',true);
    else if(e.name==='NotReadableError')say('The camera is busy','Close other apps that are using the camera, then tap Try again.',true);
    else say('The camera could not start',e.message||e.name,true);
    return}
  track=stream.getVideoTracks()[0]; light=false; try{track.contentHint='motion'}catch(e){}
  track.onended=()=>{if(!document.hidden)startCam()};
  v.srcObject=stream; v.play().catch(()=>{});
  v.style.transform=facing==='user'?'scaleX(-1)':'';  // like a mirror, on the phone only
  $('msg').hidden=true; $('bar').hidden=false;
  for(const p of peers.values()){ await p.sender.replaceTrack(track).catch(()=>{}); tune(p.sender) }
  join(); ui(); keepAwake();
}
function ui(){
  const c=caps(), s=sets(), z=$('zoom');
  $('q').textContent=q; $('light').hidden=!c.torch; $('light').className=light?'on':'';
  z.hidden=!(c.zoom&&c.zoom.max>c.zoom.min);
  if(!z.hidden){z.min=c.zoom.min;z.max=c.zoom.max;z.step=c.zoom.step||.1;z.value=s.zoom||c.zoom.min}
  tell();
}
function setZoom(x){ $('zoom').value=x; if(track)track.applyConstraints({advanced:[{zoom:+x}]}).catch(()=>{}) }
function setLight(on){ if(track)track.applyConstraints({advanced:[{torch:on}]}).then(()=>{light=on;ui()}).catch(()=>{}) }
function setFacing(f){ facing=f==='user'?'user':'environment';save('facing',facing);startCam() }
function setHold(on){ hold=on;$('hold').textContent=on?'Resume':'Pause';$('hold').className=on?'on':'';status();tell() }
function setQ(x){ if(SIZES[x]){q=x;save('q',q);startCam()} }
$('flip').onclick=()=>setFacing(facing==='user'?'environment':'user');
$('light').onclick=()=>setLight(!light);
$('hold').onclick=()=>setHold(!hold);
$('q').onclick=()=>{const k=Object.keys(SIZES);setQ(k[(k.indexOf(q)+1)%k.length])};
$('zoom').oninput=e=>{setZoom(e.target.value);tell()};
$('go').onclick=()=>{ if(ended)location.reload(); else {$('go').hidden=true;startCam().then(run)} };

// ---- the PC window can use the same controls
function tell(only){
  const c=caps(), z=c.zoom&&c.zoom.max>c.zoom.min?{min:c.zoom.min,max:c.zoom.max,step:c.zoom.step||.1,value:+$('zoom').value}:null;
  const m=JSON.stringify({facing,q,light,hold,torch:!!c.torch,zoom:z,paused:document.hidden});
  for(const p of only?[only]:peers.values()) if(p.dc.readyState==='open')p.dc.send(m);
}
function control(m){ const d=JSON.parse(m); if('air' in d){air=d.air;status()}
  if('facing' in d)setFacing(d.facing); if('q' in d)setQ(d.q); if('light' in d)setLight(!!d.light); if('hold' in d)setHold(!!d.hold); if('zoom' in d)setZoom(d.zoom); }

// ---- connection
const post=(u,b)=>fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b||{})});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function gathered(pc){ return pc.iceGatheringState==='complete'?Promise.resolve():Promise.race([sleep(1500),
  new Promise(r=>pc.addEventListener('icegatheringstatechange',()=>pc.iceGatheringState==='complete'&&r()))]) }
async function tune(sender){
  try{ const p=sender.getParameters(); if(!p.encodings||!p.encodings.length)return;
    p.encodings[0].maxBitrate=SIZES[q][2]; p.encodings[0].maxFramerate=SIZES[q][3]; p.encodings[0].priority=p.encodings[0].networkPriority='high';
    p.degradationPreference='maintain-framerate'; await sender.setParameters(p); }catch(e){}
}
// Start at full quality. Without this the picture is blurry for the first seconds.
function quickStart(sdp){
  const L=sdp.split('\r\n'), out=[];
  const real=new Set(L.map(l=>/^a=rtpmap:(\d+) (H264|VP8|VP9|AV1|H265)\//i.exec(l)).filter(Boolean).map(m=>m[1]));
  const has=new Set(L.map(l=>/^a=fmtp:(\d+) /.exec(l)).filter(Boolean).map(m=>m[1])), B='x-google-start-bitrate=5000';
  for(const l of L){ let m;
    if((m=/^a=fmtp:(\d+) /.exec(l))&&real.has(m[1])){out.push(l+';'+B);continue}
    out.push(l);
    if((m=/^a=rtpmap:(\d+) /.exec(l))&&real.has(m[1])&&!has.has(m[1]))out.push('a=fmtp:'+m[1]+' '+B);
  } return out.join('\r\n');
}
function drop(id){ const p=peers.get(id); if(p){peers.delete(id);clearTimeout(p.t);p.pc.onconnectionstatechange=null;p.pc.close();status()} }
async function connect(id){
  const pc=new RTCPeerConnection(), p={pc,t:0};
  peers.set(id,p);
  const tr=pc.addTransceiver(track,{direction:'sendonly',streams:[stream]}); p.sender=tr.sender;
  try{ // H.264 uses the phone's video chip: smoother, and the phone stays cooler
    const c=RTCRtpSender.getCapabilities('video').codecs, h=x=>/h264/i.test(x.mimeType);
    tr.setCodecPreferences([...c.filter(h),...c.filter(x=>!h(x))]); }catch(e){}
  p.dc=pc.createDataChannel('ctl'); p.dc.onopen=()=>tell(p); p.dc.onmessage=e=>control(e.data);
  pc.onconnectionstatechange=()=>{ status(); clearTimeout(p.t);
    if(pc.connectionState==='connected')tune(p.sender);
    if(pc.connectionState==='failed')again(id,p,300);
    if(pc.connectionState==='disconnected')p.t=setTimeout(()=>again(id,p,0),3000); };
  p.t=setTimeout(()=>{if(pc.connectionState!=='connected')again(id,p,0)},15000);
  try{
    await pc.setLocalDescription(await pc.createOffer()); await gathered(pc);
    const r=await post('/offer',{sid,viewer:id,sdp:pc.localDescription.sdp});
    if(!r.ok)throw new Error(r.status);
    await pc.setRemoteDescription({type:'answer',sdp:quickStart((await r.json()).sdp)});
  }catch(e){ again(id,p,1500) }
}
async function again(id,p,ms){ if(peers.get(id)!==p)return; drop(id); await sleep(ms); if(wanted.has(id)&&!peers.has(id)&&track)connect(id) }

const join=()=>{ if(track)for(const id of wanted)if(!peers.has(id))connect(id) };

let running=false;
async function run(){
  if(running||!track)return; running=true;
  let ver=-1;
  while(!ended){
    try{
      if(!sid){ const r=await post('/hello'); if(!r.ok)throw 0; sid=(await r.json()).sid; ver=-1; status() }
      const r=await fetch(`/poll?sid=${sid}&v=${ver}`,{cache:'no-store'}); if(!r.ok)throw 0;
      const d=await r.json();
      if(d.gone&&d.other){ // another phone took over
        ended=true; for(const id of [...peers.keys()])drop(id); track.onended=null; track.stop();
        say('Another phone is now the camera','Only one phone can be the camera at a time.',true); $('go').textContent='Use this phone'; break }
      if(d.gone){sid=null;continue}
      ver=d.v; wanted=new Set(d.viewers);
      for(const id of [...peers.keys()])if(!wanted.has(id))drop(id);
      join(); status();
    }catch(e){ if(![...peers.values()].some(p=>p.pc.connectionState==='connected')){$('st').className='bad';$('st').textContent='Can\u2019t reach InkCast on your PC. Trying again...'} await sleep(1500) }
  }
}

// ---- keep the screen on, and recover after switching apps
async function keepAwake(){ try{ if(!lock||lock.released)lock=await navigator.wakeLock.request('screen') }catch(e){} }
document.addEventListener('visibilitychange',()=>{ tell(); if(document.hidden||ended)return; keepAwake(); if(track&&(track.readyState==='ended'||track.muted))startCam(); });
addEventListener('pagehide',()=>{ if(sid&&!ended)navigator.sendBeacon('/bye',sid) });
addEventListener('pageshow',e=>{ if(e.persisted)location.reload() });

startCam().then(run);
</script></body></html>
"""

# --------------------------------------------------------------------------- page in the PC window

VIEWER_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>InkCast Camera</title><link rel="icon" type="image/png" sizes="256x256" href="/camera/icon.png">
<style>
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:#000;color:#f2f2f7;font:15px/1.45 'Segoe UI',system-ui,sans-serif;overflow:hidden}
body.idle{cursor:none}
#v{position:absolute;left:50%;top:50%;max-width:none;background:#000;object-fit:fill;touch-action:none}
#c{position:absolute;left:50%;top:50%;max-width:none;pointer-events:none}
#frame{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);overflow:hidden}
#still{position:absolute;left:50%;top:50%;max-width:none;pointer-events:none;display:none}
.st-still #still{display:block}.st-still #v,.st-still #c,.st-none #frame{visibility:hidden}
#boom{position:fixed;inset:0;width:100%;height:100%;pointer-events:none}
#badge{position:absolute;top:14px;right:14px;padding:6px 12px;border-radius:99px;background:rgba(28,28,30,.92);color:#fff;font-weight:700;font-size:13px;pointer-events:none;transition:opacity .2s}
#badge.live{background:#d92d3a}#badge.room{background:#ffd60a;color:#000}.idle #badge.live{opacity:0}
#count{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;pointer-events:none;color:#fff;text-shadow:0 2px 18px rgba(0,0,0,.75)}
body.counting #fx,body.counting #en{visibility:hidden}
#countN{font-size:min(38vh,320px);line-height:1;font-weight:800;font-variant-numeric:tabular-nums}#countText{font-size:min(6vh,40px);font-weight:700}
#pause{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);pointer-events:none}
#ring{position:absolute;inset:0;border:0 solid #fff;border-radius:inherit;pointer-events:none}
#v.move{cursor:grab}#v.drag{cursor:grabbing}
#wait{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;gap:36px;padding:24px;background:#1c1c1e;overflow:auto}
#qr{flex:none;width:min(300px,42vw,70vh)}#qr svg{display:block;width:100%;border-radius:12px}
#how{max-width:25em}#how h1{font-size:21px;margin:0 0 10px}
ol{margin:0 0 14px;padding-left:20px}li{margin:7px 0}
#url{font-weight:700;font-size:18px;user-select:all;overflow-wrap:anywhere}
.mut{color:#a1a1a6;font-size:13px}#err{color:#ff9f0a;font-weight:600}
#note{position:absolute;top:16px;left:50%;transform:translateX(-50%);padding:8px 16px;border-radius:99px;background:rgba(28,28,30,.9);font-weight:600}
#info{position:absolute;top:12px;left:12px;padding:10px 14px;border-radius:10px;background:rgba(28,28,30,.92);font-size:14px;line-height:1.6;white-space:pre;font-variant-numeric:tabular-nums;pointer-events:none}
#ui{position:absolute;left:12px;right:12px;bottom:16px;display:flex;flex-direction:column;align-items:center;gap:8px;pointer-events:none;transition:opacity .2s}
#bar,#fx,#en{pointer-events:auto;padding:8px;border-radius:14px;background:rgba(28,28,30,.94)}
#bar{display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:6px}
#fx,#en{align-self:flex-end;max-height:calc(100vh - 175px);overflow:auto;scrollbar-width:thin;scrollbar-color:#636366 transparent;padding:14px 16px;display:grid;gap:12px;width:min(360px,100%)}#fx .row.end,#en .row.end{position:sticky;bottom:-14px;margin:0 -16px -14px;padding:10px 16px 14px;background:#1c1c1e;border-radius:0 0 14px 14px}#fx .row,#en .row{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
#fx label{justify-content:space-between;padding:0;gap:14px}#fx input{flex:1;max-width:210px}
#ptl{padding:0;justify-content:space-between}#ptext{flex:1;min-width:0;max-width:220px;height:36px;padding:0 10px;border:1px solid #636366;border-radius:9px;background:#1c1c1e;color:#fff;font:600 14px 'Segoe UI',system-ui,sans-serif}
#fx input[type=color]{flex:none;width:52px;height:32px;padding:2px;border:0;border-radius:8px;background:#3a3a3c;cursor:pointer}
.sw{width:32px;height:32px;padding:0;border:2px solid #636366}.sw.on{border-color:#ffd60a}
/* only the person: the video stays there, unseen, for the mouse and for its frames */
.cut #v{opacity:0}.cut.none body{background:#fff repeating-conic-gradient(#d1d1d6 0 25%,#fff 0 50%) 0 0/28px 28px}
.idle #ui{opacity:0}.idle #bar,.idle #fx,.idle #en{pointer-events:none}
button{height:36px;padding:0 13px;border:0;border-radius:9px;background:#3a3a3c;color:#fff;font:600 14px 'Segoe UI',system-ui,sans-serif;cursor:pointer}
button:hover{background:#48484a}button.on{background:#ffd60a;color:#000}button.go{background:#d92d3a}button.go:hover{background:#c32632}button.go.end{background:#f2f2f7;color:#b3202c}button:disabled{opacity:.45;cursor:default}
#thumb{border-radius:6px;display:block}
button:focus-visible,input:focus-visible{outline:2px solid #ffd60a;outline-offset:2px}
label{display:flex;align-items:center;gap:8px;padding:0 8px;font-size:14px;font-weight:600}
input[type=range]{width:120px;accent-color:#ffd60a}
[hidden]{display:none!important}
@media(max-width:640px){#wait{flex-direction:column;gap:16px}}
/* http://localhost:8765/camera?obs : only the picture, for an OBS Browser Source */
.obs,.obs body{background:transparent!important}.obs #wait,.obs #ui,.obs #note,.obs #info,.obs #badge,.obs #count{display:none!important}.obs #v{background:transparent}
</style></head><body>
<div id="frame"><video id="v" autoplay muted playsinline hidden></video><canvas id="c" hidden></canvas><canvas id="still"></canvas><canvas id="pause" hidden></canvas><div id="ring" hidden></div></div><canvas id="boom" hidden></canvas>
<div id="wait"><div id="qr"></div><div id="how">
  <h1>Use your phone as the camera</h1>
  <p id="err" hidden></p>
  <ol id="steps"><li>Connect the phone to the same WiFi as this PC.</li><li>Scan the code with the phone&#8217;s camera and open the link.</li>
  <li>The first time, the phone says the page is not private. That is expected: the page comes from this PC.<br>
  <b>Android:</b> Advanced &rarr; Proceed.<br><b>iPhone, iPad:</b> Show Details &rarr; visit this website.</li><li>Tap <b>Allow</b> for the camera.</li></ol>
  <div class="mut">Or type this on the phone:</div><div id="url"></div><div class="mut" id="others"></div>
</div></div>
<div id="badge" hidden></div><div id="count" hidden><div id="countN"></div><div id="countText"></div></div>
<div id="note" hidden></div><div id="info" hidden></div>
<div id="ui" hidden>
<div id="fx" hidden>
  <div class="row" id="looks" role="group" aria-label="Filter"></div>
  <label>Brightness <input id="br" type="range" min="50" max="170"></label>
  <label>Contrast <input id="ct" type="range" min="50" max="200"></label>
  <div>Background</div>
  <div class="row" id="bgs" role="group" aria-label="Background"></div>
  <label id="bl">Blur strength <input id="blur" type="range" min="2" max="30"></label>
  <div class="row" id="cl"><input id="color" type="color" aria-label="Background color"></div>
  <div id="shl">Frame</div>
  <div class="row" id="shapes" role="group" aria-label="Frame"></div>
  <label id="bwl">Border <input id="bw" type="range" min="0" max="12"></label>
  <div class="row" id="bcl"><input id="bc" type="color" aria-label="Border color"></div>
  <div class="mut">When you go live you are on the desktop too, on top of your slides or any app. Drag to move, scroll to resize. You can minimize this window, but don&#8217;t close it.</div>
  <div class="row end"><button id="float"></button><button id="reset">Reset</button></div>
</div>
<div id="en" hidden>
  <div>How you appear</div>
  <div class="row" id="fxs" role="group" aria-label="Entrance"></div>
  <div class="row"><button id="snd"></button><button id="try">Try it, only for me</button></div>
  <div>Before you appear</div>
  <div id="phNo" class="mut"></div>
  <div id="ph"><div class="row"><button id="shot"></button><button id="shotNo">Remove</button><canvas id="thumb" height="44" hidden></canvas></div>
  <div class="mut" style="margin-top:8px">A photo of your room without you. Viewers see it until you appear. Put the phone on a stand, and step out of the picture while it counts down.</div></div>
  <div class="row"><button id="roomOn"></button></div>
  <label id="ptl">Pause text <input id="ptext" type="text" maxlength="28" placeholder="PAUSED"></label>
  <div class="mut">From any app: Ctrl + Alt + G to go live, Ctrl + Alt + P to pause</div>
</div>
<div id="bar">
  <button id="go" title="G, or Ctrl+Alt+G in any app">Go live</button><button id="enb">Entrance</button><button id="hold" title="Space, or Ctrl+Alt+P in any app">Pause</button><button id="flip">Switch camera</button><button id="light" hidden>Light</button>
  <button id="rot" title="R">Rotate</button><button id="mir" title="M">Mirror</button><button id="fit" title="Make this window the same shape as the picture (W)">Fit window</button>
  <label>Zoom <input id="zoom" type="range"></label><button id="q" title="720p 60: the smoothest, with the least delay">1080p</button><button id="fxb">Effects</button><button id="full" title="F">Full screen</button>
</div></div>
<script>
const $=id=>document.getElementById(id), v=$('v'), obs=new URLSearchParams(location.search).has('obs');
if(obs)document.documentElement.classList.add('obs');
// x, y: -1..1, how far the picture is moved
let view={rot:0,mir:false,zoom:1,x:0,y:0,look:'none',br:100,ct:100,bg:'off',color:'#00b140',blur:12,shape:'full',bc:'#ffffff',bw:4,fx:'fire',snd:true,desk:true,ptext:''};
try{view={...view,...JSON.parse(localStorage.getItem('view')||'{}')}}catch(e){}
if(typeof view.bg!=='string')view.bg=view.bg?'blur':'off';
let pc=null, dc=null, phone=null, gone=0, sock=null, spare=[0,0];
const send=o=>{if(dc&&dc.readyState==='open')dc.send(JSON.stringify(o))};

const LOOKS={none:['Normal',''],warm:['Warm','sepia(.28) saturate(1.25)'],cool:['Cool','hue-rotate(-10deg) saturate(1.1) brightness(1.04)'],vivid:['Vivid','saturate(1.55) contrast(1.08)'],
  bw:['Black and white','grayscale(1)'],paper:['Paper','grayscale(1) brightness(1.25) contrast(1.7)']};
for(const k in LOOKS){const b=document.createElement('button');b.textContent=LOOKS[k][0];b.dataset.k=k;b.onclick=()=>change({look:k});$('looks').append(b)}
$('br').oninput=e=>change({br:+e.target.value});$('ct').oninput=e=>change({ct:+e.target.value});$('blur').oninput=e=>change({blur:+e.target.value});
for(const [k,t] of [['off','Normal'],['blur','Blur'],['color','Color'],['none','None']]){const b=document.createElement('button');b.textContent=t;b.dataset.k=k;b.onclick=()=>change({bg:k});$('bgs').append(b)}
for(const [k,t] of [['full','Full'],['round','Rounded'],['square','Square'],['circle','Circle']]){const b=document.createElement('button');b.textContent=t;b.dataset.k=k;b.onclick=()=>change({shape:k});$('shapes').append(b)}
const swatches=(box,key,list)=>{for(const [c,t] of list){const b=document.createElement('button');b.className='sw';b.title=t;b.ariaLabel=t;b.dataset.k=c;b.style.background=c;b.onclick=()=>change({[key]:c});$(box).append(b)}};
swatches('cl','color',[['#00b140','Green screen'],['#ffffff','White'],['#1c1c1e','Dark'],['#1d4ed8','Blue'],['#ffd60a','Yellow']]);
swatches('bcl','bc',[['#ffffff','White'],['#1c1c1e','Dark'],['#ffd60a','Yellow'],['#1d4ed8','Blue'],['#e5484d','Red']]);
$('bc').oninput=e=>change({bc:e.target.value});$('bw').oninput=e=>change({bw:+e.target.value});
$('color').oninput=e=>change({color:e.target.value});
$('reset').onclick=()=>change({look:'none',br:100,ct:100,bg:'off',blur:12,shape:'full',bw:4});

// ---- the background: blurred, one color, or nothing. A small model finds the person in each frame, here on this PC; nothing is loaded until it's used.
let ai=null, mask=null, busy=false, dirty=false, pumping=false, wide=null, aiMs=0, aiAt=0, maskRot=-1, shown=1;
const cv=()=>document.createElement('canvas'), now=cv(), tiny=cv(), edge=cv(), soft=cv(), room=cv(), hazy=cv(), hazyRoom=cv();
function loadAI(){ return ai=ai||(async()=>{
  await new Promise((ok,no)=>{const t=document.createElement('script');t.src='/camera/ai/selfie_segmentation.js';t.onload=ok;t.onerror=()=>no(new Error('files missing'));document.head.append(t)});
  const m=new SelfieSegmentation({locateFile:f=>'/camera/ai/'+f}); m.onResults(r=>{mask=r.segmentationMask}); return m})() }
function fit(c,w,h){w=Math.round(w);h=Math.round(h);if(c.width!==w||c.height!==h){c.width=w;c.height=h}return c.getContext('2d')}
// Never work on more pixels than are shown: on the desktop, or in this window.
function boxOf(vw,vh,most=1e9){ const side=view.rot%180!==0, pw=side?vh:vw, ph=side?vw:vh, bw=even()?Math.min(pw,ph):pw, bh=even()?bw:ph, k=Math.min(1,Math.min(tall,most)/bh,1280/Math.max(bw,bh)), w=Math.round(bw*k), h=Math.round(bh*k);
  return {pw,ph,w,h,fill:Math.max(w/pw,h/ph)*view.zoom} }
function workSize(vw,vh){ const need=floating?boxOf(vw,vh).fill:shown*devicePixelRatio; return Math.min(1,1920/Math.max(vw,vh),Math.max(need,320/Math.max(vw,vh))) }
async function blurFrame(){
  if(view.bg==='off'||v.hidden||v.readyState<2||!v.videoWidth)return;
  if(busy){dirty=true;return}
  busy=true; dirty=false;
  try{
    const m=await loadAI(), src=pic||v, vw=pic?pic.displayWidth:v.videoWidth, vh=pic?pic.displayHeight:v.videoHeight, k=workSize(vw,vh), W=Math.round(vw*k), H=Math.round(vh*k);
    fit(now,W,H).drawImage(src,0,0,W,H);                           // the same frame for the mask and the picture
    const t0=performance.now(), turned=maskRot!==view.rot;
    // A slow PC: don't let the model hold up the picture. Show every frame with the newest mask, and look for the person less often.
    if(turned||!mask||aiMs<14||t0-aiAt>aiMs*2.5){
      const side=view.rot%180!==0, a=view.rot*Math.PI/180, s=256/Math.max(W,H), w=W*s, h=H*s, t=fit(tiny,side?h:w,side?w:h);
      t.setTransform(1,0,0,1,tiny.width/2,tiny.height/2); t.rotate(a); t.drawImage(now,-w/2,-h/2,w,h);   // upright, or it won't see a person
      const land=tiny.width>tiny.height; if(land!==wide){wide=land;m.setOptions({modelSelection:land?1:0,selfieMode:false})}
      await m.send({image:tiny}); if(!mask||view.bg==='off')return;
      // the edge is softened and tightened here, while the picture is small: twice the mask leaves less of the room in it
      const e=fit(edge,w,h), cut=()=>{ e.save(); e.translate(edge.width/2,edge.height/2); e.rotate(-a); const mw=side?edge.height:edge.width, mh=side?edge.width:edge.height; e.drawImage(mask,-mw/2,-mh/2,mw,mh); e.restore() };
      e.globalCompositeOperation='source-over'; e.clearRect(0,0,edge.width,edge.height); e.filter='blur(.6px)'; cut(); e.filter='none'; if(view.bg!=='blur'){e.globalCompositeOperation='destination-in'; cut()}
      maskRot=view.rot; aiAt=performance.now(); aiMs=aiMs?aiMs*.8+(aiAt-t0)*.2:Math.min(14,aiAt-t0);     // the first run also starts the model: don't count it
    }
    const c=$('c'), g=fit(c,W,H);
    g.globalCompositeOperation='copy'; g.drawImage(edge,0,0,W,H); g.globalCompositeOperation='source-in'; g.drawImage(now,0,0);
    if(view.bg==='blur'){
      const q=Math.min(.25,320/Math.max(W,H)), sw=Math.round(W*q), sh=Math.round(H*q), r=fit(room,sw,sh), f=`blur(${view.blur*4*q*W/1920}px)`, over=view.blur*10*q*W/1920;
      const x=fit(hazy,sw,sh), y=fit(hazyRoom,sw,sh), b=fit(soft,sw,sh);
      // the room without the person, so their colors don't glow around them once it is blurred
      r.globalCompositeOperation='copy'; r.drawImage(now,0,0,sw,sh); r.globalCompositeOperation='destination-out'; r.drawImage(edge,0,0,sw,sh);
      x.globalCompositeOperation=y.globalCompositeOperation='copy'; x.filter=y.filter=f; x.drawImage(now,0,0,sw,sh); y.drawImage(room,0,0,sw,sh);      // two blurs, the rest is cheap
      b.globalCompositeOperation='copy'; b.drawImage(hazyRoom,-over,-over,sw+2*over,sh+2*over); b.globalCompositeOperation='source-over';   // a little larger, so the borders are filled too
      for(let n=0;n<2;n++)b.drawImage(hazy,0,0); for(let n=0;n<5;n++)b.drawImage(hazyRoom,0,0);
      g.globalCompositeOperation='destination-over'; g.drawImage(soft,0,0,W,H);
    }
    c.hidden=v.hidden; toDesktop();
  }catch(e){ console.log('blur:',e); ai=null; wide=null; view.bg='off'; $('c').hidden=true; if(!obs)change({bg:'off'}); hint('Background effects could not start on this PC') }
  finally{ busy=false; if(dirty)blurFrame() }
}
// The frame: Full shows the whole picture, Rounded too; Square and Circle cut it. Without a background there is no frame.
const shape=()=>view.bg==='none'?'full':view.shape, ringOf=(w,h)=>shape()==='full'?0:Math.min(w,h)*view.bw/250, cornerOf=(w,h)=>({circle:.5,round:.08})[shape()]*Math.min(w,h)||0;
const even=()=>shape()==='square'||shape()==='circle';

// The camera on the PC's desktop: camfloat.py shows these pictures in a see-through window that stays on top.
let floating=false, tall=480; const out=cv(), og=out.getContext('2d',{willReadFrequently:false});     // drawn on the graphics card: only the small finished picture is copied out
function ringOn(w,h){const t=ringOf(w,h);if(!t)return;og.beginPath();og.roundRect(t/2,t/2,w-t,h-t,Math.max(0,cornerOf(w,h)-t/2));og.lineWidth=t;og.strokeStyle=view.bc;og.stroke()}
function toDesktop(){
  if(!floating||obs||v.hidden||v.readyState<2||!v.videoWidth||!sock||sock.readyState!==1||sock.bufferedAmount>0)return;      // still sending: skip this one
  const t0=performance.now(), what=onAir(), blast=run&&!run.test; if(what!=='cam'&&!blast&&t0-stillAt<250)return;
  let c=what==='cam'?(view.bg==='off'?pic||v:$('c')):what==='still'?$('still'):null; if(c&&c===$('c')&&c.hidden){if(!blast)return;c=null}
  // a blast needs room around the frame: P on each side
  const {w,h}=boxOf(pic?pic.displayWidth:v.videoWidth,pic?pic.displayHeight:v.videoHeight,blast?(even()?420:360):1e9), P=blast?Math.round(h/2):0, W=w+2*P, H=h+2*P; stillAt=t0;
  if(out.width!==W||out.height!==H){out.width=W;out.height=H}
  og.setTransform(1,0,0,1,0,0); og.clearRect(0,0,W,H); og.translate(P,P);
  if(c){
    const cw=c===v?v.videoWidth:c.displayWidth||c.width, ch=c===v?v.videoHeight:c.displayHeight||c.height, side=view.rot%180!==0, pw=side?ch:cw, ph=side?cw:ch;
    const z=Math.max(w/pw,h/ph)*view.zoom, t=ringOf(w,h), r=cornerOf(w,h), path=d=>{og.beginPath();og.roundRect(d,d,w-2*d,h-2*d,Math.max(0,r-d))};
    og.save(); if(shape()!=='full'||P){path(t?t/2:0);og.clip()}
    if(view.bg==='color'){og.fillStyle=view.color;og.fillRect(0,0,w,h)}
    og.globalAlpha=view.bg==='none'&&what==='cam'?1-pauseK():1; og.filter=look(); og.translate(w/2+view.x*Math.max(0,pw*z-w)/2,h/2+view.y*Math.max(0,ph*z-h)/2); og.scale(view.mir?-z:z,z); og.rotate(view.rot*Math.PI/180); og.drawImage(c,-cw/2,-ch/2,cw,ch); og.restore();
    ringOn(w,h);
  }
  if(what==='cam'&&pauseK()>0){og.save();if(shape()!=='full'||P){const r=cornerOf(w,h);og.beginPath();og.roundRect(0,0,w,h,r);og.clip()}drawPause(og,w,h,pauseK(),view.bg==='none',shape()==='circle');og.restore();ringOn(w,h)}
  if(blast){og.setTransform(1,0,0,1,0,0);drawFx(og,run.fx,(t0-run.t0)/1000,W,H,w/2,h/2,shape()!=='circle',run.seed,1)}
  const m=new Uint8Array(8+W*H*4), d=new DataView(m.buffer); d.setUint16(0,W,true); d.setUint16(2,H,true); d.setUint8(4,view.bg==='none'?0:1); d.setUint8(5,P?1:0); m.set(og.getImageData(0,0,W,H).data,8); sock.send(m); copyMs=copyMs*.8+(performance.now()-t0)*.2;
}
// I: where the time goes
let infoT=0, was=null, copyMs=0;
function info(){
  if(infoT){clearInterval(infoT);infoT=0;$('info').hidden=true;return}
  const read=async()=>{ if(!pc)return; let r=null,wifi=null;
    (await pc.getStats()).forEach(x=>{if(x.type==='inbound-rtp'&&x.kind==='video')r=x;if(x.type==='candidate-pair'&&x.nominated&&x.currentRoundTripTime!=null)wifi=x.currentRoundTripTime*1000});
    if(!r)return; const o=was; was=r; if(!o||o.id!==r.id)return;
    const n=r.framesDecoded-o.framesDecoded, per=(k,m)=>m?(1000*(r[k]-o[k])/m).toFixed(0):'-';
    $('info').textContent=`Picture   ${r.frameWidth} x ${r.frameHeight}, ${(1000*n/(r.timestamp-o.timestamp)).toFixed(0)} a second\nWiFi   ${wifi==null?'-':wifi.toFixed(0)} ms there and back, ${r.packetsLost-o.packetsLost} lost\nWaiting   ${per('jitterBufferDelay',r.jitterBufferEmittedCount-o.jitterBufferEmittedCount)} ms\nUnpacking   ${per('totalDecodeTime',n)} ms`
      +(view.bg==='off'?'':`\nBackground   ${aiMs.toFixed(0)} ms`)+(floating?`\nTo the desktop   ${copyMs.toFixed(0)} ms`:''); $('info').hidden=false };
  was=null; read(); infoT=setInterval(read,1000);
}
function setFloat(on){ if(on===floating)return; floating=on; stillAt=0; wire({t:'float',on}); if(on)toDesktop() }
const syncFloat=()=>setFloat(!!(view.desk&&mine&&!obs&&!v.hidden&&(onAir()!=='none'||run&&!run.test)));      // also: the phone is gone, or back
$('float').onclick=()=>{change({desk:!view.desk});if(view.desk&&onAir()==='none')hint('You appear there when you go live')};
function tick(){ if(view.bg==='off'||pauseK()===1)toDesktop(); else if(!busy)return blurFrame() }
// This window is minimized, or another tab is in front: the browser stops telling when a picture is there, and slows timers down
// to one a second. So take the pictures from the phone's stream itself; that is never slowed down.
let feed=null, pic=null;
async function keepGoing(){
  const need=document.hidden&&!v.hidden&&(floating||moving()), track=v.srcObject&&v.srcObject.getVideoTracks()[0];
  if(!need||!track){ if(feed){feed.cancel().catch(()=>{});feed=null} return }
  if(feed||!window.MediaStreamTrackProcessor)return;
  const r=feed=new MediaStreamTrackProcessor({track,maxBufferSize:1}).readable.getReader();
  try{ while(feed===r){ const {value,done}=await r.read(); if(done)break; try{ airTick(); if(feed!==r)break; pic=value;await tick() }finally{pic=null;value.close()} } }
  catch(e){console.log('hidden:',e)}
  if(feed===r)feed=null;
}
document.addEventListener('visibilitychange',keepGoing);

// ---- the entrance: a blast that covers the frame, and clears again. Drawn on the graphics card; the same moment always looks the same.
const FX={fire:{cut:.42,end:1.6},smoke:{cut:.5,end:2.1}};
const FX_CODE=`precision highp float; uniform vec2 res,ctr,box; uniform float t,mode,seed,cut,end,rect,soft;
float h(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float a=.5,s=0.;for(int i=0;i<5;i++){s+=a*n(p);p=mat2(1.6,1.2,-1.2,1.6)*p+3.1;a*=.5;}return clamp((s/.97-.5)*1.45+.5,0.,1.);}
void main(){
  vec2 p=(gl_FragCoord.xy-ctr)/box.y, g=p*box.y/box; float d=mix(length(g),pow(pow(abs(g.x),4.)+pow(abs(g.y),4.),.25),rect);
  float speed=mix(8.,6.5,mode), r=1.75*(1.-exp(-t*speed)), late=clamp((t-cut-.05)/(end-cut-.05),0.,1.), up=t*mix(1.5,.55,mode);
  vec2 q=p*1.75/(.45+.55*r)+seed*17.; q.y-=up; vec2 w=vec2(fbm(q*1.25),fbm(q*1.25+7.3))-.5;
  float f=fbm(q*1.5+w*2.4), fine=fbm(q*3.6+w*3.2-vec2(0,up)); f=mix(f,fine,.3);
  float a=smoothstep(0.,mix(.2,.45,mode),r-d+(f-.5)*mix(1.15,.8,mode));
  float gone=mix(-.25,1.02,pow(late,mix(.7,.8,mode))); a*=smoothstep(gone,gone+mix(.14,.4,mode),f*.84+min(d,1.5)*.1);
  vec3 c;
  if(mode<.5){
    float hot=f*1.15+.5*(1.-d/max(r,.05))-.55*late-.08;
    c=mix(vec3(.09,.035,.03),vec3(.62,.07,.015),smoothstep(.12,.34,hot)); c=mix(c,vec3(.98,.33,.03),smoothstep(.3,.52,hot));
    c=mix(c,vec3(1.,.74,.16),smoothstep(.5,.76,hot)); c=mix(c,vec3(1.,.97,.82),smoothstep(.76,1.02,hot));
  }else{
    float s=fbm((q+vec2(-.22,.3))*1.5+w*2.4), l=clamp(.62+(f-s)*1.5+(f-.5)*.35+p.y*.07,0.,1.); c=mix(vec3(.36,.37,.42),vec3(.98,.98,1.),l); a*=mix(1.,.9,late);
  }
  float k=(t-cut)/mix(.085,.11,mode), full=smoothstep(cut-.13,cut-.05,t)*(1.-smoothstep(cut+.05,cut+.12,t));
  a=max(a,full*(1.-smoothstep(1.24,1.5,d))); c=mix(c,mix(vec3(1.,.95,.78),vec3(.97,.97,1.),mode),exp(-k*k)*smoothstep(1.75,.15,d)*mix(.92,.55,mode));
  vec2 e=min(gl_FragCoord.xy,res-gl_FragCoord.xy)/box.y; a*=mix(1.,smoothstep(0.,.22,min(e.x,e.y)),soft);
  gl_FragColor=vec4(c*a,a); }`;
let gl=null;
function glReady(){
  if(gl)return gl.ok; gl={c:document.createElement('canvas')}; const g=gl.g=gl.c.getContext('webgl',{premultipliedAlpha:true,antialias:false}); if(!g)return gl.ok=false;
  const make=(k,s)=>{const x=g.createShader(k);g.shaderSource(x,s);g.compileShader(x);if(!g.getShaderParameter(x,g.COMPILE_STATUS))console.log('fx:',g.getShaderInfoLog(x));return x}, p=g.createProgram();
  g.attachShader(p,make(g.VERTEX_SHADER,'attribute vec2 a;void main(){gl_Position=vec4(a,0,1);}'));g.attachShader(p,make(g.FRAGMENT_SHADER,FX_CODE));g.linkProgram(p);
  if(!g.getProgramParameter(p,g.LINK_STATUS))return gl.ok=false;
  g.useProgram(p);g.bindBuffer(g.ARRAY_BUFFER,g.createBuffer());g.bufferData(g.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),g.STATIC_DRAW);g.enableVertexAttribArray(0);g.bindAttribLocation(p,0,'a');g.vertexAttribPointer(g.getAttribLocation(p,'a'),2,g.FLOAT,false,0,0);
  gl.u={};for(const k of ['res','ctr','box','t','mode','seed','cut','end','rect','soft'])gl.u[k]=g.getUniformLocation(p,k);
  gl.c.addEventListener('webglcontextlost',()=>{gl=null}); return gl.ok=true;
}
// x: 2D canvas of W x H; the frame is in its middle, hw and hh are half its size. soft: fade out at the edge of the canvas
function drawFx(x,name,t,W,H,hw,hh,rect,seed,soft=0){
  const F=FX[name]; if(!F||t<0||t>F.end)return;
  if(glReady()){
    const s=Math.min(1,720/Math.max(W,H)), w=Math.round(W*s), h=Math.round(H*s), g=gl.g, u=gl.u; if(gl.c.width!==w||gl.c.height!==h){gl.c.width=w;gl.c.height=h}
    g.viewport(0,0,w,h);g.uniform2f(u.res,w,h);g.uniform2f(u.ctr,w/2,h/2);g.uniform2f(u.box,hw*s,hh*s);g.uniform1f(u.t,t);g.uniform1f(u.mode,name==='smoke'?1:0);g.uniform1f(u.seed,seed);g.uniform1f(u.cut,F.cut);g.uniform1f(u.end,F.end);g.uniform1f(u.rect,rect?1:0);g.uniform1f(u.soft,soft);
    g.drawArrays(g.TRIANGLES,0,3); x.drawImage(gl.c,0,0,W,H);
  }else{ const a=Math.min(1,t/F.cut*1.3,Math.max(0,(F.end-t)/(F.end-F.cut-.1))), g=x.createRadialGradient(W/2,H/2,0,W/2,H/2,Math.hypot(hw,hh)*1.3); // no 3D graphics on this PC: a plain flash
    g.addColorStop(0,name==='smoke'?'#fff':'#fff3c4');g.addColorStop(.8,name==='smoke'?'#ddd':'#ff9d2e');g.addColorStop(1,'transparent');x.save();x.globalAlpha=a;x.fillStyle=g;x.fillRect(0,0,W,H);x.restore() }
  if(name==='fire'){
    x.save();x.lineCap='round'; let r=Math.floor(seed*1e6)+1; const rnd=()=>(r=(r*16807)%2147483647)/2147483647;
    for(let i=0;i<64;i++){ const an=rnd()*6.283,sp=1.6+rnd()*4.2,life=.5+rnd()*.95,t0=.06+rnd()*.12,z=.006+rnd()*.012,b=t-t0; if(b<0||b>life)continue;
      const at=y=>{const e=(1-Math.exp(-3*y))/3;return [W/2+Math.cos(an)*sp*e*hh,H/2+(Math.sin(an)*sp*e+.9*y*y)*hh]}, [x1,y1]=at(b),[x0,y0]=at(Math.max(0,b-.035)), o=1-b/life;
      x.globalAlpha=Math.min(1,o*1.6);x.strokeStyle=o>.6?'#fff1b8':o>.3?'#ffb52e':'#ff5a1f';x.lineWidth=Math.max(1,z*hh*(.5+o));x.beginPath();x.moveTo(x0,y0);x.lineTo(x1,y1);x.stroke() }
    x.restore() }
}

// ---- on air. preview: OBS and the desktop show nothing yet. room: they show the photo of the room without you. live: the camera.
let air=obs?'live':'preview', run=null, count=null, offAt=0, later='', photo=null, photoOf='', hasStill=false, stillKey='', stillAt=0, turning=false, mine=true, warm=false;
const tellPhone=()=>{if(!obs&&mine)send({air})};
const wire=o=>{if(!obs&&sock&&sock.readyState===1)sock.send(JSON.stringify(o))};
const during=()=>(run.to==='live')===run.cut?'cam':'still', real=s=>s==='still'&&!hasStill?'none':s;
const onAir=()=>real(run&&!run.test?during():air==='live'?'cam':air==='room'?'still':'none');      // what viewers see
const stage=()=>run?real(during()):obs?onAir():'cam';                                                // what this page shows
function makeStill(){       // the empty room, with the same background effect as the camera
  const key=[view.bg,view.blur,photoOf,!!photo].join(); if(key===stillKey)return; stillKey=key;
  hasStill=view.bg==='color'||!!photo&&view.bg!=='none'; if(!hasStill)return;
  if(view.bg==='color'){fit($('still'),16,9);return}        // only the color
  const b=view.bg==='blur', w=photo.width*(b?.5:1), h=photo.height*(b?.5:1), g=fit($('still'),w,h), px=view.blur*4*w/1920, o=px*2.5;
  g.clearRect(0,0,w,h); if(b){g.filter=`blur(${px}px)`;g.drawImage(photo,-o,-o,w+2*o,h+2*o)} g.drawImage(photo,0,0,w,h); g.filter='none';
}
function airChanged(){
  document.body.classList.toggle('counting',!!count);
  makeStill(); const s=stage(), de=document.documentElement; de.classList.toggle('st-still',s==='still'); de.classList.toggle('st-none',s==='none');
  $('go').textContent=count&&count.live?'Cancel':run&&!run.test?'...':air==='live'?'End':'Go live'; $('go').className='go'+(air==='live'?' end':'');
  $('badge').textContent=air==='live'?'LIVE':air==='room'&&hasStill?'EMPTY ROOM ON AIR':'PREVIEW, only you see this'; $('badge').className=air==='live'?'live':air==='room'&&hasStill?'room':'';
  for(const b of $('fxs').children)b.className=b.dataset.k===view.fx?'on':''; $('snd').className=view.snd?'on':''; $('snd').textContent=view.snd?'Sound on':'Sound off';
  const need=view.bg==='off'||view.bg==='blur'; $('ph').hidden=!need; $('phNo').hidden=need; $('phNo').textContent=view.bg==='color'?'Before you appear, viewers see only the color.':'You appear out of nothing. No photo needed.';
  $('shot').textContent=photo?'Take it again':'Take empty photo'; $('shotNo').hidden=$('thumb').hidden=!photo; $('roomOn').hidden=!hasStill; $('roomOn').textContent=air==='room'?'Hide empty room':'Show empty room now'; $('roomOn').className=air==='room'?'on':''; $('try').disabled=view.fx==='none';
  if(document.activeElement!==$('ptext'))$('ptext').value=view.ptext||''; $('float').textContent=view.desk?'On the desktop: yes':'On the desktop: no'; $('float').className=view.desk?'on':'';
  if(!turning){turning=true;layout();turning=false}
  if(view.fx!=='none'&&!warm){warm=true;setTimeout(()=>{if(glReady())drawFx(cv().getContext('2d'),view.fx,.3,16,16,4,4,false,0)},1200)}      // prepare the graphics card, so the first blast doesn't stutter
}
function setAir(a){ air=a;run=null;offAt=0; wire({t:'air',air});tellPhone(); airChanged() }
function countTo(n,then,o){ count={until:performance.now()+n*1000,then,n:0,...o}; $('countText').textContent=o.text; $('count').hidden=false; airChanged(); wake() }
function stopCount(){ const c=count;count=null;$('count').hidden=true; if(c&&c.back)setAir(c.back); else airChanged() }
function begin(to,test){
  if(view.fx==='none')return test?0:setAir(to==='live'?'live':'preview');
  run={to,fx:view.fx,seed:Math.random(),t0:performance.now(),cut:false,test:!!test}; if(!test)wire({t:'air',run:{to,fx:run.fx,seed:run.seed}});
  if(view.snd)boom(run.fx); airChanged(); wake();
}
function goLive(){
  if(!mine)return hint('Use the newer camera window'); if(run)return; if(count)return stopCount();
  if(air==='live')return begin('off'); if(v.hidden)return hint('Connect your phone first');
  if(view.fx==='none')return setAir('live');
  if(phone&&phone.hold)send({hold:false});       // going live means: the camera, not the pause screen
  const back=air; if(hasStill&&air==='preview')setAir('room');
  countTo(3,()=>begin('live'),{live:true,back,text:'Get ready'});
}
function airTick(){
  const now=performance.now();
  if(count){ const n=Math.ceil((count.until-now)/1000); if(n<=0){const f=count.then;count=null;$('count').hidden=true;f()} else if(n!==count.n){count.n=n;$('countN').textContent=n;if(count.beep&&view.snd)beep(n===1?1320:880)} }
  if(run){ const t=(now-run.t0)/1000, F=FX[run.fx], r=run;
    if(!r.cut&&t>=F.cut){r.cut=true;if(!r.test)air=r.to==='live'?'live':'room';airChanged()}
    if(t>=F.end){ run=null; if(obs){if(later){air=later;later=''}} else if(!r.test){ if(r.to==='off'){if(hasStill)offAt=now+2500;else air='preview'} wire({t:'air',air});tellPhone() } airChanged() } }
  if(offAt&&now>=offAt)setAir('preview');
  const b=$('boom'); if(!run){b.hidden=true;return}
  const s=Math.min(1,900/Math.max(innerWidth,innerHeight)), W=Math.round(innerWidth*s), H=Math.round(innerHeight*s), g=fit(b,W,H); g.clearRect(0,0,W,H); b.hidden=false;
  drawFx(g,run.fx,(now-run.t0)/1000,W,H,box[0]*s/2,box[1]*s/2,shape()!=='circle',run.seed);
}
const moving=()=>!!(run||count||offAt), pausing=()=>pauseK()>0&&!v.hidden;
let awakeLoop=false; function wake(){ keepGoing(); if(awakeLoop||document.hidden)return; awakeLoop=true; const f=()=>{airTick();pauseTick();if(run&&!run.test&&(v.paused||performance.now()-stillAt>45))toDesktop();if((moving()||pausing())&&!document.hidden)requestAnimationFrame(f);else awakeLoop=false}; requestAnimationFrame(f) }
function pauseTick(){
  const k=pauseK(), c=$('pause'); $('c').style.opacity=view.bg==='none'?1-k:'';      // without a background there is only a badge: hide the person behind it
  if(k<=0||stage()!=='cam'){c.hidden=true;return}
  const [w,h]=box, s=Math.min(devicePixelRatio,1100/Math.max(w,h)), W=Math.round(w*s), H=Math.round(h*s), g=fit(c,W,H); g.clearRect(0,0,W,H); c.style.width=w+'px';c.style.height=h+'px'; c.hidden=false;
  drawPause(g,W,H,k,view.bg==='none',shape()==='circle');
}
document.addEventListener('visibilitychange',()=>wake());
setInterval(()=>{if((moving()||pausing())&&!awakeLoop){if(document.hidden)airTick();else wake()}},200);

function setPhoto(c,of){ photo=c;photoOf=c?of||String(Math.random()):''; if(c){const t=$('thumb'),k=t.height/c.height;t.width=Math.round(c.width*k);t.getContext('2d').drawImage(c,0,0,t.width,t.height)} else if(air==='room'&&!obs&&!run&&view.bg!=='color')air='preview'; }
function dropPhoto(why){ if(!photo||obs)return; setPhoto(null);wire({t:'air',air,photo:null});airChanged(); if(why)hint(why) }
function takePhoto(){
  const s=pic||v, w=v.videoWidth, h=v.videoHeight; if(v.hidden||!w)return hint('Connect your phone first');
  const k=Math.min(1,1920/Math.max(w,h)), c=cv(); fit(c,w*k,h*k).drawImage(s,0,0,c.width,c.height); c.side=phone&&phone.facing; if(view.snd)beep(1760,.25);
  setPhoto(c); wire({t:'air',air,photo:c.toDataURL('image/jpeg',.9)}); airChanged(); hint('Got it. Now keep the phone still')
}
function readPhoto(url){ if(!url){setPhoto(null);airChanged();return} const i=new Image(); i.onload=()=>{const c=cv();fit(c,i.width,i.height).drawImage(i,0,0);c.side=phone&&phone.facing;setPhoto(c);airChanged()}; i.src=url }

// sounds, made here
let ac=null; function sound(){ ac=ac||new AudioContext(); if(ac.state!=='running')ac.resume().catch(()=>{}); return ac }
function beep(f,len=.09){ const a=sound(),o=a.createOscillator(),g=a.createGain(),t=a.currentTime; o.frequency.value=f;g.gain.setValueAtTime(.16,t);g.gain.exponentialRampToValueAtTime(.001,t+len);o.connect(g).connect(a.destination);o.start(t);o.stop(t+len) }
function boom(kind,a=sound()){
  const t=a.currentTime+.01, fire=kind==='fire', len=fire?1.7:1.2, n=a.createBuffer(1,a.sampleRate*len,a.sampleRate), d=n.getChannelData(0); let b=0;
  for(let i=0;i<d.length;i++){const w=Math.random()*2-1;b=b*.93+w*.07;d[i]=fire?b*3.4+w*.25+(Math.random()<.0009*(1-i/d.length)?w*2.2:0):b*2.4+w*.3}
  const s=a.createBufferSource(),f=a.createBiquadFilter(),g=a.createGain(),m=a.createDynamicsCompressor(); s.buffer=n; f.type=fire?'lowpass':'bandpass'; f.Q.value=fire?.4:.6;
  if(fire){f.frequency.setValueAtTime(5200,t);f.frequency.exponentialRampToValueAtTime(240,t+1.1);g.gain.setValueAtTime(.001,t);g.gain.exponentialRampToValueAtTime(.95,t+.035);g.gain.exponentialRampToValueAtTime(.28,t+.5);g.gain.exponentialRampToValueAtTime(.001,t+len)}
  else{f.frequency.setValueAtTime(350,t);f.frequency.exponentialRampToValueAtTime(1500,t+.16);f.frequency.exponentialRampToValueAtTime(260,t+len);g.gain.setValueAtTime(.001,t);g.gain.exponentialRampToValueAtTime(.8,t+.12);g.gain.exponentialRampToValueAtTime(.001,t+len)}
  s.connect(f).connect(g).connect(m).connect(a.destination); s.start(t);
  const o=a.createOscillator(),p=a.createGain(); o.frequency.setValueAtTime(fire?120:170,t);o.frequency.exponentialRampToValueAtTime(fire?34:60,t+(fire?.6:.2));p.gain.setValueAtTime(fire?.95:.35,t);p.gain.exponentialRampToValueAtTime(.001,t+(fire?.85:.28)); o.connect(p).connect(m); o.start(t);o.stop(t+1);
}

for(const [k,t] of [['none','None'],['fire','Fire'],['smoke','Smoke']]){const b=document.createElement('button');b.textContent=t;b.dataset.k=k;b.onclick=()=>{change({fx:k})};$('fxs').append(b)}
$('go').onclick=goLive; $('snd').onclick=()=>change({snd:!view.snd}); $('try').onclick=()=>{if(!run&&!count)begin('live',true)};
$('shot').onclick=()=>{if(run)return;if(count)return stopCount();if(air==='live')return hint('End first, then take the photo');countTo(5,takePhoto,{beep:true,text:'Step out of the picture'})};
$('shotNo').onclick=()=>dropPhoto(); $('roomOn').onclick=()=>{if(!run&&!count&&air!=='live')setAir(air==='room'?'preview':'room')};
$('ptext').oninput=e=>change({ptext:e.target.value});
const panel=(p,b)=>{const open=$(p).hidden;for(const [x,y] of [['fx','fxb'],['en','enb']]){$(x).hidden=true;$(y).className=''}if(open){$(p).hidden=false;$(b).className='on'}};
$('fxb').onclick=()=>panel('fx','fxb');$('enb').onclick=()=>panel('en','enb');

// ---- pause: viewers see a pause screen, not you
let heldAt=-1e9, held=false; const glow=cv(), PAUSE=.35;
const pauseK=()=>{const t=Math.min(1,(performance.now()-heldAt)/1000/PAUSE);return held?t:1-t};      // 0: camera, 1: pause screen
function holdNow(){
  if(v.paused&&v.srcObject)v.play().catch(()=>{});
  const h=!!(phone&&phone.hold); if(h===held)return; held=h; heldAt=performance.now();
  if(h&&v.videoWidth){const g=fit(glow,14,8);g.filter='saturate(1.6)';g.drawImage(pic||v,0,0,14,8);g.filter='none'}      // 14 x 8 pixels: only the colors of the room, nobody can be recognized
  airChanged(); wake();
}
// fills w x h; bare: no background, only a badge
function drawPause(g,w,h,k,bare,round){
  if(k<=0)return; const t=performance.now()/1000, m=Math.min(w,h), cx=w/2, cy=h/2, text=(view.ptext||'PAUSED').toUpperCase();
  g.save(); g.globalAlpha=k;
  if(bare){ const r=m*.36; g.beginPath(); g.arc(cx,cy,r,0,7); g.fillStyle='rgba(18,18,22,.9)'; g.fill(); g.clip() }
  else{
    g.fillStyle='#121216'; g.fillRect(0,0,w,h);
    const z=1.5+.15*Math.sin(t*.35), sw=w*z, sh=h*z; g.imageSmoothingEnabled=true; g.imageSmoothingQuality='high'; g.globalAlpha=k*.9;
    if(glow.width===14)g.drawImage(glow,cx-sw/2+w*.12*Math.sin(t*.27),cy-sh/2+h*.12*Math.cos(t*.22),sw,sh);
    g.globalAlpha=k; const s=g.createRadialGradient(cx,cy,m*.1,cx,cy,Math.hypot(cx,cy)); s.addColorStop(0,'rgba(12,12,16,.42)'); s.addColorStop(1,'rgba(12,12,16,.8)'); g.fillStyle=s; g.fillRect(0,0,w,h);
  }
  const u=bare?m*.8:m, r=u*.155, y=cy-u*.085, beat=.5+.5*Math.sin(t*2.4);
  for(let i=0;i<2;i++){const e=(t*.42+i*.5)%1;g.globalAlpha=k*(1-e)*.5;g.strokeStyle='#ff3b30';g.lineWidth=u*.012;g.beginPath();g.arc(cx,y,r*(1+e*.75),0,7);g.stroke()}      // rings, like a drop of ink in water
  g.globalAlpha=k; g.fillStyle='#ff3b30'; g.beginPath(); g.arc(cx,y,r*(1+.025*beat),0,7); g.fill();
  g.fillStyle='#fff'; const bw=r*.26, bh=r*.92; for(const [d,q] of [[-1,beat],[1,1-beat]]){const hh=bh*(.86+.14*q);g.beginPath();g.roundRect(cx+d*r*.31-bw/2,y-hh/2,bw,hh,bw/2);g.fill()}
  let f=u*.105; const set=()=>{g.font=`800 ${f}px 'Segoe UI',system-ui,sans-serif`;try{g.letterSpacing=(/^[\x20-\x7e]*$/.test(text)?f*.16:0)+'px'}catch(e){}}, most=bare?m*.53:round?m*.74:w*.84; set(); const tw=g.measureText(text).width; if(tw>most){f*=most/tw;set()}
  g.textAlign='center'; g.textBaseline='middle'; g.fillText(text,cx+f*.08,cy+u*.2);
  g.restore();
}

function blurChanged(){
  const cut=view.bg==='color'||view.bg==='none', de=document.documentElement, full=shape()==='full', color=view.bg==='color'&&!v.hidden&&stage()!=='none'?view.color:'';
  de.classList.toggle('cut',cut&&!v.hidden); de.classList.toggle('none',view.bg==='none'&&!v.hidden);
  document.body.style.setProperty('background',full?color:'','important'); $('frame').style.background=full?'':color;
  syncFloat();
  keepGoing();
  if(view.bg==='off'||v.hidden)$('c').hidden=true;
  const on=()=>!v.hidden&&(view.bg!=='off'||floating);
  if(!on())return;
  if(view.bg==='off')toDesktop(); else blurFrame();
  if(!pumping){pumping=true;const next=()=>{ if(!on()){pumping=false;return} tick(); v.requestVideoFrameCallback(next)}; v.requestVideoFrameCallback(next)}
}
let hintT=0; function hint(t){$('note').textContent=t;$('note').hidden=false;clearTimeout(hintT);hintT=setTimeout(()=>{hintT=0;if(phone)controls()},4000)}

v.addEventListener('loadeddata',holdNow);

const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const look=()=>(view.br===100&&view.ct===100?'':`brightness(${view.br}%) contrast(${view.ct}%) `)+(LOOKS[view.look]||LOOKS.none)[1]||'none';
let box=[1,1];
function layout(){
  if(!turning){airChanged();return}
  let W=innerWidth,H=innerHeight; const side=view.rot%180!==0,vw=v.videoWidth||16,vh=v.videoHeight||9,pw=side?vh:vw,ph=side?vw:vh;
  let k=Math.min(W/pw,H/ph);
  if(shape()==='round'){W=pw*k;H=ph*k} else if(even()){W=H=Math.min(W,H);k=Math.max(W/pw,H/ph)}
  k*=view.zoom; shown=k; box=shape()==='full'?[Math.min(W,pw*k),Math.min(H,ph*k)]:[W,H]; $('frame').style.width=W+'px'; $('frame').style.height=H+'px'; $('frame').style.borderRadius=cornerOf(W,H)+'px';
  $('ring').hidden=v.hidden||!ringOf(W,H); $('ring').style.borderWidth=ringOf(W,H)+'px'; $('ring').style.borderColor=view.bc;
  spare=[Math.max(0,pw*k-W)/2,Math.max(0,ph*k-H)/2];       // how much is cropped off on each side
  for(const e of [v,$('c'),$('still')]){ e.style.width=vw*k+'px'; e.style.height=vh*k+'px'; e.style.filter=look();
  e.style.transform=`translate(-50%,-50%) translate(${view.x*spare[0]}px,${view.y*spare[1]}px) scaleX(${view.mir?-1:1}) rotate(${view.rot}deg)`; }
  v.classList.toggle('move',spare[0]>1||spare[1]>1);
  $('mir').className=view.mir?'on':'';
  for(const b of $('looks').children)b.className=b.dataset.k===view.look?'on':'';
  $('br').value=view.br;$('ct').value=view.ct;$('blur').value=view.blur;$('color').value=view.color;
  for(const b of $('bgs').children)b.className=b.dataset.k===view.bg?'on':'';
  for(const b of $('cl').querySelectorAll('.sw'))b.classList.toggle('on',b.dataset.k===view.color);
  $('bl').hidden=view.bg!=='blur';$('cl').hidden=view.bg!=='color';
  for(const b of $('shapes').children)b.className=b.dataset.k===view.shape?'on':'';
  for(const b of $('bcl').querySelectorAll('.sw'))b.classList.toggle('on',b.dataset.k===view.bc);
  $('bc').value=view.bc;$('bw').value=view.bw;$('shl').hidden=$('shapes').hidden=view.bg==='none';$('bwl').hidden=$('bcl').hidden=shape()==='full';
  blurChanged();
}
function change(o){Object.assign(view,o);try{localStorage.setItem('view',JSON.stringify(view))}catch(e){}layout();share()}
function share(){if(!obs&&sock&&sock.readyState===1)sock.send(JSON.stringify({t:'view',view}))}
v.addEventListener('resize',()=>{if(photo&&(photo.width>photo.height)!==(v.videoWidth>v.videoHeight))dropPhoto('The phone was turned. Take the empty photo again');layout()});      // the phone was turned, or the quality changed
// drag to choose which part shows when the edges are cropped (zoomed in)
let from=null;
v.addEventListener('pointerdown',e=>{if(e.button||!v.classList.contains('move'))return;from=[e.clientX,e.clientY,view.x,view.y];v.setPointerCapture(e.pointerId);v.classList.add('drag')});
v.addEventListener('pointermove',e=>{if(!from)return;const m=(n,at)=>spare[n]>1?clamp(from[2+n]+(at-from[n])/spare[n],-1,1):from[2+n];change({x:m(0,e.clientX),y:m(1,e.clientY)})});
for(const n of ['pointerup','pointercancel'])v.addEventListener(n,()=>{from=null;v.classList.remove('drag')});
function nudge(dx,dy){const m=(n,d)=>spare[n]>1?clamp(view['xy'[n]]+d*30/spare[n],-1,1):view['xy'[n]];change({x:m(0,dx),y:m(1,dy)})}
addEventListener('resize',layout);

function live(on){v.hidden=$('ui').hidden=$('badge').hidden=!on;if(on)tellPhone();if(!on&&count)stopCount();if(!on){$('c').hidden=true;layout()}$('wait').hidden=on;if(!on){$('note').hidden=true;document.body.classList.remove('idle')}}
function controls(){
  if(photo&&photo.side&&photo.side!==phone.facing)dropPhoto('Other camera. Take the empty photo again');
  $('hold').textContent=phone.hold?'Resume':'Pause';$('hold').className=phone.hold?'on':'';holdNow();
  $('light').hidden=!phone.torch;$('light').className=phone.light?'on':'';$('q').textContent=phone.q;
  const z=$('zoom');
  z.min=1;z.max=5;z.step=.05;z.value=view.zoom;
  if(!hintT){$('note').hidden=!phone.paused;$('note').textContent='The phone left the camera page. Open it again'}
  layout();
}
function zoomTo(x){const z=$('zoom');z.value=x;change({zoom:+z.value})}
$('flip').onclick=()=>phone&&send({facing:phone.facing==='user'?'environment':'user'});
$('light').onclick=()=>send({light:!phone.light});
$('q').onclick=()=>phone&&send({q:{'1080p':'720p','720p':'720p 60'}[phone.q]||'1080p'});
$('hold').onclick=()=>phone&&send({hold:!phone.hold});
$('rot').onclick=()=>change({rot:(view.rot+90)%360});
$('mir').onclick=()=>change({mir:!view.mir});
// Shape the window like the picture: about the same size as before, never larger than the screen.
$('fit').hidden=matchMedia('(display-mode: browser)').matches;      // a normal browser tab can't be resized
const wait=ms=>new Promise(r=>setTimeout(r,ms));
async function fitWindow(){
  if($('fit').hidden||!v.videoWidth)return;
  if(document.fullscreenElement){await document.exitFullscreen();await wait(400)}
  change({zoom:1,x:0,y:0});$('zoom').value=1;
  const side=view.rot%180!==0, r=even()?1:side?v.videoHeight/v.videoWidth:v.videoWidth/v.videoHeight, bw=outerWidth-innerWidth, bh=outerHeight-innerHeight;
  const mw=screen.availWidth-bw, mh=screen.availHeight-bh, area=innerWidth*innerHeight;
  let w=Math.min(Math.sqrt(area*r),mw,mh*r);
  for(let n=0;n<2;n++){
    resizeTo(Math.round(w+bw),Math.round(w/r+bh)); await wait(250);
    if(innerWidth<=w+2)break; w=Math.min(innerWidth,mh*r);      // Windows has a smallest width: make it taller instead
  }
  const l=screen.availLeft||0, t=screen.availTop||0;
  moveTo(clamp(screenX,l,Math.max(l,l+screen.availWidth-outerWidth)),clamp(screenY,t,Math.max(t,t+screen.availHeight-outerHeight)));
}
$('fit').onclick=fitWindow;
$('zoom').oninput=e=>zoomTo(e.target.value);
const full=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen().catch(()=>{});
$('full').onclick=full; v.ondblclick=full;
addEventListener('fullscreenchange',()=>$('full').textContent=document.fullscreenElement?'Exit full screen':'Full screen');
addEventListener('wheel',e=>{if(!v.hidden){const z=$('zoom');zoomTo(+z.value-Math.sign(e.deltaY)*(z.max-z.min)/40)}},{passive:true});
addEventListener('keydown',e=>{if(e.ctrlKey||e.altKey||e.metaKey||v.hidden)return;if(e.target.type==='text')return;const k=e.key.toLowerCase();if(k===' '){if(e.target.tagName!=='BUTTON'){e.preventDefault();$('hold').click()}}else if(k==='f')full();else if(k==='r')$('rot').click();else if(k==='m')$('mir').click();else if(k==='w')$('fit').click();else if(k==='i')info();else if(k==='g')goLive();
  else if(k.startsWith('arrow')&&e.target.type!=='range')nudge({arrowleft:-1,arrowright:1}[k]||0,{arrowup:-1,arrowdown:1}[k]||0)});
let idle=0;
function awake(){document.body.classList.remove('idle');clearTimeout(idle);idle=setTimeout(()=>{if(!v.hidden&&!$('ui').querySelector('#bar:hover,#fx:hover,#en:hover,:focus-visible'))document.body.classList.add('idle')},2500)}
addEventListener('mousemove',awake);addEventListener('keydown',awake);

const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function gathered(p){return p.iceGatheringState==='complete'?Promise.resolve():Promise.race([sleep(1500),new Promise(r=>p.addEventListener('icegatheringstatechange',()=>p.iceGatheringState==='complete'&&r()))])}
async function answer(ws,m){
  if(pc){pc.onconnectionstatechange=null;pc.close()}
  const p=pc=new RTCPeerConnection();
  p.ontrack=e=>{
    try{e.receiver.jitterBufferTarget=0}catch(_){} try{e.receiver.playoutDelayHint=0}catch(_){}   // show frames as soon as they arrive
    v.srcObject=e.streams[0]||new MediaStream([e.track]);v.play().catch(()=>{})};
  p.ondatachannel=e=>{const ch=dc=e.channel;ch.onopen=tellPhone;ch.onmessage=x=>{if(ch===dc){phone=JSON.parse(x.data);controls()}}};
  p.onconnectionstatechange=()=>{ if(p!==pc)return; clearTimeout(gone);
    if(p.connectionState==='connected'){live(true);layout();awake()}
    else if(p.connectionState==='failed'||p.connectionState==='closed')live(false);
    else if(p.connectionState==='disconnected')gone=setTimeout(()=>{if(p===pc)live(false)},5000)};
  await p.setRemoteDescription({type:'offer',sdp:m.sdp});
  await p.setLocalDescription(await p.createAnswer());await gathered(p);
  ws.send(JSON.stringify({t:'answer',oid:m.oid,sdp:p.localDescription.sdp}));
}
function connect(){
  const ws=sock=new WebSocket(`ws://${location.host}/camera/ws${obs?'?obs':''}`);
  ws.onmessage=e=>{const m=JSON.parse(e.data);
    if(m.t==='offer')answer(ws,m).catch(e=>console.log('camera:',e));
    if(m.t==='float'){if('h' in m)tall=m.h;if(m.on===false){if(m.obs){change({desk:false});hint('Off the desktop. OBS still shows you')}else if(!run)setAir('preview')}return}
    if(m.t==='go'){goLive();return}
    if(m.t==='hold'){$('hold').click();return}
    if(m.t==='control'){mine=m.on;airChanged();return}
    if(m.t==='air'){ if('photo' in m)readPhoto(m.photo); if(m.run){run={...m.run,t0:performance.now(),cut:false,test:!obs};wake()} else if(m.air){if(run)later=m.air;else air=m.air} airChanged();return}
    if(m.t==='hello'){air=m.air;if(m.photo)readPhoto(m.photo)}
    if(m.view){Object.assign(view,m.view);layout()} else if(m.t==='hello'){share();layout()}
    if(m.t==='hello'){$('qr').innerHTML=m.error?'':m.qr;$('url').textContent=m.error?'':m.url;$('err').hidden=!m.error;$('err').textContent=m.error||'';$('steps').hidden=!!m.error;
      $('others').textContent=m.others.length&&!m.error?'If that doesn\u2019t open, try: '+m.others.join(', '):''}};
  ws.onclose=()=>{ setFloat(false); if(!pc||pc.connectionState!=='connected'){$('err').hidden=false;$('err').textContent='InkCast is not running. Start it again.'} setTimeout(connect,1500)};
}
layout();connect();
</script></body></html>
"""
