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
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import subprocess
import sys
import webbrowser

from aiohttp import web

POLL_SECONDS = 20       # how long a phone's "anything new?" request waits for an answer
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

    async def viewer_ws(self, request):
        self._this_pc_only(request)
        ws = web.WebSocketResponse(heartbeat=15, compress=False)
        await ws.prepare(request)
        await self.start_https()        # also covers OBS opening the page by itself
        ip = self.local_ip()
        url = f"https://{ip}:{self.https_port}"
        await ws.send_json({"t": "hello", "url": url, "qr": qr_svg(url), "error": self.error,
                            "others": [f"https://{i}:{self.https_port}" for i in self.all_ips() if i != ip]})
        vid = secrets.token_hex(8)
        self.viewers[vid] = ws
        self.bump()
        try:
            async for m in ws:
                if m.type != web.WSMsgType.TEXT:
                    continue
                try:
                    d = json.loads(m.data)
                except ValueError:
                    continue
                fut = self.answers.get(d.get("oid"))
                if d.get("t") == "answer" and fut and not fut.done():
                    fut.set_result(str(d.get("sdp", "")))
        finally:
            self.viewers.pop(vid, None)
            self.bump()
        return ws


# --------------------------------------------------------------------------- the window on the PC

def _browser_exe():
    """Edge (on every Windows 10/11 PC) or Chrome: both can show a page as a plain window."""
    if sys.platform != "win32":
        return None
    import winreg
    for exe in ("msedge.exe", "chrome.exe"):
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                    p = winreg.QueryValue(k, None).strip('"')
                if os.path.isfile(p):
                    return p
            except OSError:
                pass
    return None


def open_window(port):
    url = f"http://localhost:{port}/camera"
    exe = _browser_exe()
    if exe:
        try:
            # Its own profile, so these switches always apply: without them Windows freezes the picture
            # whenever another window covers it, and OBS would record a still image.
            subprocess.Popen([exe, f"--app={url}", "--window-size=1000,640",
                              f"--user-data-dir={os.path.join(data_dir(), 'camera-window')}",
                              "--no-first-run", "--no-default-browser-check",
                              "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
                              "--disable-features=CalculateNativeWinOcclusion"])
            return
        except OSError:
            pass
    webbrowser.open(url)


# --------------------------------------------------------------------------- page on the phone

