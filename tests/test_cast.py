"""Tests casting to a TV (assistente/cast.py and the stremio tool's transmitir action).

Offline only: SSDP, device descriptions, SOAP calls and Chromecast are fakes. NYX_CAST_OFF=1
makes any real network call raise, so nothing ever reaches a TV on the network."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote

os.environ["NYX_CAST_OFF"] = "1"
TEMP = Path(tempfile.mkdtemp(prefix="nyx-cast-"))
os.environ["LOCALAPPDATA"] = str(TEMP)            # cast.json and stremio.json go here
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))
sys.stdout.reconfigure(encoding="utf-8")

import call_server  # noqa: E402
import cast  # noqa: E402
import devices  # noqa: E402
import media_link  # noqa: E402
import stremio  # noqa: E402

falhas = 0


def confere(nome, obtido, esperado):
    global falhas
    ok = obtido == esperado
    falhas += not ok
    print(("ok   " if ok else "FALHA"), nome, "" if ok else f"-> {obtido!r} (esperado {esperado!r})")


DESCRICAO = b"""<?xml version="1.0"?>
<root xmlns="urn:schemas-upnp-org:device-1-0">
 <device>
  <deviceType>urn:schemas-upnp-org:device:MediaRenderer:1</deviceType>
  <friendlyName>[TV] Samsung Sala</friendlyName>
  <manufacturer>Samsung Electronics</manufacturer>
  <modelName>UE55</modelName>
  <UDN>uuid:sala-1</UDN>
  <serviceList>
   <service><serviceType>urn:schemas-upnp-org:service:RenderingControl:1</serviceType>
    <controlURL>/rc</controlURL></service>
   <service><serviceType>urn:schemas-upnp-org:service:AVTransport:1</serviceType>
    <controlURL>/upnp/control/AVTransport1</controlURL></service>
  </serviceList>
 </device>
