"""Cast devices: the list, choosing by name, signed media links and the hub's cast routes.

Offline: fake SSDP and mDNS answers, a fake Stremio server (port 11470) on a random local port,
and the real hub application (call_server.py + cast_hub.py) on another. Nothing reaches a TV.
"""
import asyncio
import ipaddress
import json
import os
import sys
import tempfile
import time
from pathlib import Path

FOLDER = Path(tempfile.mkdtemp(prefix="nyx-devices-"))
os.environ["LOCALAPPDATA"] = str(FOLDER)
os.environ["NYX_CALL_TOKEN"] = str(FOLDER / "Nyx" / "call_token.json")
os.environ["NYX_CAST_OFF"] = "1"
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))

import aiohttp  # noqa: E402
from aiohttp import web  # noqa: E402

import call_server  # noqa: E402
import cast  # noqa: E402
import devices  # noqa: E402
import media_link  # noqa: E402

failures = []


def check(name, got, expected):
    ok = got == expected
    print(("ok   " if ok else "FALHA"), name, "" if ok else f"(got {got!r}, expected {expected!r})")
    if not ok:
        failures.append(name)


# ---------- SSDP and mDNS answers (fake) ----------

SSDP_ANSWER = (b"HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=1800\r\n"
               b"Location: http://192.168.0.50:9197/dmr\r\nST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n"
               b"USN: uuid:sala-1::urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n")
headers = cast.ler_resposta_ssdp(SSDP_ANSWER)
check("SSDP: location", headers.get("location"), "http://192.168.0.50:9197/dmr")
check("SSDP: NOTIFY also read", cast.ler_resposta_ssdp(
    b"NOTIFY * HTTP/1.1\r\nLOCATION: http://h/d\r\n\r\n").get("location"), "http://h/d")
check("SSDP: other answer ignored", cast.ler_resposta_ssdp(b"HTTP/1.1 404 Not Found\r\n\r\n"), {})
check("SSDP: garbage ignored", cast.ler_resposta_ssdp(b"\xff\xfe garbage"), {})

TXT = {b"id": b"7a6c1f0e9d2b4c3a8f1e2d3c4b5a6978", b"fn": "TV do Quarto".encode(), b"md": b"Chromecast",
       b"rs": b"", b"ve": b"05"}
item = devices.chromecast_from_service(TXT, ["192.168.0.60"], 8009)
check("mDNS: Chromecast", (item["kind"], item["name"], item["model"], item["host"], item["port"]),
      ("chromecast", "TV do Quarto", "Chromecast", "192.168.0.60", 8009))
check("mDNS: id as UUID", item["id"], "7a6c1f0e-9d2b-4c3a-8f1e-2d3c4b5a6978")
check("mDNS: without id", devices.chromecast_from_service({b"fn": b"X"}, ["1.2.3.4"], 8009), None)
check("mDNS: bad id", devices.chromecast_from_service({b"id": b"zz", b"fn": b"X"}, ["1.2.3.4"], 8009), None)
check("mDNS: no address", devices.chromecast_from_service(TXT, [], 8009), None)

# ---------- the list ----------

data = devices.load()
check("empty list at first", data["devices"], [])
dlna = {"kind": "dlna", "id": "uuid:sala-1", "name": "[TV] Samsung Sala", "model": "Samsung UE55",
        "location": "http://192.168.0.50:9197/dmr", "control": "http://192.168.0.50:9197/c",
        "service": "urn:schemas-upnp-org:service:AVTransport:1", "host": "192.168.0.50"}
devices.merge(data, [dict(dlna), dict(item)])
check("search adds both", [d["name"] for d in data["devices"]], ["[TV] Samsung Sala", "TV do Quarto"])
devices.rename(data, "uuid:sala-1", "TV da Sala")
devices.merge(data, [dict(dlna, location="http://192.168.0.51:9197/dmr")])
sala = devices.find(data, "uuid:sala-1")
check("new search keeps the user's name", sala["name"], "TV da Sala")
check("new search updates the address", sala["location"], "http://192.168.0.51:9197/dmr")
try:
    devices.rename(data, "uuid:sala-1", "tv do quarto")
    check("two devices cannot share a name", "renamed", "refused")
