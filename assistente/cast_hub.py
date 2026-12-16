"""The cast part of the hub (call_server.py): phones that receive videos, and the media proxy.

On the hub's HTTPS port (home network, same checks as the call):
  GET  /watch           page that turns a phone browser into a cast device (watch.html)
  GET  /watch/hls.js    hls.js (vendor/hls.light.min.js, Apache-2.0), served here: no CDN
  POST /watch/pair      pairs the phone once: {"name", "token"} (QR link) or {"name", "code"}
                        (6 digits shown in the panel, 10 minutes, 5 tries). Returns its id and
                        key; the key is derived from the pairing token (media_link.device_key)
  GET  /watch/ws        WebSocket the open page keeps; the first message is {"type": "auth",
                        "id", "key"}. While it is open the device is online.
  GET  /m/...           signed media link (media_link.py), forwarded to 127.0.0.1:11470
On the media port (plain HTTP, 8768, home network only): /m/... and nothing else, for
Chromecast, DLNA TVs and VLC, which do not accept the hub's own certificate.
On 127.0.0.1 only, with the pairing token as Bearer, never from a page (no Origin) or a proxy:
  GET  /cast/receivers  {"online": [ids]}
  POST /cast/send       {"id", "message"} -> {"ok"} or {"ok": false, "offline": true}
  POST /cast/pair-code  {"code", "expires"} for the panel
  POST /cast/drop       {"id"}: closes the page of a removed device
"""
import asyncio
import hmac
import json
import logging
import os
import re
import secrets
import time
from pathlib import Path

import devices
import media_link

FOLDER = Path(__file__).resolve().parent
PAGE = FOLDER / "watch.html"
HLS_SCRIPT = FOLDER / "vendor" / "hls.light.min.js"
CODE_SECONDS = 600
CODE_TRIES = 5
AUTH_SECONDS = 10
CHUNK = 64 * 1024
PASS_UP = ("Range", "If-Range", "Accept")
PASS_DOWN = ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Last-Modified",
             "ETag")
DLNA_FEATURES = "DLNA.ORG_OP=01;DLNA.ORG_CI=0;DLNA.ORG_FLAGS=01700000000000000000000000000000"


