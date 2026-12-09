"""Who may talk to Nyx from another device: token, host, origin, one at a time, shutdown.

Runs the real web application on a local port with a fake call: no WebRTC, no audio, no tokens.
"""
import asyncio
import ipaddress
import json
import os
import ssl
import subprocess
import sys
import tempfile
from pathlib import Path

FOLDER = Path(tempfile.mkdtemp(prefix="nyx-call-"))
os.environ["NYX_CALL_TOKEN"] = str(FOLDER / "call_token.json")
os.environ["NYX_ESTADO"] = str(FOLDER / "state.txt")
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))

import aiohttp  # noqa: E402
from aiohttp import web  # noqa: E402
import truststore  # noqa: E402

import call_server  # noqa: E402
import conversation  # noqa: E402

failures = []


def check(name, got, expected):
    ok = got == expected
    print(("ok   " if ok else "FALHA"), name, "" if ok else f"(got {got!r}, expected {expected!r})")
    if not ok:
        failures.append(name)


class FakeCall:
    def __init__(self, server, language):
        self.language = language

    async def answer(self, sdp):
        return "answer"


async def main():
    token = call_server.load_token()
    check("token is long", len(token) >= 40, True)
    check("token is kept", call_server.load_token(), token)
    check("token is not stored in clear",
          token in call_server.TOKEN_FILE.read_text(encoding="utf-8"), False)

    has_password = [True]
    server = call_server.Server(token, ["https://pc.example.ts.net"], make_call=FakeCall,
                                has_password=lambda: has_password[0])
    runner = web.AppRunner(server.application())
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    good = {"Origin": "https://pc.example.ts.net", "Authorization": f"Bearer {token}"}
    offer = {"sdp": "x", "language": "en"}
    async with aiohttp.ClientSession() as session:
        async def status(path, headers, body=offer):
            async with session.post(url + path, headers=headers, json=body) as reply:
                return reply.status

        async with session.get(url + "/") as reply:
            page = await reply.text()
            check("page is served", reply.status, 200)
            check("page has no token", token in page, False)
            check("page gets the eye style", 'data-eye="{EYE}"' in page, False)
        async with session.get(url + "/face.js") as reply:
            check("face script is served", (reply.status, "NyxFace" in await reply.text()), (200, True))
        check("no token", await status("/offer", {"Origin": good["Origin"]}), 401)
        check("wrong token", await status("/offer", {**good, "Authorization": "Bearer x"}), 401)
        check("no origin", await status("/offer", {"Authorization": good["Authorization"]}), 403)
        check("other origin", await status("/offer", {**good, "Origin": "https://evil.example"}), 403)
        check("other host (DNS rebinding)", await status(
            "/offer", {**good, "Host": "evil.example"}), 403)
        check("funnel refused", await status("/offer", {**good, "Tailscale-Funnel-Request": "?1"}), 403)
        check("bad request", await status("/offer", good, {}), 400)
        has_password[0] = False
        check("no spoken password", await status("/offer", good), 428)
        has_password[0] = True
        check("call accepted", await status("/offer", good), 200)
        check("language of the call", server.call.language, "en")
        check("only one call", await status("/offer", good), 409)
        local = {"Authorization": good["Authorization"]}
        check("shutdown without token", await status("/shutdown", {}), 403)
        check("shutdown through tailscale", await status(
            "/shutdown", {**local, "X-Forwarded-For": "100.64.0.1"}), 403)
        check("shutdown from a page", await status("/shutdown", good), 403)
        check("shutdown on this PC", await status("/shutdown", local), 200)
    await runner.cleanup()

    ini = FOLDER / "Nyx" / "face.ini"
    ini.parent.mkdir()
    os.environ["LOCALAPPDATA"], real = str(FOLDER), os.environ["LOCALAPPDATA"]
    ini.write_text("x=1\nolho=5\n", encoding="utf-8")
    check("eyes of face.ini", call_server.eye_style(), 5)
    ini.unlink()
    check("eyes without face.ini", call_server.eye_style(), 1)
    os.environ["LOCALAPPDATA"] = real

    check("tools cannot read the token", conversation.touches_protected_file(
        {"command": r"type $env:LOCALAPPDATA\Nyx\call_token.json"}), True)
    check("changing the call server asks", conversation.motivo_confirmacao(
        "mcp__ps__powershell", {"command": "notepad call_server.py"}), "programa")
    # An early transcription decides the pause; this crashed when the argument hid the module.
    check("pause of a transcribed sentence", conversation.pause_blocks("que horas são?", False, 1.8) > 0, True)

    serve = {"Web": {"pc.ts.net:443": {"Handlers": {"/": {"Proxy": call_server.LOCAL}}}}}
    check("our serve entry", call_server.port_443_target(serve), call_server.LOCAL)
    check("no serve entry", call_server.port_443_target({}), "")


