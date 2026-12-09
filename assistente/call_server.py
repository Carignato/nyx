"""Another way into Nyx: talk from the browser of a phone, tablet or other computer (aiortc).

  python call_server.py start     starts the server, shows the link and QR code
  python call_server.py stop      stops the server and removes its `tailscale serve` entry
  python call_server.py status    says whether it is running
  python call_server.py autostart same as `start`, but waits for the network (Windows logon)
  python call_server.py run       runs the server in this window (what `start` does in background)

Two ways to reach it:
  - home network (default): HTTPS on the private addresses of this PC, with a certificate made
    here. It opens only on a network Windows calls Private and when the panel's firewall rule
    (Private profile, local subnet) exists. Callers must be in the same subnet;
  - away from home (optional): `tailscale serve` in front of 127.0.0.1, your tailnet only,
    never `funnel`.

In both:
  - a call needs the random pairing token that is in the link and QR code, and the Host and
    Origin must be the server's own;
  - it only starts, and only answers, when a spoken password exists;
  - WebRTC audio uses only the address the call came through (home or Tailscale);
  - one call at a time. The spoken password and the permissions are those of the conversation.
No port forwarding, UPnP, STUN or TURN: nothing here is reachable from the internet.

The panel screen "Criar outro ponto de entrada" uses setup_status, turn_on, turn_off, pairing,
set_outside and revoke (through panel_api.py call-*).
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import asyncio
import hmac
import ipaddress
import json
import logging
import os
import re
import secrets
import shutil
import socket
import ssl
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
LAN_PORT = int(os.environ.get("NYX_CALL_LAN_PORT") or PORT + 1)
LOCAL = f"http://127.0.0.1:{PORT}"
TOKEN_FILE = Path(os.environ.get("NYX_CALL_TOKEN")
                  or Path(os.environ["LOCALAPPDATA"]) / "Nyx" / "call_token.json")
CONFIG_FILE = TOKEN_FILE.with_name("call.json")
CERT_FILE = TOKEN_FILE.with_name("call_cert.pem")
KEY_FILE = TOKEN_FILE.with_name("call_key.pem")            # encrypted; passphrase under DPAPI
CERT_INFO = TOKEN_FILE.with_name("call_cert.json")
CERT_DAYS = 397                          # browsers reject longer ones
FIREWALL_RULE = "Nyx call (TCP)"         # created by the panel (Screens.cs), with UAC
PRIVATE_RANGES = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
LAN_CHECK_SECONDS = 20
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
NO_NETWORK = "O PC não está em uma rede local."
PUBLIC_NETWORK = ("O Windows trata esta rede como Pública. Na rede de casa, mude para Privada "
                  "(Configurações > Rede e Internet).")
NO_FIREWALL = ("Falta liberar o Firewall do Windows: Painel do Nyx > Criar outro ponto de entrada "
               "> Liberar.")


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


def outside_enabled():
    """Access from away from home (Tailscale), off unless the user turns it on."""
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))["outside"] is True
    except FileNotFoundError:                # installs from before the home network mode
        return port_443_target(serve_config()) == LOCAL if tailscale_program() else False
    except (OSError, ValueError, KeyError, TypeError):
        return False


def save_outside(on):
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps({"outside": bool(on)}), encoding="utf-8")


# --- home network ----------------------------------------------------------------------------

def default_address():
    """The address this PC uses to leave: the one to show first. Nothing is sent."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
    except OSError:
        return ""


def local_addresses():
    """{address: its subnet} for the private IPv4 addresses of this PC, main one first."""
    import ifaddr
    found = {}
    for adapter in ifaddr.get_adapters():
        for item in adapter.ips:
            if not item.is_IPv4:
                continue
            address = ipaddress.ip_address(item.ip)
            if any(address in network for network in PRIVATE_RANGES):
                found[item.ip] = ipaddress.ip_network(f"{item.ip}/{item.network_prefix}", strict=False)
    main = default_address()
    return dict(sorted(found.items(), key=lambda pair: pair[0] != main))


def private_profile_addresses():
    """Addresses on networks that Windows calls Private."""
    script = ("Get-NetConnectionProfile | Where-Object { $_.NetworkCategory -eq 'Private' } | "
              "ForEach-Object { (Get-NetIPAddress -InterfaceIndex $_.InterfaceIndex "
              "-AddressFamily IPv4 -ErrorAction SilentlyContinue).IPAddress }")
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                              capture_output=True, text=True, timeout=30, creationflags=HIDDEN)
        return set(done.stdout.split())
    except (OSError, subprocess.SubprocessError):
        return set()