class CastHub:
    def __init__(self, server, stream_base=None):
        self.server = server
        self.media_key = media_link.key_from_token(server.token)
        self.stream_base = (stream_base or os.environ.get("NYX_STREAM_BASE")
                            or f"http://127.0.0.1:{media_link.STREAM_PORT}")
        self.receivers = {}               # device id -> open WebSocket
        self.code = None                  # [code, expires, tries left]
        self.session = None

    # ----- helpers -----

    def own_origin(self, request):
        address, port = self.server.arrived_at(request)
        home = not address.startswith("127.")
        allowed = {f"https://{address}:{port}"} if home else self.server.origins
        return request.headers.get("Origin") in allowed

    def local_only(self, request):
        return (self.server.arrived_at(request)[0].startswith("127.")
                and "X-Forwarded-For" not in request.headers and "Origin" not in request.headers
                and self.server.authorized(request))

    async def client(self):
        import aiohttp
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(auto_decompress=False)
        return self.session

    async def close(self):
        for socket in list(self.receivers.values()):
            await socket.close()
        if self.session:
            await self.session.close()

    # ----- the phone page -----

    async def page(self, request):
        from aiohttp import web
        host = request.host
        return web.Response(text=PAGE.read_text(encoding="utf-8"), content_type="text/html",
                            headers={
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; script-src 'self' 'unsafe-inline'; "
                                       "style-src 'unsafe-inline'; img-src 'self' data:; "
                                       f"connect-src 'self' wss://{host}; media-src 'self' blob: "
                                       "https: http:; worker-src blob:; frame-ancestors 'none'; "
                                       "base-uri 'none'; form-action 'none'"})

    async def hls_script(self, request):
        from aiohttp import web
        return web.Response(body=HLS_SCRIPT.read_bytes(), content_type="text/javascript",
                            headers={"Cache-Control": "max-age=86400",
                                     "X-Content-Type-Options": "nosniff"})

    async def pair(self, request):
        from aiohttp import web
        if not self.own_origin(request):
            return web.json_response({"error": "origin"}, status=403)
        try:
            data = await request.json()
            name = devices.clean_name(data.get("name"))
        except (ValueError, AttributeError):
            return web.json_response({"error": "request"}, status=400)
        if not name:
            return web.json_response({"error": "name"}, status=400)
        token, code = str(data.get("token") or ""), str(data.get("code") or "").strip()
        if token:
            if not hmac.compare_digest(token.encode(), self.server.token.encode()):
                logging.warning("Pairing refused: wrong token")
                return web.json_response({"error": "token"}, status=401)
        elif not self.take_code(code):
            logging.warning("Pairing refused: wrong or expired code")
            return web.json_response({"error": "code"}, status=401)
        data = devices.load()
        item = devices.add_phone(data, name)
        devices.save(data)
        logging.info("Phone paired: %s", item["id"])
        return web.json_response({"id": item["id"], "name": item["name"],
                                  "key": media_link.device_key(self.server.token, item["id"])})

    def take_code(self, given):
        """True once for the right code; a wrong one spends a try."""
        if not self.code or time.time() > self.code[1] or not re.fullmatch(r"\d{6}", given or ""):
            if self.code and time.time() > self.code[1]:
                self.code = None
            return False
        if hmac.compare_digest(given, self.code[0]):
            self.code = None
            return True
        self.code[2] -= 1
        if self.code[2] <= 0:
            self.code = None
        return False

    def known_phone(self, device_id, key):
        item = devices.find(devices.load(), str(device_id or ""))
        return (item is not None and item.get("kind") == "browser" and isinstance(key, str)
                and hmac.compare_digest(key.encode(),
                                        media_link.device_key(self.server.token, item["id"]).encode())
                ) and item

    async def socket(self, request):
        from aiohttp import WSMsgType, web
        if not self.own_origin(request):
            return web.json_response({"error": "origin"}, status=403)
        ws = web.WebSocketResponse(heartbeat=25, max_msg_size=16 * 1024)
        await ws.prepare(request)
        try:
            first = await asyncio.wait_for(ws.receive(), AUTH_SECONDS)
            hello = json.loads(first.data) if first.type == WSMsgType.TEXT else {}
        except (asyncio.TimeoutError, ValueError, TypeError):
            hello = {}
        item = hello.get("type") == "auth" and self.known_phone(hello.get("id"), hello.get("key"))
        if not item:
            await ws.send_json({"type": "denied"})
            await ws.close()
            return ws
        old = self.receivers.get(item["id"])
        self.receivers[item["id"]] = ws
        if old is not None:
            await old.close()
        await ws.send_json({"type": "hello", "name": item["name"]})
        logging.info("Phone online: %s", item["id"])
        try:
            async for _message in ws:
                pass                      # the page only listens; pings keep it alive
        finally:
            if self.receivers.get(item["id"]) is ws:
                del self.receivers[item["id"]]
            logging.info("Phone offline: %s", item["id"])
        return ws

    # ----- local control (this PC only) -----

    async def local(self, request):
        from aiohttp import web
        if not self.local_only(request):
            return web.json_response({"error": "forbidden"}, status=403)
        name = request.match_info["name"]
        if name == "receivers" and request.method == "GET":
            return web.json_response({"online": list(self.receivers)})
        if request.method != "POST":
            return web.json_response({"error": "request"}, status=404)
        try:
            data = await request.json() if request.can_read_body else {}
        except ValueError:
            return web.json_response({"error": "request"}, status=400)
        if name == "pair-code":
            self.code = [f"{secrets.randbelow(10 ** 6):06d}", time.time() + CODE_SECONDS, CODE_TRIES]
            return web.json_response({"code": self.code[0], "expires": int(self.code[1])})
        if name == "send":
            ws = self.receivers.get(str(data.get("id")))
            if ws is None or ws.closed:
                return web.json_response({"ok": False, "offline": True})
            await ws.send_json(data.get("message") or {})
            return web.json_response({"ok": True})
        if name == "drop":
            ws = self.receivers.pop(str(data.get("id")), None)
            if ws is not None:
                await ws.send_json({"type": "removed"})
                await ws.close()
            return web.json_response({"ok": True})
        return web.json_response({"error": "request"}, status=404)

    # ----- media proxy -----

    async def media(self, request):
        from aiohttp import web
        cors = {"Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Headers": "Range, Content-Type",
                "Access-Control-Expose-Headers": "Content-Length, Content-Range, Accept-Ranges"}
        if request.method == "OPTIONS":
            return web.Response(status=204, headers={**cors, "Access-Control-Allow-Methods":
                                                     "GET, HEAD, OPTIONS"})
        if request.method not in ("GET", "HEAD"):
            return web.Response(status=405, headers=cors)
        target = media_link.check(self.media_key, request.raw_path)
        if target is None:
            return web.Response(status=403, text="link inválido ou vencido", headers=cors)
        headers = {k: request.headers[k] for k in PASS_UP if k in request.headers}
        import aiohttp
        try:
            upstream = await (await self.client()).request(
                request.method, self.stream_base + target, headers=headers, allow_redirects=False,
                timeout=aiohttp.ClientTimeout(sock_connect=5, sock_read=120))
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            return web.Response(status=502, text="servidor de vídeo do Stremio desligado",
                                headers=cors)
        async with upstream:
            out = {k: upstream.headers[k] for k in PASS_DOWN if k in upstream.headers}
            out.update(cors)
            out.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                        "contentFeatures.dlna.org": DLNA_FEATURES,
                        "transferMode.dlna.org": "Streaming"})
            kind = upstream.headers.get("Content-Type", "").lower()
            if upstream.status == 200 and ("mpegurl" in kind or target.split("?")[0].endswith(".m3u8")):
                prefix = request.raw_path[:len(request.raw_path) - len(target)]
                text = media_link.rewrite_playlist(await upstream.text(), prefix)
                out.pop("Content-Length", None)
                out.pop("Content-Type", None)
                return web.Response(text=text if request.method == "GET" else None,
                                    status=200, headers=out,
                                    content_type="application/vnd.apple.mpegurl")
            reply = web.StreamResponse(status=upstream.status, headers=out)
            await reply.prepare(request)
            if request.method == "HEAD":
                return reply
            try:
                async for chunk in upstream.content.iter_chunked(CHUNK):
                    await reply.write(chunk)
                await reply.write_eof()
            except asyncio.CancelledError:
                raise
            except Exception:                 # the device stopped reading (seek, stop)
                pass
            return reply

    # ----- routes -----

    def add_routes(self, app):
        app.router.add_get("/watch", self.page)
        app.router.add_get("/watch/hls.js", self.hls_script)
        app.router.add_post("/watch/pair", self.pair)
        app.router.add_get("/watch/ws", self.socket)
        app.router.add_route("*", "/cast/{name}", self.local)
        self.add_media(app)

    def add_media(self, app):
        app.router.add_route("*", "/m/{rest:.*}", self.media)