async def check_home_network():
    """HTTPS on a real private address of this PC: certificate, Host, subnet and Origin."""
    addresses = call_server.local_addresses()
    if not addresses:
        print("(sem rede local: HTTPS não testado)")
        return
    address, subnet = next(iter(addresses.items()))
    cert, key, word = call_server.certificate([address])
    check("key is encrypted on disk", b"ENCRYPTED" in key.read_bytes(), True)
    made = cert.read_bytes()
    call_server.certificate([address])
    check("certificate is kept", cert.read_bytes(), made)
    call_server.certificate([address, "10.1.2.3"])
    check("new addresses, new certificate", cert.read_bytes() != made, True)
    context = call_server.tls_context([address])
    token = call_server.load_token()
    server = call_server.Server(token, [], make_call=FakeCall, has_password=lambda: True)
    server.lan = {address: subnet}
    runner = web.AppRunner(server.application())
    await runner.setup()
    site = web.TCPSite(runner, address, 0, ssl_context=context)   # same machine: no firewall rule
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    url = f"https://{address}:{port}"
    truststore.extract_from_ssl()      # the client here must check our own certificate
    trust = ssl.create_default_context(cafile=str(cert))          # checks the address in it
    good = {"Origin": url, "Authorization": f"Bearer {token}"}
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=trust)) as session:
        async def post(path, headers):
            async with session.post(url + path, headers=headers, json={"sdp": "x"}) as reply:
                return reply.status

        check("home: wrong host", await post("/offer", {**good, "Host": "evil.example"}), 403)
        check("home: loopback origin refused", await post(
            "/offer", {**good, "Origin": call_server.LOCAL}), 403)
        check("home: no token", await post("/offer", {"Origin": url}), 401)
        check("home: shutdown refused", await post(
            "/shutdown", {"Authorization": good["Authorization"]}), 403)
        async with session.get(url + "/status") as reply:
            check("home: status says little", sorted(await reply.json()), ["busy", "nyx"])
        check("home: call accepted", await post("/offer", good), 200)
        check("home: audio only on that address", server.media, [address])
        server.lan = {address: ipaddress.ip_network("10.99.0.0/24")}
        check("home: caller outside the subnet", await post("/offer", good), 403)
    await runner.cleanup()
    truststore.inject_into_ssl()