</root>"""

RESPOSTA_SSDP = (b"HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=1800\r\n"
                 b"LOCATION: http://192.168.0.50:9197/dmr\r\n"
                 b"ST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n")


class SocketFalso:
    """Answers the M-SEARCH twice (same TV) and records what was sent."""
    def __init__(self):
        self.enviados, self.fila = [], [RESPOSTA_SSDP, RESPOSTA_SSDP, b"lixo"]

    def setsockopt(self, *a):
        pass

    def bind(self, endereco):
        self.ligado = endereco

    def settimeout(self, t):
        pass

    def sendto(self, dados, destino):
        self.enviados.append((dados, destino))

    def recvfrom(self, n):
        if self.fila:
            return self.fila.pop(0), ("192.168.0.50", 1900)
        raise cast.socket.timeout()

    def close(self):
        pass


class RespostaFalsa:
    def __init__(self, corpo=b"", tipo=""):
        self.corpo, self.headers = corpo, {"Content-Type": tipo}

    def read(self):
        return self.corpo

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class AbrirFalso:
    """Stands for urlopen: records every request, never touches the network."""
    def __init__(self):
        self.pedidos = []

    def __call__(self, pedido, timeout=None):
        url = getattr(pedido, "full_url", pedido)
        self.pedidos.append(pedido)
        if url.endswith("/dmr"):
            return RespostaFalsa(DESCRICAO)
        if getattr(pedido, "method", "") == "HEAD":
            return RespostaFalsa(tipo="video/x-matroska")
        return RespostaFalsa(b"<ok/>")


def acoes(abrir):
    return [dict(p.header_items()).get("Soapaction", "").split("#")[-1].strip('"')
            for p in abrir.pedidos if getattr(p, "method", "") == "POST"]


# ---------- safety ----------
try:
    cast.soap({"control": "http://192.168.0.50/x"}, "Play")
    confere("NYX_CAST_OFF bloqueia a rede", "rodou", "bloqueou")
except cast.CastError:
    confere("NYX_CAST_OFF bloqueia a rede", "bloqueou", "bloqueou")
try:
    cast.buscar_ssdp("192.168.0.10", 0.1)
    confere("NYX_CAST_OFF bloqueia o SSDP", "rodou", "bloqueou")
except cast.CastError:
    confere("NYX_CAST_OFF bloqueia o SSDP", "bloqueou", "bloqueou")

# ---------- discovery ----------
sock = SocketFalso()
locais = cast.buscar_ssdp("192.168.0.10", 0.3, lambda: sock)
confere("SSDP sem repetidos", locais, ["http://192.168.0.50:9197/dmr"])
confere("M-SEARCH para o multicast", sock.enviados[0][1], cast.SSDP)
confere("M-SEARCH pede MediaRenderer", b"MediaRenderer:1" in sock.enviados[0][0], True)
confere("socket na placa da rede de casa", sock.ligado, ("192.168.0.10", 0))

tv = cast.ler_descricao(DESCRICAO, "http://192.168.0.50:9197/dmr")
confere("nome da TV", tv["name"], "[TV] Samsung Sala")
confere("controle absoluto", tv["control"], "http://192.168.0.50:9197/upnp/control/AVTransport1")
confere("serviço", tv["service"], "urn:schemas-upnp-org:service:AVTransport:1")
confere("guarda o endereço da descrição", tv["location"], "http://192.168.0.50:9197/dmr")
confere("sem AVTransport = não é TV", cast.ler_descricao(
    b'<root xmlns="urn:schemas-upnp-org:device-1-0"><device><friendlyName>x</friendlyName>'
    b"<serviceList/></device></root>", "http://h/"), None)

abrir = AbrirFalso()
achados = cast.descobrir_dlna("192.168.0.10", 0.3, abrir, lambda: SocketFalso())
confere("descobrir_dlna", [a["name"] for a in achados], ["[TV] Samsung Sala"])

quarto = {"kind": "chromecast", "id": "cc-1", "name": "Quarto", "model": "Chromecast",
          "host": "192.168.0.60", "port": 8009}

# ---------- media ----------
atual = {"titulo": "Moon Knight", "temporada": 1, "episodio": 2,
         "video": "http://192.168.0.10:11470/abc123/1",
         "legenda": "http://192.168.0.10:11470/subtitles.srt?from=https%3A%2F%2Fsub%2Fa.srt",
         "legenda_idioma": "pob"}
abrir = AbrirFalso()
midia = cast.midia_do_atual(atual, abrir)
confere("título com episódio", midia["titulo"], "Moon Knight T1E2")
confere("tipo pedido ao servidor do PC (127.0.0.1)", abrir.pedidos[0].full_url,
        "http://127.0.0.1:11470/abc123/1")
confere("tipo do vídeo", midia["mime"], "video/x-matroska")
confere("HLS para Chromecast", midia["video_hls"].startswith("http://192.168.0.10:11470/hlsv2/nyx"), True)
confere("HLS leva o vídeo", unquote(midia["video_hls"].split("mediaURL=")[1].split("&")[0]),
        atual["video"])
confere("legenda VTT", midia["legenda_vtt"].startswith("http://192.168.0.10:11470/subtitles.vtt?"), True)
chave = media_link.key_from_token("t" * 43)
assinada = cast.midia_do_atual(atual, AbrirFalso(),
                               media_link.links(chave, atual, "http://192.168.0.10:8767"))
confere("com o hub: vídeo pelo link assinado",
        (assinada["protegido"], assinada["video"].startswith("http://192.168.0.10:8767/m/")), (True, True))
confere("com o hub: nada do 11470 vai para a TV", any(":11470" in str(assinada[k]).split("?")[0]
        for k in ("video", "video_hls", "legenda", "legenda_vtt")), False)
confere("com o hub: o link assinado abre", media_link.check(
    chave, assinada["video"].split(":8767", 1)[1]), "/abc123/1")
confere("tipo por extensão", cast.tipo_do_video("https://cdn/x/filme.mkv", AbrirFalso()),
        "video/x-matroska")
try:
    cast.midia_do_atual({})
    confere("nada tocando", "passou", "erro")
except cast.CastError:
    confere("nada tocando", "erro", "erro")

meta = cast.didl('A & B <1>', "http://192.168.0.10:11470/a?b=1&c=2", "video/mp4", "http://s/x.srt")
confere("DIDL escapa o título", "A &amp; B &lt;1&gt;" in meta, True)
confere("DIDL escapa a URL", "b=1&amp;c=2" in meta, True)
corpo = cast.envelope("urn:schemas-upnp-org:service:AVTransport:1", "SetAVTransportURI",
                      [("InstanceID", 0), ("CurrentURIMetaData", meta)]).decode()
confere("DIDL vai escapado de novo no SOAP", "&lt;DIDL-Lite" in corpo, True)

# ---------- sending (fakes) ----------
abrir = AbrirFalso()
cast.enviar(tv, midia, abrir)
confere("sequência DLNA", acoes(abrir), ["Stop", "SetAVTransportURI", "Play"])
confere("vai para o controle da TV", {p.full_url for p in abrir.pedidos}, {tv["control"]})
abrir = AbrirFalso()
confere("pausar", (cast.controlar(tv, "pausar", abrir), acoes(abrir)), ("[TV] Samsung Sala", ["Pause"]))
abrir = AbrirFalso()
cast.controlar(tv, "parar", abrir)
confere("parar", acoes(abrir), ["Stop"])
try:
    cast.enviar({"kind": "browser", "id": "phone-1", "name": "Celular"}, midia, AbrirFalso())
    confere("celular não vai por DLNA", "foi", "recusou")
except cast.CastError:
    confere("celular não vai por DLNA", "recusou", "recusou")


class Midia:
    def __init__(self):
        self.chamadas = []

    def __getattr__(self, nome):
        return lambda *a, **k: self.chamadas.append((nome, a, k))


class CastFalso:
    def __init__(self):
        self.media_controller = Midia()

    def quit_app(self):
        self.media_controller.chamadas.append(("quit_app", (), {}))


cc = CastFalso()
cast.tocar_chromecast(quarto, midia, lambda a: cc)
nome, args, opcoes = cc.media_controller.chamadas[0]
confere("Chromecast recebe o HLS", (nome, args[0], args[1]),
        ("play_media", midia["video_hls"], "application/x-mpegURL"))
confere("Chromecast com legenda", opcoes.get("subtitles_mime"), "text/vtt")
confere("Chromecast liga a legenda", [c[0] for c in cc.media_controller.chamadas][-1], "enable_subtitle")

# ---------- the stremio tool ----------
raiz = TEMP / "stremio"
(raiz / "phone").mkdir(parents=True)
stremio.CONFIG.parent.mkdir(parents=True, exist_ok=True)
stremio.CONFIG.write_text(json.dumps({"folder": str(raiz)}), encoding="utf-8")
enviados, ao_hub, ligados = [], [], {"uuid:sala-1", "cc-1", "phone-joao"}
stremio.escutando = lambda porta, host="127.0.0.1": porta == stremio.PORTA_STREAM
stremio.ip_da_rede_local = lambda: "192.168.0.10"
devices.search = lambda ip=None, seconds=0: [dict(tv), dict(quarto)]
devices.probe = lambda item, phones=(), opener=None, connect=None: item["id"] in ligados
cast.enviar = lambda aparelho, midia_, abrir=None, conectar=None: enviados.append((aparelho["id"], midia_))
cast.tipo_do_video = lambda url, abrir=None: "video/mp4"
hub = {"nyx": "call", "lan": ["192.168.0.10"]}
call_server.server_status = lambda: hub
call_server.media_firewall_ready = lambda: True
call_server.load_token = lambda: "t" * 43


def hub_falso(nome, dados=None):
    if nome == "receivers":
        return {"online": [i for i in ligados if i.startswith("phone-")]}
    if nome == "send":
        ao_hub.append(dados)
        return {"ok": dados["id"] in ligados} if dados["id"] in ligados else {"ok": False, "offline": True}
    return {}


call_server.cast_request = hub_falso
s = stremio.Stremio()


async def sem_pc():
    raise RuntimeError("sem Stremio aberto no teste")
s._conectar = sem_pc

saida = asyncio.run(s.transmitir("televisão"))
confere("nada tocando: não manda", (enviados, "nada tocando" in saida), ([], True))
stremio.arquivo_atual(raiz).write_text(json.dumps(atual), encoding="utf-8")
saida = asyncio.run(s.transmitir("tv"))
confere("lista vazia: procura e acha duas TVs", len(devices.load()["devices"]), 2)
confere("duas TVs ligadas sem nome: pergunta", (enviados, "Em qual?" in saida), ([], True))
saida = asyncio.run(s.transmitir("TV da sala"))
confere("transmite na escolhida", ([e[0] for e in enviados], saida.startswith("PARA FALAR: Pronto, mandei para")),
        (["uuid:sala-1"], True))
confere("TV recebe link assinado do hub", enviados[0][1]["video"].startswith(f"http://192.168.0.10:{call_server.MEDIA_PORT}/m/"), True)
confere("lembra o último aparelho", devices.load()["last"], "uuid:sala-1")
ligados.discard("cc-1")
enviados.clear()
saida = asyncio.run(s.transmitir("tv"))
confere("só uma TV ligada: vai nela", [e[0] for e in enviados], ["uuid:sala-1"])
ligados.discard("uuid:sala-1")
enviados.clear()
saida = asyncio.run(s.transmitir("TV da sala"))
confere("TV desligada: avisa e não manda", (enviados, "não respondeu" in saida, "procure novos dispositivos" in saida),
        ([], True, True))
hub["lan"] = []
ligados.add("uuid:sala-1")
saida = asyncio.run(s.transmitir("TV da sala"))
confere("sem o hub: link cru do 11470", enviados[-1][1]["video"], atual["video"])
hub["lan"] = ["192.168.0.10"]

dados = devices.load()
joao = devices.add_phone(dados, "Celular do João")
dados["devices"][-1]["id"] = "phone-joao"
devices.save(dados)
saida = asyncio.run(s.transmitir("celular do João"))
confere("celular pelo hub", (ao_hub[-1]["id"], ao_hub[-1]["message"]["type"]), ("phone-joao", "play"))
confere("celular recebe links relativos assinados", ao_hub[-1]["message"]["video"].startswith("/m/"), True)
confere("celular: fala pronto", "mandei para Celular do João" in saida, True)
ligados.discard("phone-joao")
saida = asyncio.run(s.transmitir("celular do João"))
confere("celular com a página fechada: pede para abrir", "Abra a página da Nyx no celular" in saida, True)
saida = asyncio.run(s.transmitir("geladeira"))
confere("nome desconhecido: diz quais conhece", ("Não achei geladeira" in saida, "procure novos dispositivos" in saida),
        (True, True))
confere("ação no esquema", "transmitir" in stremio.ESQUEMA["properties"]["acao"]["enum"], True)

print("\nTudo certo." if not falhas else f"\n{falhas} falha(s).")
sys.exit(1 if falhas else 0)
