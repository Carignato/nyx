"""Talk to Nyx from the phone browser: one web page plus WebRTC audio (aiortc).

  python call_server.py start     starts the server and `tailscale serve`, shows the link and QR code
  python call_server.py stop      stops the server and removes its `tailscale serve` entry
  python call_server.py status    says whether it is running
  python call_server.py autostart same as `start`, but waits for Tailscale (used at Windows logon)
  python call_server.py run       runs the server in this window (what `start` does in background)

Who can reach it:
  - the server listens on 127.0.0.1 only; HTTPS comes from `tailscale serve` (your tailnet only,
    never `funnel`), and the audio goes over the Tailscale address of this PC;
  - it only starts, and only answers, when a spoken password exists;
  - a call needs the random pairing token that is in the link and QR code, and an allowed Origin;
  - one call at a time. The spoken password and the permissions are those of the conversation.

The panel screen "Falar pelo celular" uses setup_status, turn_on, turn_off, pairing and revoke
(through panel_api.py call-*).
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import asyncio
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
from fractions import Fraction
from pathlib import Path

import password
import secret_store

FOLDER = Path(__file__).resolve().parent
PAGE = FOLDER / "call.html"
FACE_SCRIPT = FOLDER / "call_face.js"
PORT = int(os.environ.get("NYX_CALL_PORT") or 8765)
LOCAL = f"http://127.0.0.1:{PORT}"
TOKEN_FILE = Path(os.environ.get("NYX_CALL_TOKEN")
                  or Path(os.environ["LOCALAPPDATA"]) / "Nyx" / "call_token.json")
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
RATE_OUT = 24000
FRAME_OUT = RATE_OUT // 50              # 20 ms in samples
CONNECT_SECONDS = 30                    # to get media flowing after the offer
SILENT_SECONDS = 20                     # no audio from the phone at all: the call is dead
ENABLE_HTTPS = ("Ative o HTTPS da sua rede Tailscale: abra https://login.tailscale.com/admin/dns, "
                "em \"HTTPS Certificates\" clique em \"Enable HTTPS\" e ligue de novo.")
NEEDS_PASSWORD = ("Crie antes a senha falada (Painel do Nyx > Criar senha). Sem ela, quem tiver "
                  "o link controlaria o PC.")
NOT_CONNECTED = "O Tailscale não está conectado."


def load_token(path=TOKEN_FILE):
    """The pairing token, created on first use and stored encrypted for this Windows user."""
    try:
        return secret_store.unprotect(json.loads(path.read_text(encoding="utf-8"))["token"]).decode()
    except (OSError, ValueError, KeyError, TypeError):
        token = secrets.token_urlsafe(32)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"token": secret_store.protect(token.encode())}),
                        encoding="utf-8")
        return token


def eye_style():
    """The eyes chosen on the PC face (face.ini: olho=1..6)."""
    try:
        text = (Path(os.environ["LOCALAPPDATA"]) / "Nyx" / "face.ini").read_text(encoding="utf-8-sig")
        found = re.search(r"^olho=([1-6])\s*$", text, re.MULTILINE)
        return int(found.group(1)) if found else 1
    except (OSError, ValueError, KeyError):
        return 1


# --- Tailscale -------------------------------------------------------------------------------

def tailscale_program():
    """Path of tailscale.exe, or None when Tailscale is not installed."""
    program = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tailscale" / "tailscale.exe"
    return str(program) if program.exists() else shutil.which("tailscale")


def tailscale(*arguments, timeout=30):
    return subprocess.run([tailscale_program() or "tailscale", *arguments],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, creationflags=HIDDEN)


def status_json():
    """What `tailscale status` reports, or {} when it is not installed or does not answer."""
    try:
        data = json.loads(tailscale("status", "--json").stdout)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def tailnet():
    """(DNS name, addresses, HTTPS enabled). Empty values when Tailscale is not connected."""
    try:
        data = status_json()
        if data["BackendState"] != "Running":
            return "", [], False
        me = data["Self"]
        return me["DNSName"].rstrip("."), me["TailscaleIPs"], bool(data.get("CertDomains"))
    except (KeyError, TypeError, AttributeError):
        return "", [], False


def serve_config():
    try:
        return json.loads(tailscale("serve", "status", "--json").stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def port_443_target(config):
    for name, site in (config.get("Web") or {}).items():
        if name.endswith(":443"):
            return (site.get("Handlers") or {}).get("/", {}).get("Proxy", "?")
    return "?" if "443" in (config.get("TCP") or {}) else ""


def serve_on():
    """Points https://<this PC> at the server, inside the tailnet. Returns a problem or ""."""
    name, _, https = tailnet()
    if not name:
        return NOT_CONNECTED
    config = serve_config()
    if any((config.get("AllowFunnel") or {}).values()):
        return "Há um Tailscale Funnel ligado (acesso pela internet). Desligue-o antes."
    current = port_443_target(config)
    if current == LOCAL:
        return ""
    if current:
        return "O tailscale serve já usa a porta 443 para outra coisa. Não alterei."
    if not https:
        return ENABLE_HTTPS
    try:
        done = tailscale("serve", "--bg", str(PORT), timeout=15)
    except subprocess.TimeoutExpired as waiting:     # it waits while Serve is not enabled
        said = "".join(part.decode("utf-8", "replace") if isinstance(part, bytes) else part
                       for part in (waiting.stdout, waiting.stderr) if part)
        return ("O tailscale serve não respondeu.\n" + said.strip()
                + "\nDepois de liberar, ligue de novo.")
    if done.returncode:
        return "O tailscale serve falhou: " + (done.stderr or done.stdout).strip()
    return ""