except ValueError:
    check("two devices cannot share a name", "refused", "refused")
joao = devices.add_phone(data, "Celular do João <script>")
check("phone name cleaned", joao["name"], "Celular do João script")
devices.rename(data, joao["id"], "Celular do João")
maria = devices.add_phone(data, "Celular da Maria")
devices.save(data)
check("list saved", [d["name"] for d in devices.load()["devices"]],
      ["TV da Sala", "TV do Quarto", "Celular do João", "Celular da Maria"])
check("no secret in the list file", "key" in devices.path().read_text(encoding="utf-8"), False)
listing = devices.listing(data, {"uuid:sala-1": True})
check("panel listing", (listing[0]["kind_label"], listing[0]["online"], listing[1]["online"], "location" in listing[0]),
      ("TV (DLNA)", True, False, False))


class Answer:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener(url, timeout=None):
    if "192.168.0.51" in url:
        return Answer()
    raise OSError("no answer")


def connect(address, timeout=None):
    if address[0] == "192.168.0.60":
        class S:
            def close(self):
                pass
        return S()
    raise OSError("refused")


online = devices.check_online(data, [joao["id"]], opener, connect)
check("online check", online, {"uuid:sala-1": True, item["id"]: True, joao["id"]: True, maria["id"]: False})

# ---------- choosing by name ----------

def pick(spoken, on):
    result = devices.resolve(data, spoken, {d["id"]: d["id"] in on for d in data["devices"]})
    return result["device"]["name"] if "device" in result else (
        result["reason"], [d["name"] for d in result["candidates"]])


everyone = {"uuid:sala-1", item["id"], joao["id"], maria["id"]}
check("TV by room", pick("TV do quarto", everyone), "TV do Quarto")
check("TV with accent", pick("televisão da sala", everyone), "TV da Sala")
check("two TVs on: asks", pick("a TV", everyone), ("ambiguous", ["TV da Sala", "TV do Quarto"]))
check("two TVs, one on: that one", pick("tv", {"uuid:sala-1"}), "TV da Sala")
check("phone by owner", pick("celular do João", everyone), "Celular do João")
check("two phones on: asks", pick("celular", everyone), ("ambiguous", ["Celular do João", "Celular da Maria"]))
check("phone page closed: offline", pick("celular da Maria", {joao["id"]}), ("offline", ["Celular da Maria"]))
check("unknown name", pick("geladeira", everyone), ("not_found", []))
check("Chromecast word", pick("chromecast", everyone), "TV do Quarto")
none = devices.resolve({"devices": []}, "tv", {})
check("empty list", none["reason"], "none")
text = devices.message(devices.resolve(data, "celular da Maria", {}), "celular da Maria", data)
check("phone offline: says to open the page", "Abra a página da Nyx no celular" in text, True)
text = devices.message(devices.resolve(data, "TV do quarto", {}), "TV do quarto", data)
check("TV offline: says to check and search", ("ligada" in text, "procure novos dispositivos" in text), (True, True))
text = devices.message({"reason": "not_found"}, "geladeira", data)
check("not found: names the known ones", ("TV da Sala" in text, "Procurar" in text or "procure" in text), (True, True))
check("no Kodi anywhere", "kodi" in json.dumps(devices.KINDS).lower() + text.lower(), False)
devices.remove(data, maria["id"])
check("remove", [d["name"] for d in data["devices"]][-1], "Celular do João")

# ---------- signed links ----------

key = media_link.key_from_token("a" * 43)
other = media_link.key_from_token("b" * 43)
now = 1_800_000_000
path = media_link.sign(key, "/abc123/1", now)
check("valid link", media_link.check(key, path, now + 60), "/abc123/1")
check("still valid after 5 h", media_link.check(key, path, now + 5 * 3600), "/abc123/1")
check("expired after 6 h", media_link.check(key, path, now + 6 * 3600 + 1), None)
check("new token (revoked): refused", media_link.check(other, path, now), None)
check("other video: refused", media_link.check(key, path.replace("/abc123/1", "/abc123/2"), now), None)
check("extra query: refused", media_link.check(key, path + "?x=1", now), None)
forged = path.split("/")
forged[2] = str(now + 9 * 3600)                          # longer life, same signature
check("changed expiry: refused", media_link.check(key, "/".join(forged), now), None)
far = media_link.sign(key, "/abc123/1", now, ttl=30 * 24 * 3600)
check("too far in the future: refused", media_link.check(key, far, now), None)
check("not a link", media_link.check(key, "/abc123/1", now), None)