def server_program():
    """The executable that really listens (a venv launcher starts the base one)."""
    return str(Path(getattr(sys, "_base_executable", sys.executable)).with_name("pythonw.exe"))


def firewall_ready():
    """The panel's inbound rule exists, for this Python and this port. Reading needs no admin."""
    try:
        done = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule",
                               f"name={FIREWALL_RULE}", "verbose"], capture_output=True,
                              timeout=20, creationflags=HIDDEN)
        text = done.stdout.decode("oem", "replace").lower()
    except (OSError, LookupError, subprocess.SubprocessError):
        return False
    return done.returncode == 0 and server_program().lower() in text and str(LAN_PORT) in text


def lan_state():
    """What the home network allows now. "ready": the addresses that may be opened."""
    addresses = local_addresses()
    private = private_profile_addresses() if addresses else set()
    firewall = firewall_ready()
    return {"addresses": list(addresses), "private": [a for a in addresses if a in private],
            "firewall": firewall,
            "ready": {a: n for a, n in addresses.items() if a in private and firewall}}


def lan_problem(state):
    if not state["addresses"]:
        return NO_NETWORK
    if not state["private"]:
        return PUBLIC_NETWORK
    return "" if state["firewall"] else NO_FIREWALL


def certificate(addresses):
    """(certificate file, key file, passphrase), made again when the PC's addresses change."""
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    now = datetime.datetime.now(datetime.timezone.utc)
    try:
        info = json.loads(CERT_INFO.read_text(encoding="utf-8"))
        word = secret_store.unprotect(info["password"])
        if (info["addresses"] == sorted(addresses) and CERT_FILE.exists() and KEY_FILE.exists()
                and info["expires"] > (now + datetime.timedelta(days=7)).isoformat()):
            return CERT_FILE, KEY_FILE, word
    except (OSError, ValueError, KeyError, TypeError):
        pass
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Nyx (this PC)")])
    expires = now + datetime.timedelta(days=CERT_DAYS)
    made = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(expires)
            .add_extension(x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address(a)) for a in sorted(addresses)]), False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
            .sign(key, hashes.SHA256()))
    word = secrets.token_urlsafe(32).encode()
    CERT_FILE.parent.mkdir(parents=True, exist_ok=True)
    KEY_FILE.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                           serialization.PrivateFormat.PKCS8,
                                           serialization.BestAvailableEncryption(word)))
    CERT_FILE.write_bytes(made.public_bytes(serialization.Encoding.PEM))
    CERT_INFO.write_text(json.dumps({"addresses": sorted(addresses), "expires": expires.isoformat(),
                                     "password": secret_store.protect(word)}), encoding="utf-8")
    return CERT_FILE, KEY_FILE, word


def fingerprint():
    """SHA-256 of the certificate, to compare with what the browser shows."""
    import hashlib
    try:
        der = ssl.PEM_cert_to_DER_cert(CERT_FILE.read_text(encoding="ascii"))
    except (OSError, ValueError):
        return ""
    digest = hashlib.sha256(der).hexdigest().upper()
    return ":".join(digest[i:i + 2] for i in range(0, len(digest), 2))


def tls_context(addresses):
    """A server context of Python's own. system_certs replaces ssl.SSLContext with truststore,
    which is meant for clients and drops every incoming connection."""
    cert, key, word = certificate(addresses)
    injected = ssl.SSLContext.__module__.startswith("truststore")
    if injected:
        import truststore
        truststore.extract_from_ssl()
    try:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert, key, word)
    finally:
        if injected:
            truststore.inject_into_ssl()
    return context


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


