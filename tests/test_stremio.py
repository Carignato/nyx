"""Tests the Stremio tool. With no argument: offline (decoding and filtering of sources).
"live" searches "The Hunger Games" in the open Stremio and lists sources: never plays
anything, and puts the page back where it was."""
import asyncio
import base64
import json
import sys
import zlib
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))
sys.stdout.reconfigure(encoding="utf-8")

import stremio  # noqa: E402


def href(stream):
    dado = base64.b64encode(zlib.compress(json.dumps(stream).encode())).decode()
    return "#/player/" + quote(dado, safe="") + "/https%3A%2F%2Ftorrentio/series/tt1/tt1%3A1%3A2"


DUAL = {"infoHash": "2448073ac35654f3c77fb59f6e6d9ad6b348ed7b", "fileIdx": 1,
        "name": "Torrentio\n1080p",
        "description": "Moon.Knight.S01E02.1080p.WEB-DL.DUAL\n👤 5 💾 2.5 GB ⚙️ Comando\n"
                       "Dual Audio / 🇬🇧 / 🇵🇹",
        "behaviorHints": {"filename": "Moon.Knight.S01E02.1080p.WEB-DL.DUAL.mkv"}}
HEVC = {"infoHash": "0c5c", "fileIdx": 1, "name": "Torrentio\n4k",
        "description": "Moon.Knight.2022.S01.2160p.10bit.DSNP.DDP5.1.HEVC.x265-Vyndros\n"
                       "👤 31 💾 2.29 GB ⚙️ ThePirateBay"}
X264 = {"infoHash": "d647", "fileIdx": 1, "name": "Torrentio\n720p",
        "description": "Moon Knight 2022 S01E02 720p WEBRip x264-GalaxyTV\n👤 12 💾 600 MB ⚙️ TGx\n"
                       "🇬🇧"}
MORTA = {"infoHash": "dead", "fileIdx": 0, "name": "Torrentio\n1080p",
         "description": "Moon.Knight.S01E02.1080p.x264.DUBLADO\n👤 0 💾 2 GB ⚙️ X"}


