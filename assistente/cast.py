"""Sends what the Stremio tool plays to a TV or speaker on the home network ("cast").

Two kinds of receivers:
- DLNA / UPnP MediaRenderer (most smart TVs: Samsung, LG, Sony, Philips, TCL...): found with
  an SSDP M-SEARCH on the local network and driven over SOAP (AVTransport: SetAVTransportURI,
  Play, Pause, Stop). Standard library only.
- Chromecast / Google TV / Android TV with Cast: found over mDNS and driven with pychromecast,
  when that package is installed (optional; without it only DLNA works).

The TV fetches the video itself. When the hub (call_server.py) is on, it gets a signed link
to the hub's media port (media_link.py), which forwards to the Stremio server on 127.0.0.1:11470;
otherwise the raw home network address of 11470. What plays is <stremio folder>\\phone\\current.json.
Nothing is sent to a device unless the user asked to cast; discovery only lists devices.

The list of known devices and the choice by name are in devices.py (devices.json). The old
cast.json ("default"/"last") is read once by devices.migrate.

Safety for tests: with NYX_CAST_OFF=1 every real network call raises instead of running.
"""
import os
import re
import socket
import time
from urllib.parse import quote, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from xml.sax.saxutils import escape

SSDP = ("239.255.255.250", 1900)
RENDERER = "urn:schemas-upnp-org:device:MediaRenderer:1"
AVTRANSPORT = "urn:schemas-upnp-org:service:AVTransport:"
ESPERA_BUSCA = 3          # seconds listening for answers (SSDP and mDNS)
ESPERA_HTTP = 6

# OpenSubtitles codes (current.json) -> language tags the Cast receiver understands.
IDIOMA_BCP47 = {"pob": "pt-BR", "por": "pt", "eng": "en", "spa": "es", "fre": "fr",
                "fra": "fr", "ita": "it", "ger": "de", "deu": "de", "jpn": "ja"}


class CastError(RuntimeError):
    pass


def _bloqueado(abrir):
    if abrir is urlopen and os.environ.get("NYX_CAST_OFF") == "1":
        raise CastError("transmissão desligada neste processo (NYX_CAST_OFF=1)")


# ---------- DLNA: discovery ----------

def mensagem_busca(alvo=RENDERER, mx=2):
    return ("M-SEARCH * HTTP/1.1\r\n"
            f"HOST: {SSDP[0]}:{SSDP[1]}\r\n"
            'MAN: "ssdp:discover"\r\n'
            f"MX: {mx}\r\n"
            f"ST: {alvo}\r\n\r\n").encode()


def ler_resposta_ssdp(dados):
    """Headers of one SSDP answer (lower-case keys), or {} when it is not one."""
    try:
        texto = dados.decode("utf-8", "replace")
    except AttributeError:
        texto = str(dados)
    linhas = texto.split("\r\n") if "\r\n" in texto else texto.split("\n")
    if not linhas or not re.match(r"(?i)HTTP/1\.\d 200|NOTIFY", linhas[0]):
        return {}
    cabecalhos = {}
    for linha in linhas[1:]:
        if ":" in linha:
            chave, valor = linha.split(":", 1)
            cabecalhos[chave.strip().lower()] = valor.strip()
    return cabecalhos


def buscar_ssdp(ip_local=None, espera=ESPERA_BUSCA, criar_socket=None):
    """LOCATION URLs of the MediaRenderers that answer an M-SEARCH (no duplicates)."""
    if criar_socket is None:
        _bloqueado(urlopen)
        criar_socket = lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM,  # noqa: E731
                                             socket.IPPROTO_UDP)
    s = criar_socket()
    locais = []
    try:
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        if ip_local:              # leave on the home network adapter, not a VPN or Hyper-V one
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip_local))
            s.bind((ip_local, 0))
        s.settimeout(0.5)
        for _ in range(2):        # UDP may drop one
            s.sendto(mensagem_busca(), SSDP)
        fim = time.monotonic() + espera
        while time.monotonic() < fim:
            try:
                dados, _ = s.recvfrom(65507)
            except socket.timeout:
                continue
            local = ler_resposta_ssdp(dados).get("location")
            if local and local not in locais:
                locais.append(local)
    finally:
        s.close()
    return locais


def _sem_ns(tag):
    return tag.rsplit("}", 1)[-1]


def _filho(no, nome):
    for f in list(no):
        if _sem_ns(f.tag) == nome:
            return f
    return None


def _texto(no, nome):
    f = _filho(no, nome)
    return (f.text or "").strip() if f is not None else ""