def check_setup():
    """The panel screen's checks and buttons, with a fake Tailscale and no real server."""
    server_up = [False]
    state = {"data": {}, "serve": {}, "commands": []}
    installed = ["tailscale.exe"]

    def tailscale(*arguments, timeout=30):
        state["commands"].append(arguments)
        if arguments[0] == "status":
            out = json.dumps(state["data"])
        elif arguments[:2] == ("serve", "status"):
            out = json.dumps(state["serve"])
        elif arguments[:2] == ("serve", "--bg"):
            if state.get("serve_disabled"):
                raise subprocess.TimeoutExpired("tailscale", timeout, output=
                    "Serve is not enabled on your tailnet.\nTo enable, visit:\n\n"
                    "  https://login.tailscale.com/f/serve?node=abc\n")
            state["serve"], out = {"Web": {"pc.ts.net:443": {"Handlers": {"/": {
                "Proxy": call_server.LOCAL}}}}}, ""
        else:
            state["serve"], out = {}, ""
        return subprocess.CompletedProcess(arguments, 0, out, "")

    with_password = [False]
    home = {"addresses": ["192.168.1.10"], "private": [], "firewall": False, "ready": {}}
    call_server.lan_state = lambda: dict(home)
    call_server.server_status = lambda: ({"lan": list(home["ready"]),
                                          "outside": call_server.outside_enabled()}
                                         if server_up[0] else None)
    call_server.tailscale = tailscale
    call_server.tailscale_program = lambda: installed[0]
    call_server.password.configurada = lambda: with_password[0]
    call_server.running = lambda: server_up[0]
    call_server.spawn_server = lambda: server_up.__setitem__(0, True) or True
    call_server.shutdown_server = lambda: server_up.__setitem__(0, False) or True

    installed[0] = None
    check("not installed", call_server.setup_status()["installed"], False)
    installed[0] = "tailscale.exe"
    state["data"] = {"BackendState": "NeedsLogin", "AuthURL": "https://login.tailscale.com/a/xyz"}
    check("not signed in", call_server.setup_status()["connected"], False)
    started, real_popen = [], subprocess.Popen
    subprocess.Popen = lambda *a, **k: started.append(a)
    check("sign-in page is the one reported", call_server.login_url(),
          "https://login.tailscale.com/a/xyz")
    subprocess.Popen = real_popen
    check("no second login when a page is pending", started, [])
    state["data"] = {"BackendState": "Running", "CertDomains": ["pc.ts.net"],
                     "Self": {"DNSName": "pc.ts.net.", "TailscaleIPs": ["100.64.0.2"]},
                     "Peer": {"a": {"OS": "android", "Online": True}}}
    found = call_server.setup_status()
    check("signed in with HTTPS and phone", (found["connected"], found["https"], found["phone"],
                                             found["pc"]), (True, True, "online", "pc.ts.net"))
    result = call_server.turn_on()
    check("no password: stays off", (result["on"], server_up[0], state["serve"]), (False, False, {}))
    with_password[0] = True
    result = call_server.turn_on()
    check("public network: stays off", (result["on"], result["problem"], server_up[0]),
          (False, call_server.PUBLIC_NETWORK, False))
    home["private"] = ["192.168.1.10"]
    check("no firewall rule: stays off", call_server.turn_on()["problem"], call_server.NO_FIREWALL)
    home.update(firewall=True, ready={"192.168.1.10": None})
    check("home network without Tailscale", (call_server.turn_on()["on"], state["serve"]), (True, {}))
    found = call_server.pairing()
    first = found["home"]["link"]
    check("home link", first, f"https://192.168.1.10:{call_server.LAN_PORT}/#"
          + call_server.load_token())
    check("nothing outside unless asked", found["outside"], None)
    check("QR is square", len(found["home"]["qr"]), len(found["home"]["qr"][0]))
    state["serve_disabled"] = True
    result = call_server.set_outside(True)
    check("serve disabled: its page, home still on", (result["on"], result["enable_url"]),
          (True, "https://login.tailscale.com/f/serve?node=abc"))
    state["serve_disabled"] = False
    check("away from home on", call_server.set_outside(True)["problem"], "")
    check("both links", call_server.pairing()["outside"]["link"],
          "https://pc.ts.net/#" + call_server.load_token())
    check("status has no token", call_server.load_token() in json.dumps(call_server.setup_status()),
          False)
    check("revoke", (call_server.revoke(), server_up[0]), ("", True))
    check("new link after revoke", call_server.pairing()["home"]["link"] != first, True)
    call_server.set_outside(False)
    check("away from home off", (state["serve"], call_server.pairing()["outside"]), ({}, None))
    call_server.turn_off()
    check("turns off", (server_up[0], state["serve"], call_server.pairing()), (False, {}, None))
    check("never funnel", any("funnel" in part for command in state["commands"] for part in command),
          False)
    check("tools cannot print the link", conversation.touches_protected_file(
        {"command": "python panel_api.py call-link"}), True)
    check("panel bridge asks", conversation.motivo_confirmacao(
        "mcp__ps__powershell", {"command": "python panel_api.py senha-definir"}), "programa")


asyncio.run(main())
asyncio.run(check_home_network())
check_setup()
print("TUDO OK" if not failures else f"{len(failures)} FALHA(S)")
sys.exit(1 if failures else 0)