PHONE_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover,user-scalable=no">
<title>InkCast Camera</title>
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{margin:0;height:100%;background:#000;color:#f2f2f7;font:16px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;overflow:hidden}
video{position:fixed;inset:0;width:100%;height:100%;object-fit:contain}
#top{position:fixed;top:calc(env(safe-area-inset-top) + 12px);left:0;right:0;text-align:center;pointer-events:none}
#st{display:inline-block;padding:7px 14px;border-radius:99px;background:rgba(28,28,30,.85);font-weight:600;font-size:14px}
#st:before{content:"";display:inline-block;width:9px;height:9px;border-radius:9px;background:#ff9f0a;margin-right:8px}
#st.live:before{background:#30d158}#st.bad:before{background:#ff453a}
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
  <div id="btns"><button id="flip">Switch camera</button><button id="light" hidden>Light</button><button id="q"></button></div>
</div>
<div id="msg"><h1>Tap Allow to share your camera</h1><p>The picture goes only to your PC, over your own WiFi.</p><button id="go" hidden>Try again</button></div>
<script>
const $=id=>document.getElementById(id), v=$('v');
const store=(k,d)=>{try{return localStorage.getItem(k)||d}catch(e){return d}}, save=(k,x)=>{try{localStorage.setItem(k,x)}catch(e){}};
const SIZES={'1080p':[1920,1080,12e6],'720p':[1280,720,7e6]};
let facing=store('facing','user'), q=store('q','1080p'), stream=null, track=null, light=false, sid=null, lock=null, busy=null, ended=false;
if(!SIZES[q])q='1080p';
const peers=new Map();      // viewer id -> {pc, dc}
let wanted=new Set();       // viewer ids the PC asked for

function say(title,text,retry){$('msg').hidden=false;$('msg').children[0].textContent=title;$('msg').children[1].textContent=text;$('go').hidden=!retry;$('bar').hidden=true}
function status(){
  const live=[...peers.values()].some(p=>p.pc.connectionState==='connected');
  $('st').className=live?'live':'';
  $('st').textContent=live?'Live on your PC':(sid?'Waiting for the camera window on your PC':'Connecting to your PC...');
}
const caps=()=>{try{return track&&track.getCapabilities?track.getCapabilities():{}}catch(e){return {}}};
const sets=()=>{try{return track?track.getSettings():{}}catch(e){return {}}};

// ---- camera
function startCam(){ return busy=(busy||Promise.resolve()).catch(()=>{}).then(openCam); }   // one at a time
async function openCam(){
  if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia){
    say('This browser can\u2019t share the camera','Open this address in Chrome (Android) or Safari (iPhone and iPad). It must start with https://');return}
  if(track){track.onended=null;track.stop()}          // phones can't open two cameras at once
  const [w,h]=SIZES[q];
  try{
    stream=await navigator.mediaDevices.getUserMedia({audio:false,video:{facingMode:{ideal:facing},width:{ideal:w},height:{ideal:h},frameRate:{ideal:30}}});
  }catch(e){
    track=null;
    if(e.name==='NotAllowedError')say('The camera is blocked','Allow the camera for this page in your browser\u2019s settings, then tap Try again.',true);
    else if(e.name==='NotReadableError')say('The camera is busy','Close other apps that are using the camera, then tap Try again.',true);
    else say('The camera could not start',e.message||e.name,true);
    return}
  track=stream.getVideoTracks()[0]; light=false;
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
function setQ(x){ if(SIZES[x]){q=x;save('q',q);startCam()} }
$('flip').onclick=()=>setFacing(facing==='user'?'environment':'user');
$('light').onclick=()=>setLight(!light);
$('q').onclick=()=>setQ(q==='1080p'?'720p':'1080p');
$('zoom').oninput=e=>{setZoom(e.target.value);tell()};
$('go').onclick=()=>{ if(ended)location.reload(); else {$('go').hidden=true;startCam().then(run)} };

// ---- the PC window can use the same controls
function tell(only){
  const c=caps(), z=c.zoom&&c.zoom.max>c.zoom.min?{min:c.zoom.min,max:c.zoom.max,step:c.zoom.step||.1,value:+$('zoom').value}:null;
  const m=JSON.stringify({facing,q,light,torch:!!c.torch,zoom:z,paused:document.hidden});
  for(const p of only?[only]:peers.values()) if(p.dc.readyState==='open')p.dc.send(m);
}
function control(m){ const d=JSON.parse(m);
  if('facing' in d)setFacing(d.facing); if('q' in d)setQ(d.q); if('light' in d)setLight(!!d.light); if('zoom' in d)setZoom(d.zoom); }

// ---- connection
const post=(u,b)=>fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b||{})});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function gathered(pc){ return pc.iceGatheringState==='complete'?Promise.resolve():Promise.race([sleep(1500),
  new Promise(r=>pc.addEventListener('icegatheringstatechange',()=>pc.iceGatheringState==='complete'&&r()))]) }