def ler_descricao(xml, local):
    """Device description XML -> receiver dict, or None when it has no AVTransport."""
    raiz = ElementTree.fromstring(xml)
    base = _texto(raiz, "URLBase") or local
    for device in raiz.iter():
        if _sem_ns(device.tag) != "device":
            continue
        servicos = _filho(device, "serviceList")
        if servicos is None:
            continue
        for servico in list(servicos):
            tipo = _texto(servico, "serviceType")
            if tipo.startswith(AVTRANSPORT):
                return {"kind": "dlna", "location": local,
                        "id": _texto(device, "UDN") or local,
                        "name": _texto(device, "friendlyName") or urlsplit(local).hostname,
                        "model": " ".join(filter(None, [_texto(device, "manufacturer"),
                                                        _texto(device, "modelName")])),
                        "control": urljoin(base, _texto(servico, "controlURL")),
                        "service": tipo}
    return None


def descobrir_dlna(ip_local=None, espera=ESPERA_BUSCA, abrir=urlopen, criar_socket=None):
    _bloqueado(abrir)
    aparelhos = []
    for local in buscar_ssdp(ip_local, espera, criar_socket):
        try:
            with abrir(local, timeout=ESPERA_HTTP) as resposta:
                aparelho = ler_descricao(resposta.read(), local)
        except Exception:            # a device that does not answer is left out
            continue
        if aparelho and all(a["id"] != aparelho["id"] for a in aparelhos):
            aparelhos.append(aparelho)
    return aparelhos


# ---------- DLNA: playing ----------

def didl(titulo, url, tipo_mime, legenda=""):
    """DIDL-Lite metadata for SetAVTransportURI. The Samsung subtitle tag is ignored by others."""
    extra = (f'<sec:CaptionInfoEx sec:type="srt">{escape(legenda)}</sec:CaptionInfoEx>'
             if legenda else "")
    return ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/" '
            'xmlns:sec="http://www.sec.co.kr/">'
            '<item id="0" parentID="-1" restricted="1">'
            f"<dc:title>{escape(titulo or 'Stremio')}</dc:title>"
            "<upnp:class>object.item.videoItem.movie</upnp:class>"
            f'<res protocolInfo="http-get:*:{escape(tipo_mime)}:*">{escape(url)}</res>'
            f"{extra}</item></DIDL-Lite>")


def envelope(servico, acao, argumentos):
    corpo = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in argumentos)
    return ('<?xml version="1.0" encoding="utf-8"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
            f'<u:{acao} xmlns:u="{servico}">{corpo}</u:{acao}>'
            "</s:Body></s:Envelope>").encode("utf-8")


def soap(aparelho, acao, argumentos=(), abrir=urlopen):
    _bloqueado(abrir)
    servico = aparelho.get("service") or AVTRANSPORT + "1"
    pedido = Request(aparelho["control"], data=envelope(servico, acao, [("InstanceID", 0)]
                                                       + list(argumentos)),
                     headers={"Content-Type": 'text/xml; charset="utf-8"',
                              "SOAPACTION": f'"{servico}#{acao}"'}, method="POST")
    try:
        with abrir(pedido, timeout=ESPERA_HTTP) as resposta:
            return resposta.read()
    except Exception as erro:
        raise CastError(f"a TV recusou {acao}: {erro}") from erro


def tocar_dlna(aparelho, midia, abrir=urlopen):
    try:
        soap(aparelho, "Stop", abrir=abrir)          # some TVs refuse a new URI while playing
    except CastError:
        pass
    meta = didl(midia["titulo"], midia["video"], midia["mime"], midia.get("legenda", ""))
    soap(aparelho, "SetAVTransportURI", [("CurrentURI", midia["video"]),
                                         ("CurrentURIMetaData", meta)], abrir)
    soap(aparelho, "Play", [("Speed", 1)], abrir)


def controlar_dlna(aparelho, acao, abrir=urlopen):
    if acao == "pausar":
        soap(aparelho, "Pause", abrir=abrir)
    elif acao == "continuar":
        soap(aparelho, "Play", [("Speed", 1)], abrir)
    elif acao == "parar":
        soap(aparelho, "Stop", abrir=abrir)
    else:
        raise CastError("ação de transmissão desconhecida")


# ---------- Chromecast (optional pychromecast) ----------

def tem_chromecast():
    try:
        import pychromecast  # noqa: F401
        return True
    except ImportError:
        return False


def _parar_busca(navegador):
    try:
        navegador.stop_discovery()
    except AttributeError:
        import pychromecast
        pychromecast.discovery.stop_discovery(navegador)


def _conectar_chromecast(aparelho, espera=10):
    _bloqueado(urlopen)
    import pychromecast
    if aparelho.get("host"):              # address known from the last search: no discovery
        import uuid
        cast = pychromecast.get_chromecast_from_host(
            (aparelho["host"], int(aparelho.get("port") or 8009), uuid.UUID(aparelho["id"]),
             aparelho.get("model") or None, aparelho["name"]), tries=1, timeout=espera)
        cast.wait(timeout=espera)
        return cast
    casts, navegador = pychromecast.get_listed_chromecasts(friendly_names=[aparelho["name"]],
                                                           discovery_timeout=espera)
    _parar_busca(navegador)
    if not casts:
        raise CastError(f"não achei {aparelho['name']} na rede")
    cast = casts[0]
    cast.wait(timeout=espera)
    return cast


