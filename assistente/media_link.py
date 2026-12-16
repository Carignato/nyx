"""Signed, short-lived links to the Stremio streaming server (port 11470) for cast devices.

The Stremio server on 11470 has no authentication. Instead of handing its raw address to a TV
or phone, the Nyx hands out links to the hub (call_server.py), which checks the signature and
forwards the request to 127.0.0.1:11470 (Range included):

    /m/<expires>/<scope>/<signature>/<path on 11470>?<query>

- expires: Unix time; links last TTL seconds (6 hours, enough for a long film).
- scope: base64url of what the link may reach on 11470. A scope ending in "/" is a folder
  (an HLS conversion: master playlist, variants and segments); any other scope must match
  path and query exactly (one video or one subtitle).
- signature: HMAC-SHA256 over expires and scope, with a key derived from the hub's pairing
  token. "Gerar link novo" in the panel (call_server.revoke) changes the token, so every link
  stops working at once.

Chromecast, DLNA TVs and VLC keep no cookie and send no header, so the link itself is the key.
It reaches only the one video or subtitle it was made for, and only until it expires.
Standard library only; tested offline in tests/test_devices.py.
"""
import base64
import hashlib
import hmac
import re
import time
import zlib
from urllib.parse import parse_qs, quote, urlsplit

TTL = 6 * 3600
SKEW = 120                          # clock tolerance, seconds
STREAM_PORT = 11470
HLS_SCOPE = re.compile(r"^/hlsv2/nyx([0-9a-f]{8})/$")
PATH = re.compile(r"^/m/(\d{1,12})/([A-Za-z0-9_-]{1,2048})/([0-9a-f]{32})(/.*)$", re.DOTALL)


def key_from_token(token):
    """Key for media links; a different purpose than the pairing token itself."""
    return hmac.new(token.encode(), b"nyx cast media links v1", hashlib.sha256).digest()


def device_key(token, device_id):
    """Secret of one paired phone page. Not stored: the hub derives it again to check."""
    return hmac.new(token.encode(), b"nyx cast device v1\n" + device_id.encode(),
                    hashlib.sha256).hexdigest()


def _b64(text):
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)).decode()


def signature(key, expires, scope):
    return hmac.new(key, f"{expires}\n{scope}".encode(), hashlib.sha256).hexdigest()[:32]


def scope_of(target):
    """HLS conversions are signed as a folder (their playlists name other files in it)."""
    path = urlsplit(target).path
    found = re.match(r"^(/hlsv2/nyx[0-9a-f]{8}/)", path)
    return found.group(1) if found else target


def sign(key, target, now=None, ttl=TTL):
    """Path of the signed link for target (path and query on 11470)."""
    if not target.startswith("/"):
        raise ValueError("target must be a path on the streaming server")
    expires = int((now if now is not None else time.time()) + ttl)
    scope = scope_of(target)
    return f"/m/{expires}/{_b64(scope)}/{signature(key, expires, scope)}{target}"


def check(key, raw_path, now=None):
    """The path and query to ask 11470 for, or None when the link is not valid now.
    raw_path is the request path as sent (still percent-encoded), with its query."""
    found = PATH.match(raw_path or "")
    if not found:
        return None
    expires, encoded, given, target = found.groups()
    now = now if now is not None else time.time()
    try:
        scope = _unb64(encoded)
    except (ValueError, UnicodeDecodeError):
        return None
    if not hmac.compare_digest(given, signature(key, int(expires), scope)):
        return None
    if int(expires) < now or int(expires) > now + TTL + SKEW:
        return None
    path = urlsplit(target).path
    if ".." in path.split("/") or "\\" in target:
        return None
    if scope.endswith("/"):
        if not path.startswith(scope):
            return None
        hls = HLS_SCOPE.match(scope)
        if hls:
            # The conversion fetches mediaURL itself: it must be the video this id was made for.
            for media in parse_qs(urlsplit(target).query).get("mediaURL", []):
                if f"{zlib.crc32(media.encode()):08x}" != hls.group(1):
                    return None
        return target
    return target if target == scope else None


# ---------- what one title needs (from current.json of the Stremio tool) ----------

def local_target(url):
    """Path and query on 11470 for a link to the Stremio server (any host), else None."""
    parts = urlsplit(url or "")
    if parts.port != STREAM_PORT or parts.scheme != "http":
        return None
    return parts.path + (f"?{parts.query}" if parts.query else "")


def hls_target(video):
    """Same video converted by the Stremio server to HLS h264/aac (Chromecast, iPhone,
    browsers that cannot play the original). The server fetches the original over loopback."""
    inside = local_target(video)
    source = f"http://127.0.0.1:{STREAM_PORT}{inside}" if inside else video
    return (f"/hlsv2/nyx{zlib.crc32(source.encode()):08x}/master.m3u8"
            f"?mediaURL={quote(source, safe='')}"
            "&videoCodecs=h264&audioCodecs=aac&maxAudioChannels=2")


def links(key, current, base="", now=None):
    """Signed links for what plays now. base = "http://<ip>:<media port>" for TVs and VLC,
    "" for the phone page (same origin). Direct links that are not on 11470 stay as they are
    (they are on the internet, not on this PC)."""
    video = current.get("video") or ""
    found = {"video": video, "hls": "", "subtitle_srt": "", "subtitle_vtt": ""}
    inside = local_target(video)
    if inside:
        found["video"] = base + sign(key, inside, now)
    found["hls"] = base + sign(key, hls_target(video), now) if video else ""
    srt = local_target(current.get("legenda") or "")
    if srt:
        found["subtitle_srt"] = base + sign(key, srt, now)
        found["subtitle_vtt"] = base + sign(key, srt.replace("/subtitles.srt?", "/subtitles.vtt?"), now)
    return found


def rewrite_playlist(text, prefix):
    """HLS playlists from 11470 may name files by absolute path or address: keep them under
    the signed folder. Relative names already resolve under it."""
    lines = []
    for line in text.splitlines():
        if line and not line.startswith("#"):
            line = re.sub(r"^https?://[^/]+:%d(?=/)" % STREAM_PORT, "", line)
            if line.startswith("/") and not line.startswith(prefix + "/"):
                line = prefix + line
        lines.append(line)
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")