def only_media_on(addresses):
    """WebRTC listens only on the addresses in this list (read at the time of each call)."""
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
        self.lan = {}                     # open home network addresses: {address: subnet}
        self.outside = False
        self.tailnet_addresses = []
        self.media = []                   # addresses WebRTC may use for the current call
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

    @staticmethod
    def arrived_at(request):
        """(address, port) of this PC that the request came in through."""
        return request.transport.get_extra_info("sockname")[:2]

    def admitted(self, request):
        """The Host must be ours (no DNS rebinding); on the home network, so must the subnet."""
        address, port = self.arrived_at(request)
        if address.startswith("127."):
            hosts = {origin.split("//", 1)[1] for origin in self.origins}
            return request.host in hosts | {f"127.0.0.1:{port}", f"localhost:{port}"}
        subnet = self.lan.get(address)
        try:
            return (subnet is not None and request.host == f"{address}:{port}"
                    and ipaddress.ip_address(request.remote) in subnet)
        except ValueError:
            return False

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
        address, port = self.arrived_at(request)
        home = not address.startswith("127.")
        allowed = {f"https://{address}:{port}"} if home else self.origins
        if request.headers.get("Origin") not in allowed:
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
        if self.call:                                         # another one got in while reading
            return web.json_response({"error": "busy"}, status=409)
        self.media[:] = [address] if home else self.tailnet_addresses
        call = self.call = self.make_call(self, language)     # taken before the next await
        logging.info("Call (%s, %s)", language, "home" if home else "tailscale")
        try:
            answer = await call.answer(sdp)
        except Exception:
            logging.exception("Could not answer the call")
            await call.end("failed to answer")
            return web.json_response({"error": "failed"}, status=500)
        return web.json_response({"sdp": answer, "type": "answer"})

    async def shutdown(self, request):
        """Only for `stop`, on this PC: never from the network or through Tailscale
        (which adds X-Forwarded-For)."""
        from aiohttp import web
        if not self.arrived_at(request)[0].startswith("127.") \
                or "X-Forwarded-For" in request.headers or "Origin" in request.headers \
                or not self.authorized(request):
            return web.json_response({"error": "forbidden"}, status=403)
        self.stopping.set()
        return web.json_response({"ok": True})

    async def status(self, request):
        from aiohttp import web
        reply = {"nyx": "call", "busy": bool(self.call)}
        if self.arrived_at(request)[0].startswith("127.") and "X-Forwarded-For" not in request.headers:
            reply.update(lan=list(self.lan), outside=self.outside)
        return web.json_response(reply)

    def application(self):
        from aiohttp import web

        @web.middleware
        async def guard(request, handler):
            if not self.admitted(request):
                return web.json_response({"error": "host"}, status=403)
            return await handler(request)

        app = web.Application(client_max_size=64 * 1024, middlewares=[guard])
        app.router.add_get("/", self.page)
        app.router.add_get("/face.js", self.face_script)
        app.router.add_get("/status", self.status)
        app.router.add_post("/offer", self.offer)
        app.router.add_post("/shutdown", self.shutdown)
        return app


class HomeNetwork:
    """Opens and closes the HTTPS port as the PC's addresses, network type and firewall change."""

    def __init__(self, server, runner):
        self.server, self.runner = server, runner
        self.sites, self.open, self.seen = [], {}, None
        self.checks = 0

    async def check(self):
        addresses = await asyncio.to_thread(local_addresses)
        self.checks += 1
        # The full check starts PowerShell: only when something may have changed.
        if addresses == self.seen and self.sites and self.checks % 6:
            return
        self.seen = addresses
        ready = (await asyncio.to_thread(lan_state))["ready"]
        if ready != self.open:
            await self.listen(ready)

    async def listen(self, ready):
        from aiohttp import web
        for site in self.sites:
            await site.stop()
        self.sites, self.open = [], {}
        self.server.lan.clear()
        if not ready:
            return
        context = tls_context(list(ready))
        for address, subnet in ready.items():
            site = web.TCPSite(self.runner, address, LAN_PORT, ssl_context=context)
            try:
                await site.start()
            except OSError as error:
                logging.warning("Could not listen on %s:%s: %s", address, LAN_PORT, error)
                continue
            self.sites.append(site)
            self.server.lan[address] = subnet
            self.open[address] = subnet
            logging.info("Listening on https://%s:%s", address, LAN_PORT)


def refresh_tailnet(server):
    name, addresses, _ = tailnet() if server.outside else ("", [], False)
    server.tailnet_addresses = addresses
    server.origins = {LOCAL, f"http://localhost:{PORT}", *([f"https://{name}"] if name else [])}


async def run():
    from aiohttp import web
    server = Server(load_token(), [LOCAL])
    server.outside = outside_enabled()
    only_media_on(server.media)
    refresh_tailnet(server)
    runner = web.AppRunner(server.application(), access_log=None)
    await runner.setup()
    home = HomeNetwork(server, runner)
    await home.check()                    # before the local port: `start` waits for that one
    await web.TCPSite(runner, "127.0.0.1", PORT).start()
    logging.info("Listening on %s", LOCAL)
    server.preload()
    while not server.stopping.is_set():
        try:
            await asyncio.wait_for(server.stopping.wait(), LAN_CHECK_SECONDS)
        except asyncio.TimeoutError:
            try:
                await home.check()
                await asyncio.to_thread(refresh_tailnet, server)
            except Exception:
                logging.exception("Network check")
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