async function tune(sender){
  try{ const p=sender.getParameters(); if(!p.encodings||!p.encodings.length)return;
    p.encodings[0].maxBitrate=SIZES[q][2]; p.encodings[0].priority=p.encodings[0].networkPriority='high';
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
<html lang="en"><head><meta charset="utf-8"><title>InkCast Camera</title>
<style>
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:#000;color:#f2f2f7;font:15px/1.45 'Segoe UI',system-ui,sans-serif;overflow:hidden}
body.idle{cursor:none}
#v{position:absolute;left:50%;top:50%;background:#000}
#wait{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;gap:36px;padding:24px;background:#1c1c1e;overflow:auto}
#qr{flex:none;width:min(300px,42vw,70vh)}#qr svg{display:block;width:100%;border-radius:12px}
#how{max-width:25em}#how h1{font-size:21px;margin:0 0 10px}
ol{margin:0 0 14px;padding-left:20px}li{margin:7px 0}
#url{font-weight:700;font-size:18px;user-select:all;overflow-wrap:anywhere}
.mut{color:#a1a1a6;font-size:13px}#err{color:#ff9f0a;font-weight:600}
#note{position:absolute;top:16px;left:50%;transform:translateX(-50%);padding:8px 16px;border-radius:99px;background:rgba(28,28,30,.9);font-weight:600}
#bar{position:absolute;left:50%;bottom:16px;transform:translateX(-50%);display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:6px;width:max-content;max-width:calc(100% - 24px);padding:8px;border-radius:14px;background:rgba(28,28,30,.92);transition:opacity .2s}
.idle #bar{opacity:0;pointer-events:none}
button{height:36px;padding:0 13px;border:0;border-radius:9px;background:#3a3a3c;color:#fff;font:600 14px 'Segoe UI',system-ui,sans-serif;cursor:pointer}
button:hover{background:#48484a}button.on{background:#ffd60a;color:#000}
button:focus-visible,input:focus-visible{outline:2px solid #ffd60a;outline-offset:2px}
label{display:flex;align-items:center;gap:8px;padding:0 8px;font-size:14px;font-weight:600}
input[type=range]{width:120px;accent-color:#ffd60a}
[hidden]{display:none!important}
@media(max-width:640px){#wait{flex-direction:column;gap:16px}}
/* http://localhost:8765/camera?obs : only the picture, for an OBS Browser Source */
.obs,.obs body{background:transparent!important}.obs #wait,.obs #bar,.obs #note{display:none!important}.obs #v{background:transparent}
</style></head><body>
<video id="v" autoplay muted playsinline hidden></video>
<div id="wait"><div id="qr"></div><div id="how">
  <h1>Use your phone as the camera</h1>
  <p id="err" hidden></p>
  <ol id="steps"><li>Connect the phone to the same WiFi as this PC.</li><li>Scan the code with the phone&#8217;s camera and open the link.</li>
  <li>The first time, the phone says the page is not private. That is expected: the page comes from this PC.<br>
  <b>Android:</b> Advanced &rarr; Proceed.<br><b>iPhone, iPad:</b> Show Details &rarr; visit this website.</li><li>Tap <b>Allow</b> for the camera.</li></ol>
  <div class="mut">Or type this on the phone:</div><div id="url"></div><div class="mut" id="others"></div>
</div></div>
<div id="note" hidden></div>
<div id="bar" hidden>
  <button id="flip">Switch camera</button><button id="light" hidden>Light</button>
  <button id="rot" title="R">Rotate</button><button id="mir" title="M">Mirror</button><button id="fit" title="Fill the window, or show the whole picture">Fill</button>
  <label>Zoom <input id="zoom" type="range"></label><button id="q"></button><button id="full" title="F">Full screen</button>
</div>
<script>
const $=id=>document.getElementById(id), v=$('v'), obs=new URLSearchParams(location.search).has('obs');
if(obs)document.documentElement.classList.add('obs');
let view={rot:0,mir:false,fill:false}; try{view={...view,...JSON.parse(localStorage.getItem('view')||'{}')}}catch(e){}
let pc=null, dc=null, phone=null, digital=1, gone=0;
const send=o=>{if(dc&&dc.readyState==='open')dc.send(JSON.stringify(o))};

function layout(){
  const W=innerWidth,H=innerHeight,side=view.rot%180!==0;
  v.style.width=(side?H:W)+'px'; v.style.height=(side?W:H)+'px'; v.style.objectFit=view.fill?'cover':'contain';
  v.style.transform=`translate(-50%,-50%) scaleX(${view.mir?-1:1}) rotate(${view.rot}deg) scale(${digital})`;
  $('mir').className=view.mir?'on':''; $('fit').className=view.fill?'on':'';
}
function change(o){Object.assign(view,o);try{localStorage.setItem('view',JSON.stringify(view))}catch(e){}layout()}
addEventListener('storage',e=>{if(e.key==='view'&&e.newValue){view=JSON.parse(e.newValue);layout()}});
addEventListener('resize',layout);

function live(on){v.hidden=$('bar').hidden=!on;$('wait').hidden=on;if(!on){$('note').hidden=true;document.body.classList.remove('idle')}}
function controls(){
  $('light').hidden=!phone.torch;$('light').className=phone.light?'on':'';$('q').textContent=phone.q;
  const z=$('zoom');
  if(phone.zoom){digital=1;z.min=phone.zoom.min;z.max=phone.zoom.max;z.step=phone.zoom.step;if(document.activeElement!==z)z.value=phone.zoom.value}
  else{z.min=1;z.max=5;z.step=.05;z.value=digital}
  $('note').hidden=!phone.paused;$('note').textContent='Paused: open the camera page on the phone again';
  layout();
}
function zoomTo(x){const z=$('zoom');z.value=x;if(phone&&phone.zoom)send({zoom:+z.value});else{digital=+z.value;layout()}}
$('flip').onclick=()=>phone&&send({facing:phone.facing==='user'?'environment':'user'});
$('light').onclick=()=>send({light:!phone.light});
$('q').onclick=()=>phone&&send({q:phone.q==='1080p'?'720p':'1080p'});
$('rot').onclick=()=>change({rot:(view.rot+90)%360});
$('mir').onclick=()=>change({mir:!view.mir});
$('fit').onclick=()=>change({fill:!view.fill});
$('zoom').oninput=e=>zoomTo(e.target.value);
const full=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen().catch(()=>{});
$('full').onclick=full; v.ondblclick=full;
addEventListener('fullscreenchange',()=>$('full').textContent=document.fullscreenElement?'Exit full screen':'Full screen');
addEventListener('wheel',e=>{if(!v.hidden){const z=$('zoom');zoomTo(+z.value-Math.sign(e.deltaY)*(z.max-z.min)/40)}},{passive:true});
addEventListener('keydown',e=>{if(e.ctrlKey||e.altKey||e.metaKey||v.hidden)return;const k=e.key.toLowerCase();if(k==='f')full();else if(k==='r')$('rot').click();else if(k==='m')$('mir').click()});
let idle=0;
function awake(){document.body.classList.remove('idle');clearTimeout(idle);idle=setTimeout(()=>{if(!v.hidden&&!$('bar').matches(':hover,:has(:focus-visible)'))document.body.classList.add('idle')},2500)}
addEventListener('mousemove',awake);addEventListener('keydown',awake);

const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function gathered(p){return p.iceGatheringState==='complete'?Promise.resolve():Promise.race([sleep(1500),new Promise(r=>p.addEventListener('icegatheringstatechange',()=>p.iceGatheringState==='complete'&&r()))])}
async function answer(ws,m){
  if(pc){pc.onconnectionstatechange=null;pc.close()}
  const p=pc=new RTCPeerConnection();
  p.ontrack=e=>{
    try{e.receiver.jitterBufferTarget=0}catch(_){} try{e.receiver.playoutDelayHint=0}catch(_){}   // show frames as soon as they arrive
    v.srcObject=e.streams[0]||new MediaStream([e.track]);v.play().catch(()=>{})};
  p.ondatachannel=e=>{const ch=dc=e.channel;ch.onmessage=x=>{if(ch===dc){phone=JSON.parse(x.data);controls()}}};
  p.onconnectionstatechange=()=>{ if(p!==pc)return; clearTimeout(gone);
    if(p.connectionState==='connected'){live(true);layout();awake()}
    else if(p.connectionState==='failed'||p.connectionState==='closed')live(false);
    else if(p.connectionState==='disconnected')gone=setTimeout(()=>{if(p===pc)live(false)},5000)};
  await p.setRemoteDescription({type:'offer',sdp:m.sdp});
  await p.setLocalDescription(await p.createAnswer());await gathered(p);
  ws.send(JSON.stringify({t:'answer',oid:m.oid,sdp:p.localDescription.sdp}));
}
function connect(){
  const ws=new WebSocket(`ws://${location.host}/camera/ws`);
  ws.onmessage=e=>{const m=JSON.parse(e.data);
    if(m.t==='offer')answer(ws,m).catch(e=>console.log('camera:',e));
    if(m.t==='hello'){$('qr').innerHTML=m.error?'':m.qr;$('url').textContent=m.error?'':m.url;$('err').hidden=!m.error;$('err').textContent=m.error||'';$('steps').hidden=!!m.error;
      $('others').textContent=m.others.length&&!m.error?'If that doesn\u2019t open, try: '+m.others.join(', '):''}};
  ws.onclose=()=>{ if(!pc||pc.connectionState!=='connected'){$('err').hidden=false;$('err').textContent='InkCast is not running. Start it again.'} setTimeout(connect,1500)};
}
layout();connect();
</script></body></html>
"""
