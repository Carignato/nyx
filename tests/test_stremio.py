"""Tests the Stremio tool. With no argument: offline (decoding and filtering of sources, the
working folder in a temporary place, the setup helpers and the phone page on a test port).
"links" checks the public addon manifests and the official installer link (network).
"live" searches "The Hunger Games" in the open Stremio and lists sources: never plays
anything, and puts the page back where it was."""
import asyncio
import base64
import json
import sys
import subprocess
import tempfile
import zlib
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))
sys.stdout.reconfigure(encoding="utf-8")

import stremio  # noqa: E402
import stremio_setup  # noqa: E402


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
    listada = stremio.lista_de_fontes(fontes)
    confere("lista na ordem do Stremio, sem cortar",
            [listada.find(f"{i}: ") for i in range(4)] == sorted(listada.find(f"{i}: ") for i in range(4))
            and all(f"{i}: " in listada for i in range(4)), True)
    confere("sem escolha automática", [n for n in ("filtrar", "TENTATIVAS", "DEBRID", "_grupo")
                                       if hasattr(stremio, n)], [])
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
    confere("ordem: página e depois addons, sem reordenar", [f["indice"] for f in fontes],
            [1, 2, 3, 4, 5])
    confere("frase diz o addon", "addon Torrentio" in stremio.frase_fonte(fontes[0]), True)
    boas = [next(f for f in fontes if f["direto"])]
    torrent = next(f for f in fontes if f["infoHash"])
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
            self.mostradas = 0

        async def buscar(self, texto, forcar=False):
            self.consulta, self.resultados = texto, list(self._resultados)
            return "Resultados"

        async def abrir_titulo(self, video_id, tipo, temporada=None, episodio=None, forcar=False):
            self.video = (tipo, video_id, f"{video_id}:{temporada}:{episodio}")
            return "Aberto. Agora use fontes."

        async def mostrar(self):
            self.mostradas += 1

        async def trocar_audio(self, pedido, tentativas=5):
            self.faixa_pedida = getattr(self, "faixa_pedida", []) + [pedido]
            return "ok", "O áudio está em inglês."

        async def _ler_fontes(self):
            return [dict(f, href="#/player/x") for f in fontes]

        async def _tocar_e_conferir(self, fonte, segundos=35):
            self.tentadas.append(fonte["indice"])
            return (len(self.tentadas) > 1, "sem peers")

        async def legenda(self, idioma):
            self.legendas.append(idioma)
            return "Legenda English escolhida."

        async def _preparar_celular(self, fonte, titulo, legenda):
            self.sincronizado.append((fonte["indice"], legenda, False))
            return {}

    f = Falsa([("Moon Knight", "series", "tt10234724"), ("Moon Knight Extra", "series", "tt9")])
    saida = asyncio.run(f.assistir("Moon Knight", "series", 1, 1, "en"))
    confere("assistir abre e pede a escolha", saida.startswith(
        "PARA FALAR: Abri Moon Knight, temporada 1, episódio 1. Escolha a fonte"), True)
    confere("assistir não toca nada", (f.tentadas, f.mostradas, f.sincronizado), ([], 1, []))
    falar = saida.split("SÓ SE PEDIREM", 1)[0]
    confere("fala sem detalhes técnicos",
            [x for x in ("1080p", "seeds", "addon", "Torrentio", "x26", "GB") if x in falar], [])
    confere("detalhes só se pedirem", "SÓ SE PEDIREM" in saida and "seeds" in saida, True)
    saida = asyncio.run(f.tocar("2"))
    confere("falhou: não tenta outra", (f.tentadas, "Quer tentar outra?" in saida), ([2], True))
    saida = asyncio.run(f.tocar("1"))
    confere("toca a escolhida com a legenda", (f.tentadas, f.legendas,
            saida.startswith("PARA FALAR: Pronto, tocando, com legenda em inglês.")),
            ([2, 1], ["en"], True))
    confere("sincroniza o celular sem QR", [x[0] for x in f.sincronizado], [1])
    # Regression (24/12, Narnia): English audio with Portuguese subtitles.
    dublada = {"infoHash": "aa", "name": "Torrentio\n1080p",
               "description": "As Cronicas de Narnia 1080p DUBLADO\n👤 27 💾 2 GB ⚙️ Comando"}
    confere("áudio de cada fonte", [stremio.resumir_fonte(x)["audio"]
                                    for x in (dublada, DUAL, HEVC, X264)],
            ["dublado", "dual", "original", "original"])
    numeradas = stremio.juntar_fontes([(href(x), x, "") for x in (dublada, DUAL, X264)], {})
    n = Falsa([])
    n.fontes, n.pedido_audio, n.pedido_legenda = numeradas, "en", "pt"
    n._resultados = []
    saida = asyncio.run(n.tocar("1"))
    confere("dublada: pergunta antes de tocar", (n.tentadas, "Essa é dublada" in saida,
            "com o áudio pedido: 2, 3" in saida), ([], True, True))
    asyncio.run(n.tocar("1", forcar=True))
    confere("o número 1 é a primeira fonte, e com forcar toca", n.tentadas, [1])
    saida = asyncio.run(n.tocar("2"))
    confere("duplo áudio: escolhe a faixa e confirma", (n.faixa_pedida,
            "O áudio está em inglês." in saida.split("SÓ SE PEDIREM")[0]), (["en"], True))
    bludv = [{"id": "EMBEDDED_0", "lang": "Português", "label": "WWW.BLUDV.COM 5.1 [BR]",
              "selected": True},
             {"id": "EMBEDDED_1", "lang": "WWW.BLUDV.COM", "label": "WWW.BLUDV.COM",
              "selected": False}]
    faixa, certa = stremio.escolher_faixa(bludv, "en")
    confere("faixa sem idioma ao lado da portuguesa", (faixa["id"], certa), ("EMBEDDED_1", False))
    confere("faixa marcada", stremio.escolher_faixa(bludv, "pt")[0]["id"], "EMBEDDED_0")
    confere("só português: não inventa", stremio.escolher_faixa(bludv[:1], "en")[0], None)
    confere("pedido de áudio", [stremio.audio_pedido(x) for x in ("inglês", "dublado", "")],
            ["en", "pt", ""])
    confere("título pela rota", (
        stremio.video_da_rota("https://web.stremio.com/#/detail/movie/tt0363771/tt0363771"),
        stremio.video_da_rota("x#/player/abc/t1/t2/series/tt9/tt9%3A1%3A2"),
        stremio.video_da_rota("x#/search?search=a")),
        (("movie", "tt0363771", "tt0363771"), ("series", "tt9", "tt9:1:2"), None))
    original = stremio.pasta
    with tempfile.TemporaryDirectory() as temp:
        stremio.pasta = lambda criar=False: Path(temp)
        try:
            n.video = ("movie", "tt1", "tt1")
            n._salvar()
            outra = stremio.Stremio()
            outra._retomar()
            confere("outro processo retoma título e idiomas",
                    (outra.video, outra.pedido_legenda, outra.pedido_audio),
                    (("movie", "tt1", "tt1"), "pt", "en"))
            outra._mudar_video(("movie", "tt2", "tt2"))
            confere("outro título esquece os pedidos",
                    (outra.pedido_legenda, outra.pedido_audio), ("", ""))
        finally:
            stremio.pasta = original

    f = Falsa([("Dune Part Two", "movie", "tt1"), ("Dune", "movie", "tt2")])
    saida = asyncio.run(f.assistir("Dun", "movie"))
    confere("parecidos: pergunta", saida.startswith("Achei títulos parecidos"), True)
    confere("série sem episódio", asyncio.run(f.assistir("X", "series")),
            "Falta a temporada e o episódio.")
    confere("sem legenda", (stremio._sem_legenda("nenhuma"), stremio._sem_legenda("pt")),
            (True, False))
    # Regression (20/12): WatchHub links (Prime Video, HBO Max) are not sources; with no account
    # the answer must say what is missing, not "clique no filme".
    confere("serviço pago", (stremio.nome_do_servico("https://app.primevideo.com/detail?gti=x"),
                             stremio.nome_do_servico("https://play.max.com/show/1?utm=y"),
                             stremio.nome_do_servico("#/player/abc"), stremio.nome_do_servico("")),
            ("Prime Video", "HBO Max", "", ""))
    confere("sem fontes: serviços pagos e sem conta",
            stremio.frase_sem_fontes("The Dark Knight", ["HBO Max", "Prime Video"], True),
            "Só achei The Dark Knight em HBO Max e Prime Video, que são serviços pagos, e o "
            "Stremio não tem de onde tocar. O Stremio da Nyx está sem conta. Entre pelo Painel "
            "do Nyx, em Conectores, Stremio, e instale um addon de fontes no próprio Stremio.")
    confere("sem fontes: com conta mas sem addon",
            stremio.frase_sem_fontes("Dune", ["Netflix"], False),
            "Só achei Dune em Netflix, que são serviços pagos, e o Stremio não tem de onde "
            "tocar. Falta um addon de fontes no Stremio.")
    confere("sem fontes: nada achado", stremio.frase_sem_fontes(None, [], False),
            "Não achei esse título em nenhuma fonte agora.")
    # Regression (15/12): the hidden Board stays in the page and movie links now carry the
    # video id, so "It Ends with Us" came back as the Board's popular series.
    brutos = [
        {"nome": "It Ends with Us", "href": "#/detail/movie/tt10655524/tt10655524",
         "visivel": False},
        {"nome": "Pride and Prejudice", "href": "#/detail/series/tt36475261", "visivel": False},
        {"nome": "It Ends with Us", "href": "#/detail/movie/tt10655524/tt10655524",
         "visivel": True},
        {"nome": "It Ends with Justice", "href": "#/detail/movie/tt47771066/tt47771066",
         "visivel": True},
        {"nome": "It Ends When You Flirt with the Flies", "href": "#/detail/series/tt33144512",
         "visivel": True},
        {"nome": "Moon Knight", "href": "#/detail/series/tt10234724/tt10234724%3A1%3A2",
         "visivel": True},
        {"nome": "Moon Knight", "href": "#/detail/series/tt10234724", "visivel": True},
        {"nome": "See All", "href": "#/discover/x/movie/top", "visivel": True},
    ]
    confere("busca: só a página visível, filmes com id do vídeo",
            [(i["nome"], i["href"]) for i in stremio.resultados_da_busca(brutos)],
            [("It Ends with Us", "#/detail/movie/tt10655524"),
             ("It Ends with Justice", "#/detail/movie/tt47771066"),
             ("It Ends When You Flirt with the Flies", "#/detail/series/tt33144512"),
             ("Moon Knight", "#/detail/series/tt10234724")])
    print("\n" + ("Tudo certo." if not falhas else f"{falhas} falha(s)."))
    return falhas