def tocar_chromecast(aparelho, midia, conectar=_conectar_chromecast):
    cast = conectar(aparelho)
    mc = cast.media_controller
    legenda = midia.get("legenda_vtt", "")
    opcoes = {"title": midia["titulo"], "stream_type": "BUFFERED"}
    if legenda:
        opcoes.update(subtitles=legenda, subtitles_lang=IDIOMA_BCP47.get(midia.get("legenda_idioma"), "pt-BR"),
                      subtitles_mime="text/vtt")
    # The Stremio server converts the video to HLS (h264/aac), which every Cast device plays.
    mc.play_media(midia["video_hls"], "application/x-mpegURL", **opcoes)
    mc.block_until_active(timeout=15)
    if legenda:
        try:
            mc.enable_subtitle(1)
        except Exception:
            pass


def controlar_chromecast(aparelho, acao, conectar=_conectar_chromecast):
    cast = conectar(aparelho)
    mc = cast.media_controller
    if acao == "pausar":
        mc.pause()
    elif acao == "continuar":
        mc.play()
    elif acao == "parar":
        mc.stop()
        cast.quit_app()
    else:
        raise CastError("ação de transmissão desconhecida")


# ---------- what to send ----------

def tipo_do_video(url, abrir=urlopen):
    """MIME type of the video, asked to the Stremio server on this PC (never to the TV)."""
    partes = urlsplit(url)
    if partes.port == 11470:
        local = urlunsplit((partes.scheme, f"127.0.0.1:{partes.port}", partes.path,
                            partes.query, ""))
        try:
            with abrir(Request(local, method="HEAD"), timeout=ESPERA_HTTP) as resposta:
                tipo = (resposta.headers.get("Content-Type") or "").split(";")[0].strip()
                if tipo.startswith("video/"):
                    return tipo
        except Exception:
            pass
    extensao = partes.path.rsplit(".", 1)[-1].lower() if "." in partes.path else ""
    return {"mkv": "video/x-matroska", "webm": "video/webm", "avi": "video/x-msvideo",
            "m3u8": "application/x-mpegURL"}.get(extensao, "video/mp4")


def link_hls(video):
    """Same video converted by the Stremio server to HLS h264/aac (Chromecast)."""
    import zlib
    partes = urlsplit(video)
    base = f"http://{partes.hostname}:11470"
    if partes.port != 11470:            # a direct link: convert through this PC's server
        return None
    return (f"{base}/hlsv2/nyx{zlib.crc32(video.encode()):08x}/master.m3u8"
            f"?mediaURL={quote(video, safe='')}"
            "&videoCodecs=h264&audioCodecs=aac&maxAudioChannels=2")


def midia_do_atual(atual, abrir=urlopen, links=None):
    """current.json of the phone page -> what the TV gets. links = signed links from
    media_link.links (through the hub); without them, the raw 11470 addresses."""
    video = atual.get("video")
    if not video:
        raise CastError("nada tocando")
    legenda = atual.get("legenda") or ""
    titulo = atual.get("titulo") or "Stremio"
    if atual.get("temporada") and atual.get("episodio"):
        titulo += f" T{atual['temporada']}E{atual['episodio']}"
    midia = {"titulo": titulo, "video": video, "mime": tipo_do_video(video, abrir),
             "video_hls": atual.get("video_hls") or link_hls(video) or video,
             "legenda": legenda,
             "legenda_vtt": legenda.replace("/subtitles.srt?", "/subtitles.vtt?") if legenda else "",
             "legenda_idioma": atual.get("legenda_idioma") or "", "protegido": False}
    if links:
        midia.update(video=links["video"] or video, video_hls=links["hls"] or midia["video_hls"],
                     legenda=links["subtitle_srt"] if legenda else "",
                     legenda_vtt=links["subtitle_vtt"] if legenda else "", protegido=True)
    return midia


def enviar(aparelho, midia, abrir=urlopen, conectar=None):
    if aparelho["kind"] == "dlna":
        tocar_dlna(aparelho, midia, abrir)
    elif aparelho["kind"] == "chromecast":
        tocar_chromecast(aparelho, midia, conectar or _conectar_chromecast)
    else:
        raise CastError("esse aparelho não recebe pela rede local")


def controlar(aparelho, acao, abrir=urlopen, conectar=None):
    if aparelho["kind"] == "dlna":
        controlar_dlna(aparelho, acao, abrir)
    elif aparelho["kind"] == "chromecast":
        controlar_chromecast(aparelho, acao, conectar or _conectar_chromecast)
    else:
        raise CastError("esse aparelho não recebe pela rede local")
    return aparelho["name"]