def server_status():
    reply = request("/status")
    return reply if reply and reply.get("nyx") == "call" else None


def running():
    return server_status() is not None


def spawn_server():
    """Starts `run` in the background and waits until it answers."""
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(pythonw), str(Path(__file__).resolve()), "run"], cwd=FOLDER,
                     creationflags=subprocess.DETACHED_PROCESS
                     | subprocess.CREATE_NEW_PROCESS_GROUP)
    for _ in range(200):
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
    """Starts the server. {"on", "problem", "enable_url"}; "problem" may come with "on" when one
    of the two ways in works and the other does not."""
    if not password.configurada():
        return {"on": False, "problem": NEEDS_PASSWORD, "enable_url": ""}
    outside = outside_enabled()
    save_outside(outside)
    away = serve_on() if outside else ""
    if not outside and tailscale_program():
        serve_off()
    state = lan_state()
    home = lan_problem(state)
    works = bool(state["ready"]) or (outside and not away)
    problem = away if works or away else home
    if works and not running() and not spawn_server():
        serve_off()
        works, problem = False, "O servidor não abriu. Veja call.log na pasta do assistente."
    page = re.search(r"https://login\.tailscale\.com/[^\s\"',]+", problem)
    return {"on": works, "problem": problem,
            "enable_url": page.group(0).rstrip(".") if page else ""}


def restart_server():
    return shutdown_server() and spawn_server()


def set_outside(on):
    """Turns the access from away from home on or off. Returns what turn_on found, if on."""
    save_outside(on)
    if not on and tailscale_program():
        serve_off()
    if not running():
        return {"on": False, "problem": "", "enable_url": ""}
    if not shutdown_server():
        return {"on": True, "problem": "O servidor não reiniciou. Desligue e ligue.",
                "enable_url": ""}
    return turn_on()


def turn_off():
    """True when there was a server to stop."""
    was = running()
    if tailscale_program():
        serve_off()
    shutdown_server()
    return was


def entry(base):
    """A link holding the key, and its QR code as rows of 0 and 1."""
    import segno
    link = f"{base}/#{load_token()}"
    rows = ["".join("1" if dot else "0" for dot in row) for row in segno.make(link, error="l").matrix]
    return {"link": link, "qr": rows}


def pairing():
    """{"home": entry or None, "outside": entry or None}; None when nothing is open."""
    status = server_status()
    if not status:
        return None
    home = away = None
    if status.get("lan"):
        home = entry(f"https://{status['lan'][0]}:{LAN_PORT}")
        home["fingerprint"] = fingerprint()
    if status.get("outside") and tailnet()[0] and port_443_target(serve_config()) == LOCAL:
        away = entry(f"https://{tailnet()[0]}")
    return {"home": home, "outside": away} if home or away else None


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
    home = lan_state()
    server = server_status()
    return {
        "lan_addresses": home["addresses"],
        "lan_private": home["private"],
        "firewall": home["firewall"],
        "program": server_program(),
        "port": LAN_PORT,
        "listening": (server or {}).get("lan") or [],
        "outside": outside_enabled(),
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
        "running": server is not None,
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
    if result["problem"]:
        print("\n" + result["problem"])
    if not result["on"]:
        return 1
    found = pairing()
    if not found:
        print("Servidor ligado, mas nenhuma entrada abriu. Veja call.log.")
        return 1
    print("\nO link é a chave de acesso: não o compartilhe.")
    for kind, label in (("home", "Na rede de casa (o navegador avisa sobre o certificado)"),
                        ("outside", "Fora de casa (Tailscale ligado no aparelho)")):
        if not found[kind]:
            continue
        print(f"\n{label}:")
        try:
            import segno
            segno.make(found[kind]["link"], error="l").terminal(compact=True, border=2)
        except Exception as error:                      # an old console may not draw it
            print("(sem QR code:", error, ")")
        print(found[kind]["link"])
    return 0


def autostart(wait=180):
    """At Windows logon: the network may take a while."""
    until = time.monotonic() + wait
    while time.monotonic() < until and not (lan_state()["ready"]
                                            or (outside_enabled() and tailnet()[0])):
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
        status = server_status()
        print("Servidor:", "ligado" if status else "desligado")
        for address in (status or {}).get("lan") or []:
            print(f"Rede de casa: https://{address}:{LAN_PORT}")
        problem = lan_problem(lan_state())
        if problem:
            print("Rede de casa:", problem)
        print("Fora de casa (Tailscale):", "ligado" if outside_enabled() else "desligado")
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