def serve_off():
    if port_443_target(serve_config()) == LOCAL:
        tailscale("serve", "--https=443", "off")


# --- server ----------------------------------------------------------------------------------

def spawn_conversation():
    python = Path(sys.executable).with_name("python.exe")
    started = time.time()
    return asyncio.create_subprocess_exec(
        str(python), str(FOLDER / "call_conversation.py"), cwd=FOLDER, creationflags=HIDDEN,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE), started


def only_tailscale_media(addresses):
    """WebRTC listens on the Tailscale address only, never on the home network or the internet."""
    from aioice import ice

    def host_addresses(use_ipv4, use_ipv6):
        return [a for a in addresses if (use_ipv6 if ":" in a else use_ipv4)]

    ice.get_host_addresses = host_addresses


def voice_track():
    from aiortc import MediaStreamTrack
    from av import AudioFrame

    class VoiceTrack(MediaStreamTrack):
        """Nyx's voice going to the phone; silence while she is quiet."""
        kind = "audio"

        def __init__(self):
            super().__init__()
            self.buffer = bytearray()
            self.samples = 0
            self.started = None

        async def recv(self):
            if self.started is None:
                self.started = time.monotonic()
            await asyncio.sleep(max(0.0, self.started + self.samples / RATE_OUT - time.monotonic()))
            size = FRAME_OUT * 2
            data = bytes(self.buffer[:size]).ljust(size, b"\0")
            del self.buffer[:size]
            frame = AudioFrame(format="s16", layout="mono", samples=FRAME_OUT)
            frame.planes[0].update(data)
            frame.sample_rate, frame.pts = RATE_OUT, self.samples
            frame.time_base = Fraction(1, RATE_OUT)
            self.samples += FRAME_OUT
            return frame

    return VoiceTrack()