current = {"video": "http://192.168.0.10:11470/abc123/1",
           "legenda": "http://192.168.0.10:11470/subtitles.srt?from=https%3A%2F%2Fsub%2Fa.srt"}
found = media_link.links(key, current, "http://192.168.0.10:8768", now)
hls = found["hls"].split(":8768", 1)[1]
target = media_link.check(key, hls, now)
check("HLS master allowed", target is not None and target.startswith("/hlsv2/nyx"), True)
folder = hls.split("/hlsv2/")[0]
nyx_id = target.split("/")[2]
check("HLS segment in the same folder", media_link.check(key, f"{folder}/hlsv2/{nyx_id}/stream-0/12.ts", now),
      f"/hlsv2/{nyx_id}/stream-0/12.ts")
check("HLS other video (mediaURL): refused", media_link.check(
    key, f"{folder}/hlsv2/{nyx_id}/master.m3u8?mediaURL=http%3A%2F%2Fevil%2Fx", now), None)
check("HLS outside the folder: refused", media_link.check(key, f"{folder}/hlsv2/{nyx_id}/../../etc", now), None)
check("HLS fetches over loopback", "127.0.0.1%3A11470" in target, True)
check("subtitle VTT", media_link.check(key, found["subtitle_vtt"].split(":8768", 1)[1], now).startswith(
    "/subtitles.vtt?from="), True)
outside = media_link.links(key, {"video": "https://cdn.example/x.mp4"}, "http://h:8768", now)
check("internet link stays as it is", outside["video"], "https://cdn.example/x.mp4")
check("device key depends on token and id", (
    media_link.device_key("a" * 43, "phone-1") == media_link.device_key("a" * 43, "phone-1"),
    media_link.device_key("a" * 43, "phone-1") == media_link.device_key("a" * 43, "phone-2"),
    media_link.device_key("a" * 43, "phone-1") == media_link.device_key("b" * 43, "phone-1")),
    (True, False, False))
playlist = media_link.rewrite_playlist(
    "#EXTM3U\n/hlsv2/nyx1/v.m3u8\nhttp://127.0.0.1:11470/hlsv2/nyx1/a.m3u8\nrelative.m3u8\n", "/m/1/s/g")
check("playlist kept under the signed folder", playlist.splitlines()[1:],
      ["/m/1/s/g/hlsv2/nyx1/v.m3u8", "/m/1/s/g/hlsv2/nyx1/a.m3u8", "relative.m3u8"])


# ---------- the hub: proxy with Range, routes, pairing, WebSocket ----------

VIDEO = bytes(range(256)) * 40                     # 10240 bytes


async def fake_stremio(request):
    """Stands for 127.0.0.1:11470: Range, HEAD and an HLS playlist."""
    if request.path.endswith(".m3u8"):
        return web.Response(text="#EXTM3U\n/hlsv2/nyxabc/stream.m3u8\n",
                            content_type="application/vnd.apple.mpegurl")
    if request.path != "/abc123/1":
        return web.Response(status=404)
    size = len(VIDEO)
    wanted = request.headers.get("Range", "")
    if wanted.startswith("bytes="):
        start, _, end = wanted[6:].partition("-")
        start, end = int(start), int(end) if end else size - 1
        return web.Response(body=VIDEO[start:end + 1], status=206, content_type="video/mp4",
                            headers={"Content-Range": f"bytes {start}-{end}/{size}",
                                     "Accept-Ranges": "bytes"})
    return web.Response(body=VIDEO, content_type="video/mp4", headers={"Accept-Ranges": "bytes"})