def pastas():
    """Working folder: <install folder>\\stremio by default (wherever the Nyx is installed),
    "folder" in stremio.json when set (older helper layout kept as it is), the 1.9.1 folder
    moved once. All in a temporary folder."""
    import shutil
    import tempfile
    falhas = 0

    def confere(nome, obtido, esperado):
        nonlocal falhas
        ok = obtido == esperado
        falhas += not ok
        print(("OK  " if ok else "FALHOU ") + nome + ("" if ok else f": {obtido!r} != {esperado!r}"))

    base = Path(tempfile.mkdtemp(prefix="nyx-stremio-"))
    guardado = stremio.CONFIG, stremio.PROPRIA, stremio.ANTERIOR
    try:
        confere("padrão segue a instalação", stremio.PROPRIA,
                Path(stremio.__file__).resolve().parent.parent / "stremio")
        confere("sem caminho fixo de disco", "stremio-web" in Path(stremio.__file__).read_text(
            encoding="utf-8"), False)

        # A copy of the program in another folder: the default must follow it.
        instalada = base / "Outro Lugar" / "Nyx"
        shutil.copytree(Path(stremio.__file__).parent / "stremio_phone",
                        instalada / "assistente" / "stremio_phone")
        shutil.copy2(stremio.__file__, instalada / "assistente" / "stremio.py")
        conferir = ("import sys; sys.path.insert(0, sys.argv[1]); import stremio; "
                    "print(stremio.PROPRIA); print(stremio.PAGINA)")
        saida = subprocess.run([sys.executable, "-c", conferir, str(instalada / "assistente")],
                               capture_output=True, text=True, timeout=60)
        confere("instalação em outra pasta", saida.stdout.split("\n")[:2],
                [str(instalada / "stremio"), str(instalada / "assistente" / "stremio_phone")])

        python = stremio.python_de_console()
        confere("python base sem caminho fixo", (python.is_file(), python.name,
                                                 "venv" in python.parts), (True, "python.exe", False))

        stremio.CONFIG = base / "Nyx" / "stremio.json"
        stremio.PROPRIA = instalada / "stremio"
        stremio.ANTERIOR = base / "Nyx" / "stremio"
        confere("usuário novo: sem pasta ainda", stremio.pasta(), None)
        raiz = stremio.pasta(criar=True)
        confere("cria a pasta na instalação", (raiz, (raiz / "phone").is_dir()), (stremio.PROPRIA, True))
        confere("layout novo", (stremio.antiga(raiz), stremio.perfil_do_edge(raiz).name,
                                stremio.arquivo_atual(raiz).name), (False, "edge-profile", "current.json"))
        confere("usuário novo não liga o endereço antigo", stremio.usou_pagina_antiga(raiz), False)
        comando = stremio.comando_do_celular(raiz)
        confere("servidor versionado", (Path(comando[0]) == stremio.PAGINA / "server.py",
                                        comando[1:]), (True, ["--data", str(raiz / "phone")]))
        confere("página do celular existe no repo", all((stremio.PAGINA / n).is_file() for n in (
            "server.py", "icon-192.png", "icon-512.png", "apple-touch-icon.png")), True)

        # Folder of version 1.9.1 (%LOCALAPPDATA%\\Nyx\\stremio): moved once, never overwritten.
        shutil.rmtree(stremio.PROPRIA)
        (stremio.ANTERIOR / "phone").mkdir(parents=True)
        (stremio.ANTERIOR / "phone" / "config.json").write_text('{"code": "x1"}', encoding="utf-8")
        confere("pasta da 1.9.1 vai para a instalação", (stremio.pasta(), stremio.ANTERIOR.exists(),
                stremio.usou_pagina_antiga(stremio.PROPRIA)), (stremio.PROPRIA, False, True))
        (stremio.ANTERIOR / "phone").mkdir(parents=True)
        stremio.pasta()
        confere("não sobrescreve", ((stremio.PROPRIA / "phone" / "config.json").read_text(encoding="utf-8"),
                                    stremio.ANTERIOR.is_dir()), ('{"code": "x1"}', True))

        antiga = base / "ajudante-antigo"
        (antiga / "celular").mkdir(parents=True)
        (antiga / "perfil").mkdir()
        (antiga / "celular" / "config.json").write_text('{"codigo": "abc123"}', encoding="utf-8")
        confere("pasta antiga sem folder não vale", stremio.pasta(), stremio.PROPRIA)
        stremio.CONFIG.write_text(json.dumps({"folder": str(antiga)}), encoding="utf-8")
        confere("folder com layout antigo", stremio.pasta(), antiga)
        confere("layout antigo intacto", (stremio.antiga(antiga), stremio.perfil_do_edge(antiga).name,
                                          stremio.arquivo_atual(antiga).relative_to(antiga).as_posix()),
                (True, "perfil", "celular/atual.json"))
        confere("layout antigo usou a página antiga", stremio.usou_pagina_antiga(antiga), True)
        confere("endereço antigo só aponta para o hub", stremio.comando_do_celular(antiga),
                [str(stremio.PAGINA / "server.py"), "--data", str(antiga / "celular")])

        outra = base / "outra"
        outra.mkdir()
        stremio.CONFIG.write_text(json.dumps({"folder": str(outra)}), encoding="utf-8")
        confere("stremio.json manda", stremio.pasta(), outra)
        stremio.CONFIG.write_text(json.dumps({"folder": str(base / "sumiu")}), encoding="utf-8")
        confere("pasta do stremio.json sumiu: volta para a da instalação", stremio.pasta(),
                stremio.PROPRIA)
    finally:
        stremio.CONFIG, stremio.PROPRIA, stremio.ANTERIOR = guardado
        shutil.rmtree(base, ignore_errors=True)

    html = ('<a href="https://dl.strem.io/stremio-shell-ng/v5.0.9/StremioSetup-v5.0.9_x64.exe">'
            '<a href="https://dl.strem.io/stremio-shell-ng/v5.0.24/StremioSetup-v5.0.24_x64.exe">'
            '<a href="https://dl.strem.io/stremio-shell-ng/v5.0.24/StremioSetup-v5.0.24_arm64.exe">'
            '<a href="https://evil.example/stremio-shell-ng/v9.0.0/StremioSetup-v9.0.0_x64.exe">')
    confere("link mais novo do site oficial", stremio_setup.escolher_link(html, "x64"),
            "https://dl.strem.io/stremio-shell-ng/v5.0.24/StremioSetup-v5.0.24_x64.exe")
    confere("só dl.strem.io", [stremio_setup.link_confiavel(u) for u in (
        "https://dl.strem.io/stremio-shell-ng/v5.0.24/StremioSetup-v5.0.24_x64.exe",
        "http://dl.strem.io/stremio-shell-ng/v5.0.24/StremioSetup-v5.0.24_x64.exe",
        "https://dl.strem.io.evil.com/stremio-shell-ng/v5.0.24/StremioSetup-v5.0.24_x64.exe")],
        [True, False, False])
    confere("assinatura da Smart Code", [stremio_setup.assinatura_oficial(*a) for a in (
        ("Valid", "CN=Smart Code OOD, O=Smart Code OOD, S=Sofia (stolitsa), C=BG"),
        ("HashMismatch", "CN=Smart Code OOD, O=Smart Code OOD"),
        ("Valid", "CN=Smart Code OOD Ltd, O=Other"), ("NotSigned", ""))],
        [True, False, False, False])
    try:
        stremio_setup.rodar_instalador(r"C:\Windows\notepad.exe")
        confere("recusa outro arquivo", "rodou", "recusou")
    except RuntimeError:
        confere("recusa outro arquivo", "recusou", "recusou")

    lista = stremio_setup.recomendados()
    nomes = [a["name"] for a in lista]
    confere("lista de addons", nomes, ["Cinemeta", "YouTube", "WatchHub", "Public Domain Movies",
                                       "OpenSubtitles v3", "Local Files"])
    confere("nenhum addon de terceiro", [a["name"] for a in lista if not a["builtin"] or a["link"]], [])
    bruto = stremio_setup.LISTA.read_text(encoding="utf-8")
    confere("sem link pessoal na lista", [x for x in ("usr_", "realdebrid", "debrid=", "apikey",
                                                      "%7C", "|") if x in bruto.lower()], [])
    falso = base.with_name(base.name + "-lista.json")
    falso.write_text(json.dumps({"addons": [{"name": "X", "link": "javascript:alert(1)"},
                                            {"name": "Y", "link": "file:///c:/x"}]}), encoding="utf-8")
    confere("link perigoso vira vazio", [a["link"] for a in stremio_setup.recomendados(falso)],
            ["", ""])
    falso.unlink()
    falhas += pagina_do_celular()
    print("\n" + ("Tudo certo (pastas)." if not falhas else f"{falhas} falha(s) (pastas)."))
    return falhas