class Call:
    """One phone connected to one conversation process."""

    def __init__(self, server, language):
        from aiortc import RTCConfiguration, RTCPeerConnection
        self.server, self.language = server, language
        self.peer = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        self.voice = voice_track()
        self.channel = None
        self.pending = []                 # events that happened before the data channel opened
        self.process = None
        self.heard_at = time.monotonic()
        self.connected = False
        self.ended = False
        self.tasks = []

    def keep(self, coroutine):
        self.tasks.append(asyncio.ensure_future(coroutine))

    async def answer(self, sdp):
        from aiortc import RTCSessionDescription

        @self.peer.on("track")
        def on_track(track):
            if track.kind == "audio":
                self.keep(self.listen(track))

        @self.peer.on("datachannel")
        def on_channel(channel):
            self.channel = channel
            for event in self.pending:
                channel.send(event)
            self.pending.clear()

            @channel.on("message")
            def on_message(message):
                if message == "bye":
                    self.keep_end("hang up")

        @self.peer.on("connectionstatechange")
        def on_state():
            logging.info("Connection: %s", self.peer.connectionState)
            self.connected = self.connected or self.peer.connectionState == "connected"
            if self.peer.connectionState in ("failed", "closed"):
                self.keep_end("connection " + self.peer.connectionState)

        await self.peer.setRemoteDescription(RTCSessionDescription(sdp=sdp, type="offer"))
        self.peer.addTrack(self.voice)
        await self.peer.setLocalDescription(await self.peer.createAnswer())
        self.process = await self.server.conversation()
        self.process.stdin.write(f"go {self.language}\n".encode())
        self.keep(self.relay())
        self.keep(self.watch())
        return self.peer.localDescription.sdp

    def keep_end(self, reason):
        # Not kept in self.tasks: ending cancels those.
        self.server.keep(self.end(reason))

    def tell(self, text):
        if self.channel and self.channel.readyState == "open":
            self.channel.send(text)
        else:
            self.pending.append(text)

    async def listen(self, track):
        """Phone microphone to the conversation: 16 kHz mono, in 100 ms blocks."""
        from aiortc.mediastreams import MediaStreamError
        from av import AudioResampler
        resampler = AudioResampler(format="s16", layout="mono", rate=16000)
        data, block = bytearray(), 3200
        try:
            while not self.process:
                await asyncio.sleep(0.05)
            while True:
                frame = await track.recv()
                self.heard_at = time.monotonic()
                for part in resampler.resample(frame):
                    data += bytes(part.planes[0])[:part.samples * 2]
                while len(data) >= block:
                    self.process.stdin.write(bytes(data[:block]))
                    del data[:block]
                await self.process.stdin.drain()
        except (MediaStreamError, ConnectionError, OSError):
            pass

    async def relay(self):
        """Frames of the conversation to the phone, until it ends by itself."""
        output = self.process.stdout
        try:
            while True:
                kind, length = struct.unpack("<cI", await output.readexactly(5))
                payload = await output.readexactly(length)
                if kind == b"A":
                    self.voice.buffer += payload
                elif kind == b"F":
                    self.voice.buffer.clear()
                elif kind == b"J":
                    self.tell(payload.decode("utf-8"))
        except asyncio.IncompleteReadError:
            pass
        while self.voice.buffer:          # the goodbye is still playing
            await asyncio.sleep(0.1)
        await asyncio.sleep(0.5)
        self.tell(json.dumps({"state": "ended"}))
        await asyncio.sleep(0.3)
        self.keep_end("conversation finished")

    async def watch(self):
        started = time.monotonic()
        while True:
            await asyncio.sleep(1)
            now = time.monotonic()
            if not self.connected and now - started > CONNECT_SECONDS:
                return self.keep_end("never connected")
            if self.connected and now - self.heard_at > SILENT_SECONDS:
                return self.keep_end("no audio from the phone")

    async def end(self, reason):
        if self.ended:
            return
        self.ended = True
        logging.info("Call ended: %s", reason)
        for task in self.tasks:
            task.cancel()
        if self.process:
            self.process.stdin.close()            # hang up: the conversation cleans up and exits
            try:                                  # keeps reading so it never blocks on a full pipe
                await asyncio.wait_for(self.process.communicate(), 20)
            except (asyncio.TimeoutError, ValueError, RuntimeError):
                self.process.kill()
                await self.process.wait()
        await self.peer.close()
        if self.server.call is self:
            self.server.call = None
        self.server.preload()