def offline():
    falhas = 0

    def confere(nome, obtido, esperado):
        nonlocal falhas
        ok = obtido == esperado
        falhas += not ok
        print(("ok   " if ok else "FALHA"), nome, "" if ok else f"-> {obtido!r} (esperado {esperado!r})")

    s = stremio.decodificar_fonte(href(DUAL))
    confere("decodifica o link", s["infoHash"], DUAL["infoHash"])
    confere("link sem player", stremio.decodificar_fonte("#/detail/movie/tt1"), None)
    fontes = [stremio.resumir_fonte(stremio.decodificar_fonte(href(x)), i)
              for i, x in enumerate([DUAL, HEVC, X264, MORTA])]
    d, h, x, m = fontes
    confere("seeds", (d["seeds"], h["seeds"], x["seeds"], m["seeds"]), (5, 31, 12, 0))
    confere("qualidade", d["qualidade"], "1080p")
    confere("tamanho", d["tamanho"], "2.5 GB")
    confere("site", d["site"], "Comando")
    confere("codec", (d["codec"], h["codec"], x["codec"]), ("?", "x265", "x264"))
    confere("áudio PT pela bandeira", d["portugues"], True)
    confere("bandeira só inglesa", x["portugues"], False)
    confere("áudio PT pelo texto", m["portugues"], True)
    boas, outras = stremio.filtrar(fontes, "dublado", navegador=True)
    confere("dublado no navegador", [f["indice"] for f in boas], [0])
    boas, _ = stremio.filtrar(fontes, "original", navegador=True)
    confere("original no navegador tira x265 e sem seeds", [f["indice"] for f in boas], [2, 0])
    boas, _ = stremio.filtrar(fontes, "original", navegador=False)
    confere("no app x264 vem antes", [f["indice"] for f in boas][0], 2)
    confere("tamanho em GB", (stremio._gigabytes("600 MB"), stremio._gigabytes("38.24 GB")),
            (0.6, 38.24))
    redes = [{"alias": "Tailscale", "description": "Tailscale Tunnel", "ip": "100.103.1.2", "metric": 5},
             {"alias": "vEthernet (WSL)", "description": "Hyper-V Virtual Ethernet", "ip": "172.20.0.1", "metric": 5},
             {"alias": "Wi-Fi", "description": "Intel Wi-Fi", "ip": "192.168.0.20", "metric": 35},
             {"alias": "Ethernet", "description": "Realtek PCIe GbE", "ip": "192.168.15.3", "metric": 25}]
    confere("IP local ignora Tailscale e WSL, menor métrica", stremio.escolher_ip(redes), "192.168.15.3")
    confere("sem rede local", stremio.escolher_ip(redes[:2]), None)
    confere("IP da Tailscale não vale", stremio.ip_local_valido("100.103.40.19"), False)
    confere("frase", stremio.frase_fonte(d).startswith("0: 1080p, 5 seeds"), True)

    class Resposta:
        def __init__(self, dados):
            self.dados = json.dumps(dados).encode()

        def read(self, *a):
            return self.dados

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    lista = {"subtitles": [{"lang": "eng", "url": "e"}, {"lang": "por", "url": "p"},
                           {"lang": "pob", "url": "b"}]}
    abrir = lambda *a, **k: Resposta(lista)  # noqa: E731
    confere("legenda pt prefere pt-BR",
            stremio.legendas_disponiveis("movie", "tt1", "português", abrir), ("pob", "b"))
    confere("legenda inexistente",
            stremio.legendas_disponiveis("movie", "tt1", "japonês", abrir), (None, None))
    meta = {"meta": {"name": "Moon Knight", "poster": "p.jpg", "videos": [
        {"season": 1, "episode": 1, "name": "The Goldfish Problem"},
        {"season": 1, "episode": 2, "name": "Summon the Suit"}]}}
    abrir = lambda *a, **k: Resposta(meta)  # noqa: E731
    d = stremio.metadados("series", "tt10234724", "tt10234724:1:2", abrir)
    confere("série com nome do episódio", (d["serie"], d["temporada"], d["episodio"],
            d["nome_episodio"], d["poster_url"]), ("Moon Knight", 1, 2, "Summon the Suit", "p.jpg"))
    d = stremio.metadados("movie", "tt1392170", "tt1392170", lambda *a, **k: Resposta(
        {"meta": {"name": "The Hunger Games"}}))
    confere("filme", (d["tipo"], d["filme"]), ("movie", "The Hunger Games"))

    # Every installed addon, with fake answers (no network).
    perfil = [
        {"transportUrl": "https://torrentio.example/cfg/manifest.json",
         "manifest": {"name": "Torrentio", "types": ["movie", "series"],
                      "resources": [{"name": "stream", "types": ["movie", "series"],
                                     "idPrefixes": ["tt", "kitsu"]}]}},
        {"transportUrl": "https://debrid.example/key123/manifest.json",
         "manifest": {"name": "Comet | RD", "types": ["movie"], "resources": ["stream"],
                      "idPrefixes": ["tt"]}},
        {"transportUrl": "https://lento.example/manifest.json",
         "manifest": {"name": "Lento", "types": ["movie"], "resources": ["stream"]}},
        {"transportUrl": "https://so-series.example/manifest.json",
         "manifest": {"name": "SoSeries", "types": ["series"], "resources": ["stream"]}},
        {"transportUrl": "https://subs.example/manifest.json",
         "manifest": {"name": "Legendas BR", "types": ["movie"], "resources": ["subtitles"]}},
        {"transportUrl": "https://busca.example/manifest.json",
         "manifest": {"name": "Catálogo", "types": ["movie"], "resources": ["catalog"],
                      "catalogs": [{"type": "movie", "id": "x", "extra": [{"name": "search"}]}]}},
        {"transportUrl": "https://opensubtitles.example/stremio/v1",
         "manifest": {"name": "Antigo", "resources": ["subtitles"]}},
    ]
    addons = stremio.addons_do_perfil(perfil)
    confere("addons lidos (protocolo antigo fica de fora)", [a["nome"] for a in addons],
            ["Torrentio", "Comet | RD", "Lento", "SoSeries", "Legendas BR", "Catálogo"])
    confere("catálogo com busca", [a["nome"] for a in addons if a["busca"]], ["Catálogo"])
    confere("stream de filme tt", [a["nome"] for a in addons
                                   if stremio.suporta(a, "stream", "movie", "tt1")],
            ["Torrentio", "Comet | RD", "Lento"])
    pedidos = []

    def abrir_addon(pedido, timeout=0, context=None):
        url = pedido.full_url
        pedidos.append(url)
        if "lento" in url:
            raise TimeoutError("demorou")
        if "torrentio" in url:
            return Resposta({"streams": [MORTA, X264, DUAL]})
        if "debrid" in url:
            return Resposta({"streams": [
                {"name": "[RD+] Comet 1080p", "url": "https://rd.example/v.mkv",
                 "description": "Movie.2012.1080p.x264.DUAL\n💾 3.1 GB"},
                {"name": "Netflix", "externalUrl": "https://netflix.example"}]})
        return Resposta({"subtitles": [{"lang": "pob", "url": "https://subs.example/1.srt"}]})

    achados, sem_resposta = stremio.consultar_addons(addons, "stream", "movie", "tt1", abrir_addon)
    confere("addon lento fica de fora", (sorted(achados), [n for n, _ in sem_resposta]),
            (["Comet | RD", "Torrentio"], ["Lento"]))
    confere("série não pergunta a addon só de filme",
            any("so-series" in u for u in pedidos), False)
    pagina = [(href(X264), X264, "Torrentio")]
    fontes = stremio.juntar_fontes(pagina, achados)
    confere("página + addons sem repetir", len(fontes), 5)
    confere("da página tem link para tocar no PC",
            [bool(f["href"]) for f in fontes][:2], [True, False])
    boas, outras = stremio.filtrar(fontes, "qualquer", navegador=True)
    confere("ordem: debrid, depois torrents com seeds",
            [(f["addon"], f["direto"]) for f in boas],
            [("Comet | RD", True), ("Torrentio", False), ("Torrentio", False)])
    confere("externo e sem seeds ficam de fora", sorted(f["nome"][:12] for f in outras),
            sorted([fontes[1]["nome"][:12], fontes[4]["nome"][:12]]))
    confere("frase diz o addon", "addon Comet | RD" in stremio.frase_fonte(boas[0]), True)
    direto_comum = dict(boas[0], debrid=False)
    torrent = boas[1]
    confere("link direto comum vai depois dos torrents",
            [f["addon"] for f in stremio.filtrar([direto_comum, torrent], "qualquer")[0]],
            ["Torrentio", "Comet | RD"])
    confere("seeds em outro formato",
            stremio.resumir_fonte({"name": "X", "description": "Seeders: 12 | 1.4 GB"})["seeds"], 12)
    base = "http://192.168.0.5:11470"
    confere("celular: torrent pelo servidor", stremio.video_do_celular(torrent, base),
            f"{base}/{torrent['infoHash']}/{torrent['fileIdx']}")
    confere("celular: link direto como está", stremio.video_do_celular(boas[0], base),
            "https://rd.example/v.mkv")
    confere("celular: link local vira o IP da rede",
            stremio.video_do_celular({"url": "http://127.0.0.1:11470/local/x.mkv"}, base),
            "http://192.168.0.5:11470/local/x.mkv")
    confere("legenda dos addons instalados",
            stremio.legendas_disponiveis("movie", "tt1", "pt", abrir_addon, addons),
            ("pob", "https://subs.example/1.srt"))

    # "assistir" with a fake page: first source has no peers, the second plays.
    class Falsa(stremio.Stremio):
        def __init__(self, resultados):
            super().__init__()
            self._resultados, self.tentadas, self.sincronizado, self.legendas = resultados, [], [], []

        async def buscar(self, texto, forcar=False):
            self.consulta, self.resultados = texto, list(self._resultados)
            return "Resultados"

        async def abrir_titulo(self, video_id, tipo, temporada=None, episodio=None, forcar=False):
            self.video = (tipo, video_id, f"{video_id}:{temporada}:{episodio}")
            return "Aberto. Agora use fontes."

        async def _ler_fontes(self):
            return [dict(f, href="#/player/x") for f in fontes]

        async def _tocar_e_conferir(self, fonte, segundos=35):
            self.tentadas.append(fonte["indice"])
            return (len(self.tentadas) > 1, "sem peers")

        async def legenda(self, idioma):
            self.legendas.append(idioma)
            return "Legenda English escolhida."

        async def _preparar_celular(self, fonte, titulo, legenda, abrir_qr):
            self.sincronizado.append((fonte["indice"], legenda, abrir_qr))
            return {}

    f = Falsa([("Moon Knight", "series", "tt10234724"), ("Moon Knight Extra", "series", "tt9")])
    saida = asyncio.run(f.assistir("Moon Knight", "series", 1, 1, "original", "en"))
    confere("assistir toca direto", saida.startswith(
        "PARA FALAR: Pronto, tocando Moon Knight, temporada 1, episódio 1, com legenda em inglês."),
        True)
    falar = saida.split("SÓ SE PEDIREM", 1)[0]
    confere("fala sem detalhes técnicos",
            [x for x in ("1080p", "seeds", "addon", "Torrentio", "x26", "GB") if x in falar], [])
    confere("detalhes só se pedirem", "SÓ SE PEDIREM" in saida and "seeds" in saida, True)
    confere("tenta a próxima fonte", len(f.tentadas), 2)
    confere("põe a legenda", f.legendas, ["en"])
    confere("sincroniza o celular sem QR", [x[2] for x in f.sincronizado], [False])
    f = Falsa([("Moon Knight", "series", "tt1"), ("Moon Knight", "series", "tt2")])
    f._tocar_e_conferir = lambda fonte, segundos=35: _falha(f, fonte)
    saida = asyncio.run(f.assistir("Moon Knight", "series", 1, 1, "qualquer", ""))
    confere("desiste depois de 3", (len(f.tentadas), saida.startswith(
        "PARA FALAR: Não consegui uma fonte que funcione agora para Moon Knight.")), (3, True))
    confere("sem tocar, não sincroniza", f.sincronizado, [])
    f = Falsa([("Dune Part Two", "movie", "tt1"), ("Dune", "movie", "tt2")])
    saida = asyncio.run(f.assistir("Dun", "movie"))
    confere("parecidos: pergunta", saida.startswith("Achei títulos parecidos"), True)
    confere("série sem episódio", asyncio.run(f.assistir("X", "series")),
            "Falta a temporada e o episódio.")
    confere("sem legenda", (stremio._sem_legenda("nenhuma"), stremio._sem_legenda("pt")),
            (True, False))
    print("\n" + ("Tudo certo." if not falhas else f"{falhas} falha(s)."))
    return falhas


async def _falha(falsa, fonte):
    falsa.tentadas.append(fonte["indice"])
    return False, "erro ao decodificar"


async def ao_vivo():
    s = stremio.Stremio()
    print(await s.status())
    pagina = await s._conectar()
    antes = pagina.url
    if "#/player" in antes:
        print("Tem vídeo aberto: não mexo.")
        return
    try:
        print(await s.buscar("The Hunger Games"))
        print(await s.abrir_titulo("tt1392170", "movie"))
        print(await s.listar_fontes("dublado", "pt"))
        print(await s.listar_fontes("original", ""))
    finally:
        await pagina.evaluate("h => { location.hash = h; }", antes.split("#", 1)[1])
        print("Página devolvida para", antes.split("#", 1)[1][:60])
        await s.desligar()


if __name__ == "__main__":
    if "live" in sys.argv[1:]:
        asyncio.run(ao_vivo())
    else:
        sys.exit(1 if offline() else 0)