def pagina_do_celular():
    """The old phone address (stremio_phone/server.py) on a test port: only points to the hub."""
    import socket
    import time
    from urllib.request import Request, urlopen
    falhas = 0
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    processo = subprocess.Popen([sys.executable, str(stremio.PAGINA / "server.py"), "--port",
                                 str(porta)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def pegar(caminho, host):
        pedido = Request(f"http://127.0.0.1:{porta}{caminho}", headers={"Host": host})
        with urlopen(pedido, timeout=10) as r:
            return r.status, r.read().decode("utf-8", "replace")

    def confere(nome, obtido, esperado):
        nonlocal falhas
        ok = obtido == esperado
        falhas += not ok
        print(("OK  " if ok else "FALHOU ") + nome + ("" if ok else f": {obtido!r} != {esperado!r}"))

    try:
        for _ in range(80):
            if stremio.escutando(porta):
                break
            time.sleep(0.25)
        status, corpo = pegar("/entrar?code=x", f"192.168.0.10:{porta}")
        confere("endereço antigo aponta para o hub", (status, "https://192.168.0.10:8766/watch" in corpo),
                (200, True))
        status, corpo = pegar("/", "evil.example")
        confere("Host estranho: sem link", (status, "href=" in corpo), (200, False))
        confere("não serve vídeo nem pôster", "video" in pegar("/poster.jpg", "x")[1].lower(), False)
    finally:
        processo.kill()
        processo.communicate(timeout=10)
    return falhas


def links():
    """Network: the public manifests answer with the right ids; the installer link is official."""
    problemas = stremio_setup.conferir_links()
    print("manifests:", "todos OK" if not problemas else problemas)
    url, versao = stremio_setup.link_oficial()
    print("instalador:", url, versao, "OK" if stremio_setup.link_confiavel(url) else "FORA DO SITE")
    return bool(problemas) or not stremio_setup.link_confiavel(url)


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
        print(await s.listar_fontes("pt"))
    finally:
        rota = antes.split("#", 1)[1] if "#" in antes else "/"
        await pagina.evaluate("h => { location.hash = h; }", rota)
        print("Página devolvida para", rota[:60])
        await s.desligar()


if __name__ == "__main__":
    if "live" in sys.argv[1:]:
        asyncio.run(ao_vivo())
    elif "links" in sys.argv[1:]:
        sys.exit(1 if links() else 0)
    else:
        sys.exit(1 if offline() + pastas() else 0)
