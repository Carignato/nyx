"""Who may place a call to Nyx from the phone: token, origin, one call at a time, shutdown.

Runs the real web application on a local port with a fake call: no WebRTC, no audio, no tokens.
"""
import asyncio
import os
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

    server = call_server.Server(token, ["https://pc.example.ts.net"], make_call=FakeCall)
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
        check("funnel refused", await status("/offer", {**good, "Tailscale-Funnel-Request": "?1"}), 403)
        check("bad request", await status("/offer", good, {}), 400)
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


asyncio.run(main())
print("TUDO OK" if not failures else f"{len(failures)} FALHA(S)")
sys.exit(1 if failures else 0)