async def start(app, host="127.0.0.1"):
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host, 0)
    await site.start()
    return runner, site._server.sockets[0].getsockname()[1]


async def hub_tests():
    stream_app = web.Application()
    stream_app.router.add_route("*", "/{tail:.*}", fake_stremio)
    stream_runner, stream_port = await start(stream_app)
    os.environ["NYX_STREAM_BASE"] = f"http://127.0.0.1:{stream_port}"

    token = call_server.load_token()
    server = call_server.Server(token, ["https://pc.example.local"], has_password=lambda: True)
    hub_runner, port = await start(server.application())
    url = f"http://127.0.0.1:{port}"
    key = media_link.key_from_token(token)
    local = {"Authorization": f"Bearer {token}"}
    page = {"Origin": "https://pc.example.local"}
    async with aiohttp.ClientSession() as session:
        link = media_link.sign(key, "/abc123/1")
        async with session.get(url + link, headers={"Range": "bytes=10-19"}) as reply:
            body = await reply.read()
            check("proxy: Range answered", (reply.status, body, reply.headers.get("Content-Range")),
                  (206, VIDEO[10:20], f"bytes 10-19/{len(VIDEO)}"))
            check("proxy: CORS for Chromecast", reply.headers.get("Access-Control-Allow-Origin"), "*")
        async with session.get(url + link) as reply:
            check("proxy: whole file", (reply.status, len(await reply.read())), (200, len(VIDEO)))
        async with session.head(url + link) as reply:
            check("proxy: HEAD", (reply.status, reply.headers.get("Content-Type")), (200, "video/mp4"))
        async with session.get(url + "/abc123/1") as reply:
            check("proxy: no raw 11470 path on the hub", reply.status, 404)
        async with session.get(url + link.replace("/abc123/1", "/abc123/2")) as reply:
            check("proxy: other file refused", reply.status, 403)
        expired = media_link.sign(key, "/abc123/1", time.time() - 7 * 3600)
        async with session.get(url + expired) as reply:
            check("proxy: expired link refused", reply.status, 403)
        hls = media_link.sign(key, "/hlsv2/nyxabc/master.m3u8")
        async with session.get(url + hls) as reply:
            text = await reply.text()
            check("proxy: playlist rewritten", text.splitlines()[1],
                  hls[:hls.index("/hlsv2/")] + "/hlsv2/nyxabc/stream.m3u8")

        async def status(method, path, headers=None, body=None):
            async with session.request(method, url + path, headers=headers or {}, json=body) as reply:
                return reply.status

        check("local route without token", await status("GET", "/cast/receivers"), 403)
        check("local route with wrong token", await status("GET", "/cast/receivers",
                                                           {"Authorization": "Bearer x"}), 403)
        check("local route from a page (Origin)", await status("GET", "/cast/receivers", {**local, **page}), 403)
        check("local route through a proxy", await status("GET", "/cast/receivers",
                                                          {**local, "X-Forwarded-For": "1.2.3.4"}), 403)
        check("local route with token", await status("GET", "/cast/receivers", local), 200)
        check("pair-code without token", await status("POST", "/cast/pair-code", {}, {}), 403)

        check("pair without origin", await status("POST", "/watch/pair", {}, {"name": "A", "token": token}), 403)
        check("pair with wrong token", await status("POST", "/watch/pair", page, {"name": "A", "token": "x"}), 401)
        check("pair with code before any code", await status("POST", "/watch/pair", page,
                                                              {"name": "A", "code": "123456"}), 401)
        async with session.post(url + "/cast/pair-code", headers=local, json={}) as reply:
            code = (await reply.json())["code"]
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            await status("POST", "/watch/pair", page, {"name": "A", "code": wrong})
        check("code dies after 5 wrong tries", await status("POST", "/watch/pair", page,
                                                            {"name": "A", "code": code}), 401)
        async with session.post(url + "/cast/pair-code", headers=local, json={}) as reply:
            code = (await reply.json())["code"]
        async with session.post(url + "/watch/pair", headers=page,
                                json={"name": "Celular do Teste", "code": code}) as reply:
            paired = await reply.json()
            check("pair with code", (reply.status, paired["name"]), (200, "Celular do Teste"))
        check("code is single use", await status("POST", "/watch/pair", page,
                                                 {"name": "B", "code": code}), 401)
        check("paired phone in the list", devices.find(devices.load(), paired["id"])["kind"], "browser")
        check("key is the derived one", paired["key"], media_link.device_key(token, paired["id"]))

        async with session.ws_connect(url + "/watch/ws", headers=page) as ws:
            await ws.send_json({"type": "auth", "id": paired["id"], "key": "wrong"})
            check("WebSocket: wrong key denied", (await ws.receive_json())["type"], "denied")
        async with session.ws_connect(url + "/watch/ws", headers=page) as ws:
            await ws.send_json({"type": "auth", "id": paired["id"], "key": paired["key"]})
            check("WebSocket: hello", (await ws.receive_json())["name"], "Celular do Teste")
            async with session.get(url + "/cast/receivers", headers=local) as reply:
                check("phone online", (await reply.json())["online"], [paired["id"]])
            async with session.post(url + "/cast/send", headers=local, json={
                    "id": paired["id"], "message": {"type": "play", "video": "/m/x"}}) as reply:
                check("send to the phone", (await reply.json())["ok"], True)
            check("phone gets the video", (await ws.receive_json())["video"], "/m/x")
            async with session.post(url + "/cast/drop", headers=local, json={"id": paired["id"]}) as reply:
                pass
            check("removed phone is told", (await ws.receive_json())["type"], "removed")
        await asyncio.sleep(0.2)
        async with session.post(url + "/cast/send", headers=local, json={
                "id": paired["id"], "message": {"type": "play"}}) as reply:
            check("page closed: offline", await reply.json(), {"ok": False, "offline": True})
        async with session.get(url + "/watch") as reply:
            text = await reply.text()
            check("page served without token", (reply.status, token in text), (200, False))
            check("page loads hls.js from the hub", "/watch/hls.js" in text and "cdn" not in text.lower(), True)
        async with session.get(url + "/watch/hls.js") as reply:
            check("hls.js served locally", (reply.status, len(await reply.read()) > 100_000), (200, True))
        devices_data = devices.load()
        devices.remove(devices_data, paired["id"])
        devices.save(devices_data)
        async with session.ws_connect(url + "/watch/ws", headers=page) as ws:
            await ws.send_json({"type": "auth", "id": paired["id"], "key": paired["key"]})
            check("WebSocket: removed phone denied", (await ws.receive_json())["type"], "denied")

    # The plain HTTP media port: signed links only, home subnet only.
    server.lan = {"127.0.0.1": ipaddress.ip_network("127.0.0.0/8")}
    media_runner, media_port = await start(server.media_application())
    media = f"http://127.0.0.1:{media_port}"
    async with aiohttp.ClientSession() as session:
        async with session.get(media + link, headers={"Range": "bytes=0-3"}) as reply:
            check("media port: signed link", (reply.status, await reply.read()), (206, VIDEO[:4]))
        async with session.get(media + "/watch") as reply:
            check("media port: no page", reply.status, 404)
        async with session.get(media + "/cast/receivers", headers=local) as reply:
            check("media port: no control", reply.status, 404)
        async with session.get(media + link, headers={"Host": "evil.example"}) as reply:
            check("media port: other Host", reply.status, 403)
    server.lan = {}
    async with aiohttp.ClientSession() as session:
        async with session.get(media + link) as reply:
            check("media port: outside the home subnet", reply.status, 403)
    await server.cast.close()
    for runner in (media_runner, hub_runner, stream_runner):
        await runner.cleanup()


check("firewall: both ports in a range", call_server.ports_allowed("Porta local: 8766-8768", 8766, 8768), True)
check("firewall: both ports in a list", call_server.ports_allowed("LocalPort: 8766,8768", 8766, 8768), True)
check("firewall: old rule lacks the media port", call_server.ports_allowed("LocalPort: 8766", 8768), False)
asyncio.run(hub_tests())
print("\nTudo certo." if not failures else f"\n{len(failures)} falha(s).")
sys.exit(1 if failures else 0)