class Server:
    def __init__(self, token, origins, make_call=Call, has_password=password.configurada):
        self.token, self.origins, self.make_call = token, set(origins), make_call
        self.has_password = has_password
        self.call = None
        self.spare = None                 # conversation preloaded, waiting for the next call
        self.stopping = asyncio.Event()
        self.background = set()

    def keep(self, coroutine):
        task = asyncio.ensure_future(coroutine)
        self.background.add(task)
        task.add_done_callback(self.background.discard)

    def preload(self):
        async def load():
            starting, started = spawn_conversation()
            process = await starting
            process.started = started
            return process
        if not self.stopping.is_set() and self.spare is None:
            self.spare = asyncio.ensure_future(load())

    async def conversation(self):
        spare, self.spare = self.spare, None
        process = await spare if spare else None
        stale = process and (process.returncode is not None or any(
            f.stat().st_mtime > process.started for f in FOLDER.glob("*.py")))
        if stale and process.returncode is None:
            process.kill()
        if not process or stale:
            starting, _ = spawn_conversation()
            process = await starting
        return process

    def authorized(self, request):
        given = request.headers.get("Authorization", "")
        return hmac.compare_digest(given.encode(), f"Bearer {self.token}".encode())

    async def page(self, request):
        from aiohttp import web
        text = PAGE.read_text(encoding="utf-8").replace("{EYE}", str(eye_style()))
        return web.Response(text=text, content_type="text/html", headers={
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; script-src 'self' 'unsafe-inline'; "
                                       "style-src 'unsafe-inline'; connect-src 'self'; "
                                       "frame-ancestors 'none'; base-uri 'none'"})

    async def face_script(self, request):
        from aiohttp import web
        return web.Response(text=FACE_SCRIPT.read_text(encoding="utf-8"),
                            content_type="text/javascript",
                            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    async def offer(self, request):
        from aiohttp import web
        if "Tailscale-Funnel-Request" in request.headers:
            return web.json_response({"error": "internet"}, status=403)
        if request.headers.get("Origin") not in self.origins:
            return web.json_response({"error": "origin"}, status=403)
        if not self.authorized(request):
            logging.warning("Call refused: wrong pairing token")
            return web.json_response({"error": "token"}, status=401)
        if not self.has_password():          # removed after the server was turned on
            return web.json_response({"error": "password"}, status=428)
        if self.call:
            return web.json_response({"error": "busy"}, status=409)
        try:
            data = await request.json()
            sdp, language = data["sdp"], "en" if data.get("language") == "en" else "pt"
        except (ValueError, KeyError, TypeError, AttributeError):
            return web.json_response({"error": "request"}, status=400)
        call = self.call = self.make_call(self, language)     # taken before the first await
        logging.info("Call (%s)", language)
        try:
            answer = await call.answer(sdp)
        except Exception:
            logging.exception("Could not answer the call")
            await call.end("failed to answer")
            return web.json_response({"error": "failed"}, status=500)
        return web.json_response({"sdp": answer, "type": "answer"})

    async def shutdown(self, request):
        """Only for `stop`, on this PC: never through Tailscale (which adds X-Forwarded-For)."""
        from aiohttp import web
        if "X-Forwarded-For" in request.headers or "Origin" in request.headers \
                or not self.authorized(request):
            return web.json_response({"error": "forbidden"}, status=403)
        self.stopping.set()
        return web.json_response({"ok": True})

    async def status(self, request):
        from aiohttp import web
        return web.json_response({"nyx": "call", "busy": bool(self.call)})

    def application(self):
        from aiohttp import web
        app = web.Application(client_max_size=64 * 1024)
        app.router.add_get("/", self.page)
        app.router.add_get("/face.js", self.face_script)
        app.router.add_get("/status", self.status)
        app.router.add_post("/offer", self.offer)
        app.router.add_post("/shutdown", self.shutdown)
        return app


async def run():
    from aiohttp import web
    name, addresses, _ = tailnet()
    if not addresses:
        raise SystemExit("O Tailscale não está conectado.")
    only_tailscale_media(addresses)
    origins = [LOCAL, f"http://localhost:{PORT}", *([f"https://{name}"] if name else [])]
    server = Server(load_token(), origins)
    runner = web.AppRunner(server.application(), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", PORT).start()
    logging.info("Listening on %s", LOCAL)
    server.preload()
    await server.stopping.wait()
    if server.call:
        await server.call.end("server stopped")
    if server.spare:
        process = await server.spare
        process.stdin.close()
        await process.communicate()
    await runner.cleanup()


# --- commands --------------------------------------------------------------------------------

def request(path, data=None, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(urllib.request.Request(LOCAL + path, data=data, headers=headers),
                         timeout=5) as reply:
            return json.load(reply)
    except (OSError, ValueError, urllib.error.URLError):
        return None


def running():
    reply = request("/status")
    return bool(reply and reply.get("nyx") == "call")


def spawn_server():
    """Starts `run` in the background and waits until it answers."""
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(pythonw), str(Path(__file__).resolve()), "run"], cwd=FOLDER,
                     creationflags=subprocess.DETACHED_PROCESS
                     | subprocess.CREATE_NEW_PROCESS_GROUP)
    for _ in range(100):
        time.sleep(0.2)
        if running():
            return True
    return False


def shutdown_server():
    """Asks the server to stop and waits for it. True when nothing is listening any more."""
    if not running():
        return True
    request("/shutdown", data=b"", token=load_token())
    for _ in range(150):                 # ending a call takes up to 20 s
        if not running():
            return True
        time.sleep(0.2)
    return False


def turn_on():
    """Publishes and starts the server. {"on", "problem", "enable_url"}."""
    problem = NEEDS_PASSWORD if not password.configurada() else serve_on()
    if not problem and not running() and not spawn_server():
        serve_off()
        problem = "O servidor não abriu. Veja call.log na pasta do assistente."
    page = re.search(r"https://login\.tailscale\.com/[^\s\"',]+", problem)
    return {"on": not problem, "problem": problem,
            "enable_url": page.group(0).rstrip(".") if page else ""}


def turn_off():
    """True when there was a server to stop."""
    was = running()
    serve_off()
    shutdown_server()
    return was


def pairing():
    """The link that holds the key, and its QR code as rows of 0 and 1. None while off."""
    name = tailnet()[0]
    if not name or not running() or port_443_target(serve_config()) != LOCAL:
        return None
    link = f"https://{name}/#{load_token()}"
    import segno
    rows = ["".join("1" if dot else "0" for dot in row) for row in segno.make(link, error="l").matrix]
    return {"link": link, "qr": rows}


def revoke():
    """New pairing token: old links and QR codes stop working. Returns a problem or ""."""
    was = running()
    if was and not shutdown_server():    # it still holds the old token
        return "O servidor não desligou. O link não foi trocado."
    TOKEN_FILE.unlink(missing_ok=True)
    load_token()
    if was and not spawn_server():
        return "Link trocado, mas o servidor não voltou. Clique em Ligar."
    return ""


def setup_status():
    """What the panel screen shows. No token and no link in it."""
    installed = tailscale_program() is not None
    data = status_json() if installed else {}
    state = data.get("BackendState") or ""
    connected = state == "Running"
    phones = [peer for peer in (data.get("Peer") or {}).values()
              if peer.get("OS") in ("android", "iOS")]
    config = serve_config() if connected else {}
    return {
        "installed": installed,
        "state": state,
        "connected": connected,
        "pc": ((data.get("Self") or {}).get("DNSName") or "").rstrip(".") if connected else "",
        "https": connected and bool(data.get("CertDomains")),
        "serve": port_443_target(config) == LOCAL,
        "funnel": any((config.get("AllowFunnel") or {}).values()),
        "phone": ("online" if any(p.get("Online") for p in phones) else
                  "offline" if phones else "none"),
        "password": password.configurada(),
        "running": running(),
    }


def login_url():
    """The sign-in page Tailscale itself reports, asking it to start a login when needed."""
    data = status_json()
    state = data.get("BackendState")
    if state == "Stopped":               # signed in, only disconnected
        try:
            tailscale("up", timeout=15)
        except (OSError, subprocess.SubprocessError):
            pass
        return ""
    if state == "Running" or not tailscale_program():
        return ""
    if not data.get("AuthURL"):          # `login` keeps waiting for the browser: leave it running
        subprocess.Popen([tailscale_program(), "login"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=HIDDEN)
    for _ in range(30):
        url = data.get("AuthURL") or ""
        if url.startswith("https://"):
            return url
        time.sleep(0.5)
        data = status_json()
    return ""


def start():
    result = turn_on()
    if not result["on"]:
        print("\n" + result["problem"])
        return 1
    print("Servidor ligado em", LOCAL, "(só neste PC)")
    link = f"https://{tailnet()[0]}/#{load_token()}"
    print("\nNo celular (com o Tailscale ligado), leia o QR code ou abra o link.")
    print("O link é a chave de acesso: não o compartilhe.\n")
    try:
        import segno
        segno.make(link, error="l").terminal(compact=True, border=2)
    except Exception as error:                      # an old console may not draw it
        print("(sem QR code:", error, ")")
    print("\n" + link)
    return 0


def autostart(wait=180):
    """At Windows logon: Tailscale may take a while to connect."""
    until = time.monotonic() + wait
    while not tailnet()[0] and time.monotonic() < until:
        time.sleep(5)
    result = turn_on()
    (FOLDER / "call_autostart.log").write_text(result["problem"] or "ok", encoding="utf-8")
    return 0 if result["on"] else 1


def stop():
    print("Servidor desligado." if turn_off() else "O servidor já estava desligado.")
    return 0


def main(command):
    if command == "start":
        return start()
    if command == "stop":
        return stop()
    if command == "autostart":
        return autostart()
    if command == "status":
        name, _, https = tailnet()
        print("Servidor:", "ligado" if running() else "desligado")
        print("Tailscale serve:", "ligado" if port_443_target(serve_config()) == LOCAL else "desligado")
        print("HTTPS na rede Tailscale:", "sim" if https else "não. " + ENABLE_HTTPS)
        return 0
    if command == "run":
        logging.basicConfig(filename=FOLDER / "call.log", filemode="w", level=logging.INFO,
                            encoding="utf-8", format="%(asctime)s %(message)s")
        logging.getLogger("aioice").setLevel(logging.WARNING)
        if sys.stderr is None:      # pythonw: the conversation processes need somewhere to write
            errors = (FOLDER / "call_errors.log").open("w", encoding="utf-8")
            os.dup2(errors.fileno(), 2)
            sys.stderr = sys.stdout = errors
        try:
            asyncio.run(run())
        except Exception:
            logging.exception("Server error")
            return 1
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
