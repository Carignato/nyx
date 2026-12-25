"""Controls Stremio (desktop app or Stremio Web) over the Chrome DevTools port.

Needs the Stremio desktop app installed (its streaming server, port 11470). The desktop app's
page (WebView2, port 9336) is preferred; Stremio Web in Edge (port 9335, own Edge profile) is
the fallback. Never closes either of them.

Working folder (see pasta()): "folder" in %LOCALAPPDATA%\\Nyx\\stremio.json when set, else
<install folder>\\stremio, next to assistente\\ wherever the Nyx is installed (layout
"edge-profile" + "phone", page code in stremio_phone/). A folder set in "folder" may use the older
helper layout ("perfil" + "celular").

Sources are read from the links on the page: each "#/player/..." link carries the stream
(zlib + base64 JSON with infoHash, fileIdx and the addon's description), so seeds, size,
codec and audio language come from there, not from screenshots.

The Nyx never ranks or picks a source: they are listed in Stremio's own order and the person
chooses one, on screen or by its number.

What plays is written to <folder>\\phone\\current.json (<folder>\\celular\\atual.json in the
older layout): title, video, subtitle. Casting ("transmitir") sends it to a device of the list
in devices.py: a TV (cast.py, Chromecast or DLNA) or a paired phone page (the hub,
call_server.py + cast_hub.py), through signed links (media_link.py). The old phone page on port
8787 (stremio_phone/server.py) now only points phones to the hub page.
"""
import asyncio
import base64
import json
import logging
import os
import re
import socket
import ssl
import subprocess
import sys
import time
import zlib
from pathlib import Path
from urllib.parse import quote, unquote
from urllib.request import Request, urlopen

PORTA_APP = 9336         # desktop app (WebView2 policy in HKLM)
PORTA_WEB = 9335         # Stremio Web in Edge (abrir-stremio.bat)
PORTA_STREAM = 11470     # Stremio streaming server
PORTA_CELULAR = 8787     # old phone page: now only a pointer to the hub (stremio_phone/server.py)
BASE = "https://web.stremio.com/"
SUBS = "https://opensubtitles-v3.strem.io/subtitles/{tipo}/{id}.json"
META = "https://v3-cinemeta.strem.io/meta/{tipo}/{id}.json"
FONTE = 'a[class*="label-container"]'
CONFIG = Path(os.environ.get("LOCALAPPDATA", "")) / "Nyx" / "stremio.json"
# Default working folder: derived from where this file is installed (<install>\assistente\..).
PROPRIA = Path(__file__).resolve().parent.parent / "stremio"
# Where version 1.9.1 kept it; moved to PROPRIA on first use.
ANTERIOR = Path(os.environ.get("LOCALAPPDATA", "")) / "Nyx" / "stremio"
PAGINA = Path(__file__).resolve().parent / "stremio_phone"     # phone page code (versioned)

# Spoken subtitle language -> OpenSubtitles code (first one found wins).
IDIOMAS = {
    "pt": ["pob", "por"], "pt-br": ["pob", "por"], "portugues": ["pob", "por"],
    "en": ["eng"], "ingles": ["eng"], "es": ["spa"], "espanhol": ["spa"],
    "fr": ["fre", "fra"], "frances": ["fre", "fra"], "it": ["ita"], "italiano": ["ita"],
    "de": ["ger", "deu"], "alemao": ["ger", "deu"], "ja": ["jpn"], "japones": ["jpn"],
}
NOMES_LEGENDA = {"pob": "Português (Brasil)", "por": "Português", "eng": "English",
                 "spa": "Español", "fre": "Français", "fra": "Français", "ita": "Italiano",
                 "ger": "Deutsch", "deu": "Deutsch", "jpn": "日本語"}

DESCRICAO = """Controla o Stremio (filmes e séries) no PC. Ações:
assistir: o caminho normal para "quero assistir X". alvo = título em INGLÊS (ou o id de buscar);
tipo = movie ou series; em série, temporada e episodio;
legenda = idioma (pt, en...) ou "nenhuma"; audio = idioma falado que a pessoa pediu
("em inglês" = en, "dublado" = pt), vazio quando não pediu. Busca, abre o título e mostra a janela para a pessoa
escolher a fonte. NÃO toca nada: a fonte é escolhida pela pessoa, na tela ou pelo número (tocar).
Só escolha por ela se ela pedir para você escolher.
As respostas de assistir e tocar vêm em duas partes: "PARA FALAR:" é o que você diz (repita quase
igual, curto); "SÓ SE PEDIREM:" traz qualidade, addon, seeds e falhas, que você NÃO fala, só usa
se o usuário perguntar ("qual fonte?", "que qualidade?").
status: o que está aberto e o que aparece na tela.
abrir: abre o Stremio Web e o servidor de vídeo (as outras ações já abrem sozinhas se estiver fechado).
buscar: alvo = título em INGLÊS, sem temporada/episódio. Devolve títulos com id (tt...).
Use só para "veja se tem X" (responda só "Tem sim, quer que eu coloque?", sem detalhes) ou
quando assistir achar títulos parecidos.
abrir_titulo: alvo = id de buscar; tipo = movie ou series; em série, temporada e episodio.
As fontes são numeradas a partir de 1, na ordem da tela.
fontes: lista as fontes de TODOS os addons instalados para o título/episódio aberto, na ordem
do Stremio, sem filtrar nem ordenar. legenda e audio como em assistir. Devolve número,
qualidade, seeds e áudio de cada uma.
tocar: alvo = número da fonte que o usuário escolheu; só com escolha dele. Se a fonte não
tiver o áudio pedido, a resposta pergunta antes: só com o "quero essa mesmo" use forcar = true.
legenda: no player, alvo = idioma (pt, en...).
audio: no player, alvo = idioma falado (en, pt). Troca a faixa de áudio e confirma qual ficou.
Use quando disserem "está dublado", "troca para inglês": NUNCA mande a pessoa trocar na mão.
tecla: no player, alvo = Space, f, ArrowRight, ArrowLeft, ArrowUp, ArrowDown, Escape.
celular: alvo = número da fonte; titulo = nome a mostrar; legenda = idioma; aparelho = nome do
celular ("celular do João"; vazio = o celular pareado). Manda a fonte para um celular pareado
sem tocar no PC. Se nenhum celular estiver pareado, abre no PC a tela para parear.
voltar: volta à página anterior. Fora do player só se o usuário mandar: forcar = true.
transmitir: SÓ quando o usuário pedir para ver em outro aparelho ("transmitir para a TV",
"põe na TV da sala", "transmitir para o celular do João"). Manda o que está tocando no PC
para um aparelho da lista (TV com Chromecast, TV DLNA ou celular pareado) e pausa o PC.
alvo = o nome como o usuário disse ("TV", "TV do quarto", "celular do João"). Se houver dois
parecidos, a resposta pergunta qual: repita a pergunta. Se nada estiver tocando, chame assistir
antes e depois transmitir.
transmissao: controla o que está no aparelho. alvo = pausar, continuar ou parar.
dispositivos: lista os aparelhos conhecidos e quais estão ligados agora (não manda nada)."""

ESQUEMA = {
    "type": "object",
    "properties": {
        "acao": {"type": "string", "enum": ["assistir", "status", "abrir", "buscar",
                                            "abrir_titulo", "fontes", "tocar", "legenda", "audio",
                                            "tecla", "celular", "voltar",
                                            "transmitir", "transmissao", "dispositivos"]},
        "alvo": {"type": "string"},
        "tipo": {"type": "string", "enum": ["movie", "series"]},
        "temporada": {"type": "integer"},
        "episodio": {"type": "integer"},
        "legenda": {"type": "string"},
        "audio": {"type": "string"},
        "titulo": {"type": "string"},
        "aparelho": {"type": "string"},
        "forcar": {"type": "boolean"},
    },
    "required": ["acao"],
}


# ---------- settings and local services ----------

def pasta(criar=False):
    """Working folder: "folder" in stremio.json when set, else <install folder>\\stremio.
    None when there is none yet; criar=True creates the default folder."""
    try:
        escolhida = Path(json.loads(CONFIG.read_text(encoding="utf-8"))["folder"])
        if escolhida.is_dir():
            return escolhida
    except (OSError, ValueError, KeyError, TypeError):
        pass
    mudar_anterior()
    if criar:
        (PROPRIA / "phone").mkdir(parents=True, exist_ok=True)
    return PROPRIA if PROPRIA.is_dir() else None


def mudar_anterior():
    """Moves the 1.9.1 folder (%LOCALAPPDATA%\\Nyx\\stremio) to the default one, once. Never
    overwrites; if it cannot be moved (Edge still open), it is copied and the original kept."""
    if PROPRIA.exists() or not ANTERIOR.is_dir() or ANTERIOR.resolve() == PROPRIA.resolve():
        return
    try:
        ANTERIOR.rename(PROPRIA)
    except OSError:
        import shutil
        try:
            shutil.copytree(ANTERIOR, PROPRIA)
        except (OSError, shutil.Error) as erro:
            logging.warning("Could not move %s to %s: %r", ANTERIOR, PROPRIA, erro)


def antiga(raiz):
    """Older helper layout ("perfil" + "celular"): Portuguese folder names, its own servidor.py."""
    return (raiz / "celular").is_dir() or (raiz / "perfil").is_dir()


def perfil_do_edge(raiz):
    return raiz / ("perfil" if antiga(raiz) else "edge-profile")


def pasta_do_celular(raiz):
    return raiz / ("celular" if antiga(raiz) else "phone")


def arquivo_atual(raiz):
    """What the phone page plays (same JSON in both layouts)."""
    return pasta_do_celular(raiz) / ("atual.json" if antiga(raiz) else "current.json")


def comando_do_celular(raiz):
    """Arguments that start the old phone address (port 8787), which now only points to the hub."""
    return [str(PAGINA / "server.py"), "--data", str(pasta_do_celular(raiz))]


def usou_pagina_antiga(raiz):
    """The old phone page was used here (its access code file exists): keep the old address
    answering for one version, so the home screen shortcut shows where the page went."""
    return (pasta_do_celular(raiz) / "config.json").is_file()


def escutando(porta, host="127.0.0.1"):
    try:
        with socket.create_connection((host, porta), timeout=0.4):
            return True
    except OSError:
        return False


VIRTUAIS = re.compile(r"(?i)tailscale|hyper-v|vethernet|wsl|virtualbox|vmware|vpn|tap-|"
                      r"wireguard|wintun|loopback|bluetooth")
LISTAR_REDES = (
    "Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and "
    "$_.NetAdapter.Status -eq 'Up' } | ForEach-Object { [pscustomobject]@{ "
    "alias = $_.InterfaceAlias; description = $_.InterfaceDescription; "
    "ip = @($_.IPv4Address)[0].IPAddress; metric = (Get-NetIPInterface "
    "-InterfaceIndex $_.InterfaceIndex -AddressFamily IPv4).InterfaceMetric } } | "
    "ConvertTo-Json -Compress")


def ip_local_valido(ip):
    """Private home-network address: not Tailscale (100.64/10), not link-local."""
    try:
        partes = [int(p) for p in str(ip).split(".")]
    except ValueError:
        return False
    if len(partes) != 4:
        return False
    a, b = partes[0], partes[1]
    return a == 10 or (a == 192 and b == 168) or (a == 172 and 16 <= b <= 31)


def escolher_ip(redes):
    """Best adapter: has the default route, is not virtual, lowest metric."""
    boas = [r for r in redes if ip_local_valido(r.get("ip"))
            and not VIRTUAIS.search(f"{r.get('alias', '')} {r.get('description', '')}")]
    boas.sort(key=lambda r: r.get("metric") or 9999)
    return boas[0]["ip"] if boas else None


def ip_da_rede_local():
    """IP of this PC on the home network, found now (it may change).
    Override: "phone_ip" in %LOCALAPPDATA%\\Nyx\\stremio.json."""
    try:
        fixo = json.loads(CONFIG.read_text(encoding="utf-8")).get("phone_ip")
        if fixo:
            return str(fixo)
    except (OSError, ValueError, AttributeError):
        pass
    try:
        saida = subprocess.run(["powershell", "-NoProfile", "-Command", LISTAR_REDES],
                               capture_output=True, text=True, timeout=15,
                               creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
        redes = json.loads(saida) if saida else []
        escolhido = escolher_ip(redes if isinstance(redes, list) else [redes])
        if escolhido:
            return escolhido
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))           # picks the default-route interface; nothing is sent
        ip = s.getsockname()[0]
    finally:
        s.close()
    if not ip_local_valido(ip):
        raise RuntimeError("não achei o IP do PC na rede de casa; ponha \"phone_ip\" em stremio.json")
    return ip


def python_de_console():
    """The base interpreter, not the venv's python.exe: that one is a launcher whose child
    dies with it. The page server only needs the standard library. Found from the venv's
    pyvenv.cfg ("home"), else sys.base_prefix; never a fixed path."""
    pastas = []
    try:
        for linha in (Path(sys.prefix) / "pyvenv.cfg").read_text(encoding="utf-8").splitlines():
            chave, _, valor = linha.partition("=")
            if chave.strip().lower() == "home" and valor.strip():
                pastas.append(Path(valor.strip()))
    except OSError:
        pass
    pastas.append(Path(sys.base_prefix))
    for pasta in pastas:
        if (pasta / "python.exe").is_file():
            return pasta / "python.exe"
    exe = Path(getattr(sys, "_base_executable", "") or sys.executable)
    console = exe.with_name("python.exe")
    return console if console.is_file() else exe


def ligar_servidor_celular(raiz):
    """Starts the old phone address (8787) hidden if it is closed: it only tells old shortcuts
    to open the hub page. Output is discarded."""
    if escutando(PORTA_CELULAR):
        return "já estava ligado"
    argumentos = comando_do_celular(raiz)
    script = Path(argumentos[0])
    if not script.is_file():
        raise RuntimeError(f"não achei {script}")
    flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
    for extra in (subprocess.CREATE_BREAKAWAY_FROM_JOB, 0):   # outlive the caller's job if allowed
        try:
            subprocess.Popen([str(python_de_console()), *argumentos], cwd=str(script.parent),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=flags | extra)
            break
        except OSError:
            if not extra:
                raise
    for _ in range(40):
        if escutando(PORTA_CELULAR):
            return "liguei agora"
        time.sleep(0.25)
    raise RuntimeError("o servidor do celular não subiu na porta 8787")


RUNTIME = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Stremio" / "stremio-runtime.exe"


def versao_instalada():
    """Version of the installed Stremio desktop app ("5.0.29"), or "" when not installed."""
    import ctypes
    for nome in ("stremio-shell-ng.exe", "stremio.exe", "stremio-runtime.exe"):
        exe = RUNTIME.parent / nome
        if not exe.is_file():
            continue
        try:
            versao = ctypes.windll.version
            tamanho = versao.GetFileVersionInfoSizeW(str(exe), None)
            dados = ctypes.create_string_buffer(tamanho)
            if not tamanho or not versao.GetFileVersionInfoW(str(exe), 0, tamanho, dados):
                continue
            ponteiro, comprimento = ctypes.c_void_p(), ctypes.c_uint()
            if not versao.VerQueryValueW(dados, "\\", ctypes.byref(ponteiro), ctypes.byref(comprimento)):
                continue
            campos = ctypes.cast(ponteiro, ctypes.POINTER(ctypes.c_uint32 * 13)).contents
            alto, baixo = campos[4], campos[5]          # dwProductVersionMS / LS
            return f"{alto >> 16}.{alto & 0xFFFF}.{baixo >> 16}"
        except (OSError, AttributeError, ValueError):
            continue
    return ""
LOG = Path(__file__).resolve().parent / "stremio.log"


def _lancar(argumentos, pasta_de_trabalho, flags):
    """Starts a program that must outlive this process. Out of the caller's job when Windows
    allows it: the venv launcher and the conversation's job kill their children on exit."""
    for extra in (subprocess.CREATE_BREAKAWAY_FROM_JOB, 0):
        try:
            return subprocess.Popen(argumentos, cwd=str(pasta_de_trabalho),
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, creationflags=flags | extra)
        except OSError:
            if not extra:
                raise


def achar_edge():
    for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        caminho = Path(os.environ.get(base, "")) / "Microsoft/Edge/Application/msedge.exe"
        if caminho.is_file():
            return caminho
    raise RuntimeError("não achei o Microsoft Edge")


def _esperar(porta, segundos):
    for _ in range(segundos * 4):
        if escutando(porta):
            return True
        time.sleep(0.25)
    return False


# Playback must not slow down while the window is minimized or behind others.
SEM_FREIO = ["--disable-background-timer-throttling", "--disable-renderer-backgrounding",
             "--disable-backgrounding-occluded-windows"]
FORA_DA_TELA = -32000          # Windows' own position for minimized windows
LUGAR = (80, 60)               # where a hidden window comes back (main monitor), then maximized


def abrir_stremio(raiz, espera=20, escondido=False):
    """The streaming server (11470) and Stremio Web in Edge (9335) with the folder's own Edge
    profile (same as the older abrir-stremio.bat). Waits for the ports and returns what happened; raises when one did not start.
    escondido: the window starts off the screen, without taking the focus (the Nyx minimizes it
    once connected and shows it only to play on the PC)."""
    feito, falhas = [], []
    if not escutando(PORTA_STREAM):
        if not RUNTIME.is_file():
            raise RuntimeError(f"não achei o Stremio instalado ({RUNTIME})")
        _lancar([str(RUNTIME), "server.js"], RUNTIME.parent, subprocess.CREATE_NO_WINDOW)
        (feito if _esperar(PORTA_STREAM, espera) else falhas).append("servidor de vídeo")
    if not (escutando(PORTA_APP) or escutando(PORTA_WEB)):
        posicao = [f"--window-position={FORA_DA_TELA},{FORA_DA_TELA}"] if escondido else []
        # The Nyx's own profile stays clean: no Edge sync, so no synced extensions opening
        # their own tabs (a folder with the older helper layout keeps its original flags).
        limpo = [] if antiga(raiz) else ["--disable-sync", "--disable-extensions"]
        _lancar([str(achar_edge()), f"--user-data-dir={perfil_do_edge(raiz)}",
                 f"--remote-debugging-port={PORTA_WEB}", "--no-first-run",
                 "--no-default-browser-check", *limpo, *SEM_FREIO, *posicao,
                 "--app=https://web.stremio.com"],
                raiz, subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
        (feito if _esperar(PORTA_WEB, espera) else falhas).append("Stremio Web")
    if falhas:
        raise RuntimeError("não subiu: " + ", ".join(falhas))
    return ("Abri: " + ", ".join(feito) + ".") if feito else "O Stremio já estava aberto."


def pid_na_porta(porta):
    """PID of the process listening on 127.0.0.1:<porta> (the Edge that serves the CDP port)."""
    saida = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True,
                           creationflags=subprocess.CREATE_NO_WINDOW).stdout
    for linha in saida.splitlines():
        partes = linha.split()
        if len(partes) >= 5 and partes[1].endswith(f":{porta}") and partes[3] in ("LISTENING", "ESCUTANDO"):
            return int(partes[4])
    return 0


def trazer_para_frente(porta):
    """Brings the Stremio window to the front (Windows only lets a background process do that
    right after a key press, so an Alt press is sent first, as the taskbar does)."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    dono = pid_na_porta(porta)
    if not dono:
        return False
    alvo = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cada(hwnd, _):
        processo = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(processo))
        if processo.value == dono and user32.IsWindowVisible(hwnd):
            texto = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, texto, 256)
            if texto.value:                  # the browser window, not its helper windows
                alvo.append(hwnd)
        return True
    user32.EnumWindows(cada, 0)
    if not alvo:
        return False
    user32.keybd_event(0x12, 0, 0, 0)            # Alt down
    user32.keybd_event(0x12, 0, 2, 0)            # Alt up
    return bool(user32.SetForegroundWindow(alvo[0]))


def registrar(acao, texto):
    """One line per tool call in stremio.log (no links or codes), for diagnosis."""
    import logging
    from datetime import datetime
    limpo = re.sub(r"https?://\S+", "<link>", " ".join(str(texto).split()))[:160]
    logging.info("stremio %s: %s", acao, limpo)
    try:
        if LOG.exists() and LOG.stat().st_size > 200_000:
            LOG.write_text("", encoding="utf-8")
        with LOG.open("a", encoding="utf-8") as arquivo:
            arquivo.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {acao}: {limpo}\n")
    except OSError:
        pass


def _porta_do_hub():
    try:
        import call_server
        return call_server.PORT
    except Exception:
        return 8765


def situacao():
    """Status for the panel: no secrets."""
    raiz = pasta()
    estado = {"folder": str(raiz) if raiz else "", "installed": RUNTIME.is_file(),
              "version": versao_instalada(), "app": escutando(PORTA_APP),
              "web": escutando(PORTA_WEB), "server": escutando(PORTA_STREAM),
              "hub": escutando(_porta_do_hub()), "current": ""}
    if raiz:
        try:
            atual = json.loads(arquivo_atual(raiz).read_text(encoding="utf-8"))
            estado["current"] = str(atual.get("titulo", ""))
        except (OSError, ValueError):
            pass
    return estado


# ---------- reading the sources (pure functions, tested offline) ----------

def decodificar_fonte(href):
    """'#/player/<zlib+base64 JSON>/...' -> stream dict (infoHash, fileIdx, name...)."""
    if "#/player/" not in href:
        return None
    bruto = unquote(href.split("#/player/", 1)[1].split("/", 1)[0])
    bruto += "=" * (-len(bruto) % 4)
    try:
        return json.loads(zlib.decompress(base64.b64decode(bruto)).decode("utf-8"))
    except (ValueError, zlib.error):
        return None


def _bandeiras(texto):
    """Country codes of the flag emojis (🇧🇷 -> BR)."""
    letras = [chr(ord(c) - 0x1F1E6 + 65) for c in texto if 0x1F1E6 <= ord(c) <= 0x1F1FF]
    return {"".join(letras[i:i + 2]) for i in range(0, len(letras) - 1, 2)}


PT_TEXTO = re.compile(r"(?i)\b(dual|dublado|dub|nacional|pt-?br|portugu[eê]s|multi[- ]?audio)\b")



DUAS_TRILHAS = re.compile(r"(?i)\bdual\b|\bmulti[- .]?audio\b")
INGLES_TEXTO = re.compile(r"(?i)\b(english|ingl[eê]s|eng)\b")

# Short description of the spoken audio of a source, used in the listing.
FRASE_AUDIO = {"dublado": "só dublado em PT", "dual": "áudio duplo PT e original",
               "original": "áudio original, sem PT", "outro": "áudio em outro idioma"}


def audio_da_fonte(texto, bandeiras, portugues):
    """"dublado" (Portuguese only), "dual" (Portuguese and original/English), "original"
    (nothing says otherwise) or "outro" (only flags of other languages)."""
    ingles = bool(bandeiras & {"GB", "US"}) or bool(INGLES_TEXTO.search(texto))
    duas = bool(DUAS_TRILHAS.search(texto))
    if portugues:
        return "dual" if ingles or duas else "dublado"
    return "outro" if bandeiras and not ingles and not duas else "original"


def audio_pedido(texto):
    """Spoken language the person asked for: "en", "pt" or "" (did not ask)."""
    texto = _simples(texto or "")
    if texto in ("en", "eng", "ingles", "english", "original"):
        return "en"
    return "pt" if texto in ("pt", "pt-br", "portugues", "dublado") else ""


def video_da_rota(url):
    """(type, id, video id) of a title or player page, or None."""
    url = str(url or "")
    if "#/detail/" in url:
        partes = url.split("#/detail/", 1)[1].split("?")[0].strip("/").split("/")
        if len(partes) == 2 and partes[0] == "movie":
            partes.append(partes[1])
    elif "#/player/" in url:
        partes = url.split("#/player/", 1)[1].split("?")[0].strip("/").split("/")
        partes = partes[-3:] if len(partes) >= 6 else []
    else:
        return None
    if len(partes) != 3 or partes[0] not in ("movie", "series"):
        return None
    return partes[0], unquote(partes[1]), unquote(partes[2])


def resumir_fonte(stream, indice=0, addon=""):
    nome = str(stream.get("name", ""))
    desc = str(stream.get("description") or stream.get("title") or "")
    texto = f"{nome}\n{desc}\n{(stream.get('behaviorHints') or {}).get('filename', '')}"
    linhas = [l.strip() for l in desc.splitlines() if l.strip()]
    seeds = re.search(r"(?i)(?:👤|👥|seed(?:er)?s?\s*:?)\s*(\d+)", desc)
    tamanho = re.search(r"(?:💾\s*)?([\d.,]+\s*[KMGT])i?B\b", desc)
    site = re.search(r"⚙️?\s*([^\n]+)", desc)
    qualidade = nome.split("\n", 1)[1].strip() if "\n" in nome else ""
    if not qualidade:
        achada = re.search(r"(?i)\b(2160p|4k|1440p|1080p|720p|480p)\b", texto)
        qualidade = achada.group(1) if achada else "?"
    if re.search(r"(?i)x\.?265|hevc|h\.?265", texto):
        codec = "x265"
    elif re.search(r"(?i)x\.?264|avc|h\.?264", texto):
        codec = "x264"
    else:
        codec = "?"
    bandeiras = _bandeiras(desc)
    portugues = bool(bandeiras & {"BR", "PT"}) if bandeiras else bool(PT_TEXTO.search(texto))
    return {
        "indice": indice,
        "qualidade": qualidade,
        "seeds": int(seeds.group(1)) if seeds else 0,
        "tamanho": (tamanho.group(1) + "B") if tamanho else "",
        "site": site.group(1).strip() if site else "",
        "codec": codec,
        "portugues": portugues,
        "idiomas": sorted(bandeiras),
        "audio": audio_da_fonte(texto, bandeiras, portugues),
        "nome": linhas[0][:90] if linhas else nome.replace("\n", " "),
        "infoHash": stream.get("infoHash", ""),
        "fileIdx": stream.get("fileIdx"),
        "url": stream.get("url", ""),
        "addon": addon,
        # A link with no torrent (HTTP, debrid): no seeds to count.
        "direto": not stream.get("infoHash") and bool(stream.get("url")),
        # Opens another app or site (Netflix, YouTube): never played here.
        "externo": not stream.get("infoHash") and not stream.get("url"),
    }


# Paid services that WatchHub links to from a title page: they open another site, never play here.
SERVICOS = (("primevideo", "Prime Video"), ("max.com", "HBO Max"), ("hbomax", "HBO Max"),
            ("netflix", "Netflix"), ("disneyplus", "Disney+"), ("globoplay", "Globoplay"),
            ("tv.apple.com", "Apple TV"), ("paramountplus", "Paramount+"),
            ("youtube.com", "YouTube"), ("claro", "Claro tv+"), ("telecine", "Telecine"))


def nome_do_servico(href):
    """'https://app.primevideo.com/detail?...' -> 'Prime Video'; '' for a link that is not one."""
    href = str(href or "").lower()
    if not href.startswith("http"):
        return ""
    return next((nome for chave, nome in SERVICOS if chave in href), "")


def frase_sem_fontes(nome, externas, sem_conta):
    """What Nyx says when a title has nothing to play: the real cause and where to fix it."""
    titulo = nome or "esse título"
    if externas:
        lista = " e ".join([", ".join(externas[:-1]), externas[-1]] if len(externas) > 1
                           else externas)
        partes = [f"Só achei {titulo} em {lista}, que são serviços pagos, e o Stremio não "
                  "tem de onde tocar."]
    else:
        partes = [f"Não achei {titulo} em nenhuma fonte agora."]
    if sem_conta:
        partes.append("O Stremio da Nyx está sem conta. Entre pelo Painel do Nyx, em "
                      "Conectores, Stremio, e instale um addon de fontes no próprio Stremio.")
    elif externas:
        partes.append("Falta um addon de fontes no Stremio.")
    return " ".join(partes)


LISTADAS = 10        # sources described at once


def lista_de_fontes(fontes):
    """The first sources, in Stremio's own order: no filtering and no ranking."""
    texto = "Fontes na ordem do Stremio: " + " | ".join(frase_fonte(f) for f in fontes[:LISTADAS])
    if len(fontes) > LISTADAS:
        texto += f" | e mais {len(fontes) - LISTADAS}"
    return texto


def frase_fonte(f):
    partes = [f"{f['indice']}: {f['qualidade']}",
              "link direto" if f.get("direto")
              else f"{f['seeds']} seeds", f["codec"]]
    if f["tamanho"]:
        partes.append(f["tamanho"])
    partes.append(FRASE_AUDIO[f["audio"]])
    if f["site"]:
        partes.append(f["site"])
    if f.get("addon"):
        partes.append(f"addon {f['addon']}")
    return ", ".join(partes) + f" ({f['nome']})"


ESPERA_ADDON = 8      # seconds per addon; a slow one is left out


def base_do_addon(transporte):
    """'https://x/cfg/manifest.json' -> 'https://x/cfg'. None for the old protocol."""
    transporte = str(transporte or "")
    return transporte[:-len("/manifest.json")] if transporte.endswith("/manifest.json") else None


def addons_do_perfil(lista):
    """The installed addons (profile.addons of Stremio) in a short form. The transport URL may
    carry the addon's own settings (keys of a debrid account): kept in memory only."""
    addons = []
    for item in lista or []:
        manifesto = item.get("manifest") or {}
        base = base_do_addon(item.get("transportUrl"))
        if not base:
            continue
        recursos = {}
        for recurso in manifesto.get("resources") or []:
            if isinstance(recurso, str):
                recursos[recurso] = (manifesto.get("types") or [], manifesto.get("idPrefixes"))
            elif isinstance(recurso, dict) and recurso.get("name"):
                recursos[recurso["name"]] = (recurso.get("types") or manifesto.get("types") or [],
                                             recurso.get("idPrefixes", manifesto.get("idPrefixes")))
        busca = any(any(e.get("name") == "search" for e in c.get("extra") or [])
                    or "search" in (c.get("extraSupported") or [])
                    for c in manifesto.get("catalogs") or [])
        addons.append({"nome": str(manifesto.get("name") or base), "base": base,
                       "transporte": item.get("transportUrl"), "recursos": recursos,
                       "busca": busca})
    return addons


def suporta(addon, recurso, tipo, video_id):
    if recurso not in addon["recursos"]:
        return False
    tipos, prefixos = addon["recursos"][recurso]
    if tipos and tipo not in tipos:
        return False
    return not prefixos or any(str(video_id).startswith(p) for p in prefixos)


def consultar_addons(addons, recurso, tipo, video_id, abrir=urlopen, espera=ESPERA_ADDON):
    """Asks every addon that serves `recurso` for this title, in parallel.
    ({addon name: [items]}, [(addon name, short error)]). Failures are only logged by name."""
    from concurrent.futures import ThreadPoolExecutor
    chave = "streams" if recurso == "stream" else "subtitles"
    alvos = [a for a in addons if suporta(a, recurso, tipo, video_id)]

    def um(addon):
        url = f"{addon['base']}/{recurso}/{tipo}/{quote(str(video_id), safe=':')}.json"
        pedido = Request(url, headers={"User-Agent": "Nyx"})
        with abrir(pedido, timeout=espera, context=ssl.create_default_context()) as resposta:
            return json.load(resposta).get(chave) or []

    achados, falhas = {}, []
    if not alvos:
        return achados, falhas
    with ThreadPoolExecutor(max_workers=min(8, len(alvos))) as grupo:
        tarefas = {a["nome"]: grupo.submit(um, a) for a in alvos}
        for nome, tarefa in tarefas.items():
            try:
                achados[nome] = tarefa.result(timeout=espera + 2)
            except Exception as erro:
                curto = type(erro).__name__ + (f" {erro.code}" if hasattr(erro, "code") else "")
                falhas.append((nome, curto))
                registrar("addon", f"{nome}: {curto}")
    return achados, falhas


def chave_da_fonte(stream):
    if stream.get("infoHash"):
        return f"{stream['infoHash'].lower()}:{stream.get('fileIdx') or 0}"
    return str(stream.get("url") or stream.get("externalUrl") or stream.get("ytId") or "")


def juntar_fontes(da_pagina, dos_addons):
    """Page links (playable on the PC) plus what the addons answered that the page did not show.
    da_pagina: [(href, stream, addon)]; dos_addons: {addon: [stream]}. Returns summaries."""
    fontes, vistas = [], set()
    for href, stream, addon in da_pagina:
        chave = chave_da_fonte(stream)
        if chave in vistas:
            continue
        vistas.add(chave)
        resumo = resumir_fonte(stream, len(fontes) + 1, addon)    # 1 = first on screen
        resumo["href"] = href
        fontes.append(resumo)
    for addon, streams in dos_addons.items():
        for stream in streams:
            chave = chave_da_fonte(stream)
            if not chave or chave in vistas:
                continue
            vistas.add(chave)
            resumo = resumir_fonte(stream, len(fontes) + 1, addon)
            resumo["href"] = ""                  # not on the page: phone only
            fontes.append(resumo)
    return fontes


def legendas_disponiveis(tipo, video_id, idioma, abrir=urlopen, addons=None):
    """(code, url) of the first subtitle in the asked language, or (None, None). Asks every
    installed subtitle addon (OpenSubtitles v3 alone when the list is unknown)."""
    codigos = IDIOMAS.get(_simples(idioma), [idioma.lower()[:3]])
    lista = []
    if addons:
        achados, _ = consultar_addons(addons, "subtitles", tipo, video_id, abrir)
        for itens in achados.values():
            lista += itens
    if not lista:
        pedido = Request(SUBS.format(tipo=tipo, id=quote(video_id, safe=":")),
                         headers={"User-Agent": "Nyx"})
        with abrir(pedido, timeout=10, context=ssl.create_default_context()) as resposta:
            lista = json.load(resposta).get("subtitles", [])
    for codigo in codigos:
        for item in lista:
            if item.get("lang") == codigo:
                return codigo, item.get("url")
    return None, None


def metadados(tipo, imdb, video_id, abrir=urlopen):
    """Fields for the phone home screen: name, season/episode, episode name, poster URL."""
    pedido = Request(META.format(tipo=tipo, id=imdb), headers={"User-Agent": "Nyx"})
    with abrir(pedido, timeout=10, context=ssl.create_default_context()) as resposta:
        meta = json.load(resposta).get("meta") or {}
    dados = {"tipo": tipo, "poster_url": meta.get("poster") or ""}
    if tipo != "series":
        dados["filme"] = meta.get("name") or ""
        return dados
    partes = video_id.split(":")
    temporada, episodio = (int(partes[1]), int(partes[2])) if len(partes) == 3 else (None, None)
    dados.update(serie=meta.get("name") or "", temporada=temporada, episodio=episodio,
                 nome_episodio="")
    for video in meta.get("videos") or []:
        if video.get("season") == temporada and (video.get("episode") or video.get("number")) == episodio:
            dados["nome_episodio"] = video.get("name") or video.get("title") or ""
            break
    return dados


def baixar_poster(url, destino, abrir=urlopen):
    """Saves the poster next to the phone page (served locally, no outside link)."""
    if not url:
        return False
    pedido = Request(url, headers={"User-Agent": "Nyx"})
    with abrir(pedido, timeout=15, context=ssl.create_default_context()) as resposta:
        destino.write_bytes(resposta.read(5_000_000))
    return True


# Spoken name of each subtitle language, for the short sentence the Nyx says.
FALA_IDIOMA = {"pt": "português", "pt-br": "português", "portugues": "português",
               "en": "inglês", "ingles": "inglês", "es": "espanhol", "espanhol": "espanhol",
               "fr": "francês", "frances": "francês", "it": "italiano", "italiano": "italiano",
               "de": "alemão", "alemao": "alemão", "ja": "japonês", "japones": "japonês"}


def para_falar(falar, detalhes=()):
    """Tool answer in two parts: what the Nyx says, and technical details she only gives
    when the user asks (quality, addon, seeds, failed attempts)."""
    texto = "PARA FALAR: " + falar
    detalhes = [d.strip().rstrip(".") for d in detalhes if d and d.strip()]
    if detalhes:
        texto += " SÓ SE PEDIREM (não fale): " + "; ".join(detalhes) + "."
    return texto


def _frase_legenda(pedida, resultado):
    """', com legenda em português' when the player took the subtitle; otherwise says it
    was not found. Empty when no subtitle was asked."""
    if _sem_legenda(pedida):
        return ""
    nome = FALA_IDIOMA.get(_simples(pedida), pedida)
    if resultado.endswith("escolhida."):
        return f", com legenda em {nome}"
    return f", mas não achei legenda em {nome}"


MENU_LEGENDA = '[class*="subtitles-menu-container"]'


async def _menu_legenda_aberto(pagina):
    """True while the player's subtitle menu is on the screen."""
    return await pagina.locator(MENU_LEGENDA).count() > 0


async def _fechar_menu_legenda(pagina):
    """Closes the subtitle menu: clicking an item leaves it open over the video. The "s" key
    toggles it (Escape could leave full screen). Best effort, never raises."""
    try:
        for _ in range(2):
            if not await _menu_legenda_aberto(pagina):
                return
            await pagina.keyboard.press("s")
            await asyncio.sleep(0.6)
    except Exception:
        pass


MENU_AUDIO = '[class*="audio-menu"]'
LER_FAIXAS = """() => [...document.querySelectorAll('[class*="audio-menu"] [data-id]')].map(e => ({
    id: e.getAttribute('data-id'),
    lang: (e.querySelector('[class*="lang"]') || {}).innerText || '',
    label: (e.querySelector('[class*="label"]') || {}).innerText || e.title || '',
    selected: /(^|\\s)selected(\\s|$)/.test(e.className) }))"""
FAIXA_PT = re.compile(r"\b(portugu\w*|por|pt|pt-br|dublado|br|brazil\w*|brasil\w*)\b")
FAIXA_EN = re.compile(r"\b(english|ingles|eng|en)\b")


def escolher_faixa(faixas, pedido):
    """(track, identified) for the asked language ("en" or "pt"), or (None, False). An English
    request also takes the only track not marked as Portuguese (identified=False)."""
    def texto(f):
        return _simples(f"{f.get('lang', '')} {f.get('label', '')}")
    marca = FAIXA_EN if pedido == "en" else FAIXA_PT
    certas = [f for f in faixas if marca.search(texto(f))]
    if certas:
        return next((f for f in certas if f.get("selected")), certas[0]), True
    if pedido == "en":
        outras = [f for f in faixas if not FAIXA_PT.search(texto(f))]
        if len(outras) == 1 and len(faixas) > 1:
            return outras[0], False
    return None, False


def _sem_legenda(idioma):
    return _simples(idioma or "") in ("", "nenhuma", "sem", "sem legenda", "nao", "none", "off")


def _simples(texto):
    import unicodedata
    texto = unicodedata.normalize("NFKD", str(texto).lower()).encode("ascii", "ignore").decode()
    return texto.strip()


def resultados_da_busca(brutos):
    """Picks the titles of the search page from the links read on it. Stremio keeps other
    routes (the Board) mounted but hidden, so only visible links count, and movie links now
    carry the video id (#/detail/movie/<id>/<id>) besides the plain #/detail/<tipo>/<id>."""
    vistos, itens = set(), []
    for b in brutos:
        if not b.get("visivel", True):
            continue
        partes = (b.get("href") or "").strip("#/").split("/")
        if len(partes) not in (3, 4) or partes[0] != "detail" or not partes[2]:
            continue
        chave = (partes[1], partes[2])
        if chave in vistos:
            continue
        vistos.add(chave)
        itens.append({"nome": b.get("nome", ""), "href": "#/detail/" + "/".join(chave)})
    return itens


# ---------- the page ----------

class Stremio:
    def __init__(self):
        self.motor = self.browser = self.pagina = None
        self.porta = None
        self.fontes = []          # last listing, index -> summary
        self.video = None         # (tipo, id, video id) of the open title/episode
        self.consulta = ""
        self.resultados = []      # last search: (name, tipo, id)
        self.pedido_legenda = ""  # subtitle language asked for the open title
        self.pedido_audio = ""    # spoken language asked for it ("en", "pt" or "")
        self._addons = None       # installed addons, read from the Stremio profile
        self.por_addon, self.falhas_addons = {}, []
        self.externas = []        # paid services the title page links to (not playable here)
        self.tarefa = None

    async def _conectar(self):
        if self.browser and self.browser.is_connected() and self.pagina and not self.pagina.is_closed():
            return self.pagina
        porta = PORTA_APP if escutando(PORTA_APP) else PORTA_WEB if escutando(PORTA_WEB) else None
        abriu = not porta
        if abriu:                        # closed: open it now, hidden, instead of asking the user
            await asyncio.to_thread(abrir_stremio, pasta(criar=True), 20, True)
            porta = PORTA_WEB
            await asyncio.sleep(3)           # Stremio Web loads its page after the port opens
        from playwright.async_api import async_playwright
        self.motor = self.motor or await async_playwright().start()
        # Never browser.close(): over CDP it could close the user's app.
        self.browser = await self.motor.chromium.connect_over_cdp(f"http://127.0.0.1:{porta}",
                                                                  timeout=4000)
        paginas = []
        for _ in range(20):                  # a freshly opened window may still be loading
            paginas = [p for c in self.browser.contexts for p in c.pages if "stremio" in p.url]
            if paginas:
                break
            await asyncio.sleep(0.5)
        if not paginas:
            raise RuntimeError("Conectei, mas não achei a página do Stremio.")
        self.pagina, self.porta = paginas[-1], porta
        if abriu:
            await self.janela("minimized")
        return self.pagina

    async def janela(self, estado=None):
        """Reads (and with estado, sets) the window state over CDP: "minimized", "normal",
        "maximized". A window the Nyx opened off the screen is brought back first."""
        cdp = await self.pagina.context.new_cdp_session(self.pagina)
        try:
            janela = await cdp.send("Browser.getWindowForTarget")
            atual = janela["bounds"]
            if estado in ("normal", "maximized"):
                if atual.get("windowState") != "normal":
                    await cdp.send("Browser.setWindowBounds", {"windowId": janela["windowId"],
                                                               "bounds": {"windowState": "normal"}})
                if atual.get("left", 0) <= FORA_DA_TELA // 2:          # still off the screen
                    await cdp.send("Browser.setWindowBounds", {
                        "windowId": janela["windowId"],
                        "bounds": {"left": LUGAR[0], "top": LUGAR[1], "width": 1280,
                                   "height": 760}})
            if estado:
                await cdp.send("Browser.setWindowBounds", {"windowId": janela["windowId"],
                                                           "bounds": {"windowState": estado}})
            return estado or atual.get("windowState", "")
        finally:
            await cdp.detach()

    async def mostrar(self):
        """Shows the window to play on the PC: restored, maximized and in front.
        A window the user left visible keeps its size; only a hidden one is maximized."""
        try:
            estado = await self.janela()
            cdp = await self.pagina.context.new_cdp_session(self.pagina)
            try:
                bounds = (await cdp.send("Browser.getWindowForTarget"))["bounds"]
            finally:
                await cdp.detach()
            escondida = estado == "minimized" or bounds.get("left", 0) <= FORA_DA_TELA // 2
            if escondida:
                await self.janela("maximized")
            await self.pagina.bring_to_front()
            await asyncio.to_thread(trazer_para_frente, self.porta)
        except Exception as erro:            # playing matters more than the window
            registrar("mostrar", f"FALHOU {type(erro).__name__}: {erro}")

    @property
    def no_navegador(self):
        return self.porta == PORTA_WEB

    async def _rota(self, rota, forcar=False):
        pagina = await self._conectar()
        if "#/player" in pagina.url and not forcar:
            raise RuntimeError("Tem um vídeo aberto no player. Pergunte se pode sair dele "
                               "(forcar = true).")
        await pagina.evaluate("h => { location.hash = h; }", rota.lstrip("#"))
        await asyncio.sleep(1.5)
        return pagina

    async def tela(self):
        pagina = await self._conectar()
        url = pagina.url
        if "#/player" in url:
            info = await pagina.evaluate("""() => { const v = document.querySelector('video');
                return { v: v ? {p: v.paused, t: Math.round(v.currentTime), e: !!v.error} : null,
                         txt: document.body.innerText.slice(0, 200).replace(/\\s+/g, ' ') }; }""")
            v = info["v"]
            if v:
                estado = "COM ERRO" if v["e"] else "PAUSADO" if v["p"] else "TOCANDO"
                return f"Player: vídeo {estado} em {v['t']} s."
            return f"Player aberto. Texto: {info['txt']}"
        if "#/detail" in url:
            n = await pagina.locator(FONTE).count()
            return f"Página do título, {n} fontes na tela, nada tocando."
        if "#/search" in url:
            return "Página de busca."
        return "Página " + (url.split("#", 1)[1] if "#" in url else "/")

    async def status(self):
        s = situacao()
        partes = ["app do PC aberto" if s["app"] else "Stremio Web aberto" if s["web"]
                  else "Stremio fechado",
                  "servidor de vídeo ligado" if s["server"] else "servidor de vídeo DESLIGADO",
                  "ponto de entrada (celulares) ligado" if s["hub"]
                  else "ponto de entrada (celulares) desligado"]
        if s["app"] or s["web"]:
            try:
                partes.append(await self.tela())
            except Exception as erro:
                partes.append(f"não consegui ler a tela: {erro}")
        return "; ".join(partes)

    async def buscar(self, texto, forcar=False):
        texto = re.sub(r"(?i)\bS\d+\s*E\d+\b|\b(temporada|season|epis[oó]dio|episode|ep)\s*\d+",
                       "", texto)
        texto = " ".join(texto.split())
        if not texto:
            return "Diga o título."
        self.consulta = texto
        pagina = await self._rota("#/search?search=" + quote(texto), forcar)
        # a year ("It Ends with Us 2024") is never in the name shown
        palavras = [p for p in texto.lower().split()
                    if len(p) > 1 and not re.fullmatch(r"(19|20)\d\d", p)]
        achados = []
        for tentativa in range(10):
            brutos = await pagina.evaluate("""() => {
                const raiz = document.querySelector('[class*="search-container"]') || document;
                return [...raiz.querySelectorAll('a[title][href*="/detail/"]')]
                  .map(a => ({nome: a.title, href: a.getAttribute('href'),
                              visivel: a.getClientRects().length > 0})); }""")
            itens = resultados_da_busca(brutos)
            achados = [i for i in itens if all(p in i["nome"].lower() for p in palavras)]
            if achados:
                break
            if itens and tentativa >= 3:     # results of an older search may still be on screen
                achados = itens
                break
            await asyncio.sleep(1.5)
        if not achados:
            return (f'Nada para "{texto}". O catálogo usa o nome original em inglês: '
                    "tente de novo com ele.")
        linhas, self.resultados = [], []
        for item in achados[:8]:
            partes = item["href"].strip("#/").split("/")   # detail/<tipo>/<id>
            if len(partes) >= 3:
                partes[2] = unquote(partes[2])      # other catalogs use ids like "cs:123"
                self.resultados.append((item["nome"], partes[1], partes[2]))
                linhas.append(f"{item['nome']} ({partes[1]}, id {partes[2]})")
        return "Resultados: " + "; ".join(linhas)

    async def abrir_titulo(self, video_id, tipo, temporada=None, episodio=None, forcar=False):
        if not re.fullmatch(r"[\w.:-]+", video_id or ""):
            return "Use o id que veio de buscar."
        if tipo == "series" and not re.fullmatch(r"tt\d+", video_id):
            return "Essa série não é do catálogo principal (id tt...): não sei abrir o episódio."
        if tipo == "series":
            if not (temporada and episodio):
                return "Em série, pergunte a temporada e o episódio antes."
            alvo = f"{video_id}:{temporada}:{episodio}"
            rota = f"#/detail/series/{video_id}/{quote(alvo, safe='')}"
        else:
            tipo, alvo = "movie", video_id
            rota = f"#/detail/movie/{quote(video_id, safe='')}/{quote(video_id, safe='')}"
        await self._rota(rota, forcar)
        self.video, self.fontes = (tipo, video_id, alvo), []
        return "Aberto. Agora use fontes."

    async def addons(self):
        """Installed addons, from Stremio's own profile (localStorage). The account key is
        never read; addon settings stay in memory."""
        if self._addons is None:
            pagina = await self._conectar()
            lista = await pagina.evaluate("""() => { try {
                return JSON.parse(localStorage.getItem('profile')).addons.map(
                    a => ({transportUrl: a.transportUrl, manifest: a.manifest}));
              } catch (e) { return []; } }""")
            self._addons = addons_do_perfil(lista)
        return self._addons

    def _nome_do_addon(self, href):
        partes = href.split("#/player/", 1)[1].split("/") if "#/player/" in href else []
        if len(partes) > 1:
            transporte = unquote(partes[1])
            for addon in self._addons or []:
                if addon["transporte"] == transporte:
                    return addon["nome"]
        return ""

    def _mudar_video(self, video):
        """The open title changed: what was asked for the other one no longer applies."""
        if video:
            if self.video and tuple(video) != tuple(self.video):
                self.pedido_legenda = self.pedido_audio = ""
            self.video = tuple(video)

    def _retomar(self):
        """Title and languages asked, kept on disk: another process of the Nyx (next wake
        call, chat) goes on from them. No links or addon settings are saved."""
        if self.video:
            return
        try:
            arquivo = pasta() / "session.json"
            if time.time() - arquivo.stat().st_mtime > 12 * 3600:
                return
            dados = json.loads(arquivo.read_text(encoding="utf-8"))
            self.video = tuple(dados["video"]) if dados.get("video") else None
            self.pedido_legenda = self.pedido_legenda or str(dados.get("subtitle", ""))
            self.pedido_audio = self.pedido_audio or str(dados.get("audio", ""))
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass

    def _salvar(self):
        if not self.video:
            return
        try:
            (pasta(criar=True) / "session.json").write_text(json.dumps(
                {"video": list(self.video), "subtitle": self.pedido_legenda,
                 "audio": self.pedido_audio}), encoding="utf-8")
        except OSError as erro:
            logging.warning("Could not save the Stremio session: %r", erro)

    async def _ler_fontes(self):
        addons = await self.addons()
        self._mudar_video(video_da_rota(self.pagina.url if self.pagina else ""))
        consulta = None
        if self.video:
            consulta = asyncio.ensure_future(asyncio.to_thread(
                consultar_addons, addons, "stream", self.video[0], self.video[2]))
        da_pagina = await self._ler_da_pagina()
        dos_addons, self.falhas_addons = (await consulta) if consulta else ({}, [])
        fontes = juntar_fontes(da_pagina, dos_addons)
        self.por_addon = {}
        for f in fontes:
            self.por_addon[f["addon"] or "?"] = self.por_addon.get(f["addon"] or "?", 0) + 1
        return fontes

    async def _ler_da_pagina(self):
        pagina = await self._conectar()
        anterior, estavel = -1, 0
        for _ in range(20):                # sources arrive addon by addon: wait until stable
            n = await pagina.locator(FONTE).count()
            estavel = estavel + 1 if n == anterior and n > 0 else 0
            if estavel >= 2:
                break
            anterior = n
            await asyncio.sleep(1)
        hrefs = await pagina.evaluate(
            "s => [...document.querySelectorAll(s)].map(a => a.getAttribute('href') || '')", FONTE)
        achadas, externas = [], set()
        for href in hrefs:
            stream = decodificar_fonte(href)
            if stream:
                achadas.append((href, stream, self._nome_do_addon(href)))
            elif nome_do_servico(href):
                externas.add(nome_do_servico(href))
        self.externas = sorted(externas)      # paid services the page only links to
        return achadas

    async def _sem_conta(self):
        """True when this Stremio has no signed-in account (only the key's presence is read)."""
        try:
            pagina = await self._conectar()
            return not await pagina.evaluate("""() => { try {
                const p = JSON.parse(localStorage.getItem('profile'));
                return !!(p && p.auth && p.auth.key); } catch (e) { return false; } }""")
        except Exception:
            return False

    async def _frase_sem_fontes(self, nome):
        return frase_sem_fontes(nome, self.externas, await self._sem_conta())

    async def listar_fontes(self, legenda="", audio=""):
        self.fontes = await self._ler_fontes()
        # Empty = not said again: keeps what was asked for this title.
        legenda = self.pedido_legenda = legenda or self.pedido_legenda
        self.pedido_audio = audio_pedido(audio) or self.pedido_audio
        if not self.fontes:
            frase = await self._frase_sem_fontes(None)
            if self.externas or "sem conta" in frase:
                return para_falar(frase)
            return "Nenhuma fonte nesta página. Em série, abra o episódio antes."
        contagem = ", ".join(f"{n} {q}" for n, q in sorted(self.por_addon.items(),
                                                           key=lambda x: -x[1]))
        partes = [f"{len(self.fontes)} fontes ({contagem})."]
        if self.falhas_addons:
            partes.append("Sem resposta: " + ", ".join(n for n, _ in self.falhas_addons) + ".")
        partes.append(lista_de_fontes(self.fontes))
        partes.append("Quem escolhe é a pessoa: não recomende nem escolha uma por conta própria.")
        if self.no_navegador:
            partes.append("No navegador, x265 não toca.")
        if legenda and self.video:
            try:
                codigo, _ = await asyncio.to_thread(legendas_disponiveis, self.video[0],
                                                    self.video[2], legenda, urlopen,
                                                    self._addons)
                partes.append(f"Legenda {legenda}: " + ("tem." if codigo else "não achei."))
            except Exception as erro:
                partes.append(f"Não consegui conferir a legenda: {erro}")
        return " ".join(partes)

    def _fonte(self, alvo):
        if not self.fontes:
            raise RuntimeError("Liste as fontes antes (ação fontes).")
        try:
            numero = int(str(alvo).strip())
        except ValueError:
            raise RuntimeError("alvo = número da fonte, da lista de fontes.")
        for f in self.fontes:
            if f["indice"] == numero:
                return f
        raise RuntimeError("Esse número não está na lista de fontes.")

    async def _tocar_e_conferir(self, fonte, segundos=35):
        """Opens the source in the player and waits until the video advances.
        (True, "") when it plays; (False, reason) on decode error, no peers or timeout."""
        if not fonte.get("href"):
            return False, "essa fonte só vale para o celular (a página não a mostrou)"
        pagina = await self._conectar()
        await self.mostrar()                 # the only moment the window appears
        await pagina.evaluate("h => { location.hash = h; }", fonte["href"].lstrip("#"))
        sem_pares = 0
        for segundo in range(1, segundos + 1):
            await asyncio.sleep(1)
            try:
                video = await pagina.evaluate("""() => { const v = document.querySelector('video');
                    return v ? {t: v.currentTime, e: v.error ? 1 : 0} : null; }""")
            except Exception:                # the page is still swapping routes
                video = None
            if video and video["e"]:
                return False, "erro ao decodificar"
            if video and video["t"] > 0.5:
                return True, ""
            if fonte["infoHash"] and segundo >= 12 and segundo % 4 == 0:
                try:
                    pares = await asyncio.to_thread(_pares, fonte["infoHash"])
                except Exception:
                    pares = None
                sem_pares = sem_pares + 1 if pares == 0 else 0
                if sem_pares >= 2:
                    return False, "sem peers"
        return False, f"não começou em {segundos} s"

    def _sem_o_audio_pedido(self, fonte):
        """Sentence to ask before playing a source without the language asked, or ""."""
        audio = fonte.get("audio")
        if self.pedido_audio == "en" and audio in ("dublado", "outro"):
            motivo = "é dublada, sem inglês" if audio == "dublado" else "está em outro idioma"
            return f"Essa {motivo}. Quer essa mesmo ou outra?"
        if self.pedido_audio == "pt" and audio in ("original", "outro"):
            return "Essa não tem áudio em português. Quer essa mesmo ou outra?"
        return ""

    async def tocar(self, alvo, forcar=False):
        fonte = self._fonte(alvo)
        pergunta = self._sem_o_audio_pedido(fonte)
        if pergunta and not forcar:
            servem = [str(f["indice"]) for f in self.fontes
                      if f.get("href") and not self._sem_o_audio_pedido(f)]
            return para_falar(pergunta, ["fonte " + frase_fonte(fonte),
                                         "com o áudio pedido: " + (", ".join(servem) or "nenhuma")])
        tocou, motivo = await self._tocar_e_conferir(fonte)
        if not tocou:
            return para_falar("Essa fonte não funcionou. Quer tentar outra?",
                            [f"fonte {fonte['indice']}: {motivo}"])
        detalhes = ["fonte " + frase_fonte(fonte)]
        sobre_legenda = ""
        if self.pedido_legenda and not _sem_legenda(self.pedido_legenda):
            resultado = await self.legenda(self.pedido_legenda)
            sobre_legenda = _frase_legenda(self.pedido_legenda, resultado)
            detalhes.append(resultado)
        detalhes.append(await self._sincronizar(fonte))
        aviso = ""
        if self.pedido_audio:
            dupla = fonte.get("audio") == "dual"
            status, frase = await self.trocar_audio(self.pedido_audio, 5 if dupla else 2)
            detalhes.append(frase)
            if status == "guess" or dupla or status == "none":
                aviso = " " + frase
                outras = self._outras_fontes()
                if status not in ("ok", "guess") and outras:
                    aviso += f" Posso tocar a fonte {' ou '.join(outras)}, que só tem esse áudio."
        return para_falar(f"Pronto, tocando{sobre_legenda}.{aviso}", detalhes)

    async def assistir(self, alvo, tipo="movie", temporada=None, episodio=None,
                       legenda="", audio=""):
        """Search and open the title. The person picks the source (then tocar plays it)."""
        alvo = (alvo or "").strip()
        if tipo == "series" and not (temporada and episodio):
            return "Falta a temporada e o episódio."
        if re.fullmatch(r"tt\d+|\w+:[\w.:-]+", alvo):
            imdb, nome = alvo, ""
        else:
            resposta = await self.buscar(alvo, forcar=True)
            candidatos = [r for r in self.resultados if r[1] == tipo] or self.resultados
            if not candidatos:
                return resposta
            exatos = [r for r in candidatos if _simples(r[0]) == _simples(self.consulta)]
            if not exatos and len(candidatos) > 1:
                return ("Achei títulos parecidos, pergunte qual e chame assistir com o id: "
                        + "; ".join(f"{n} ({t}, id {i})" for n, t, i in candidatos[:5]))
            nome, tipo, imdb = (exatos or candidatos)[0]
        aberto = await self.abrir_titulo(imdb, tipo, temporada, episodio, forcar=True)
        if not aberto.startswith("Aberto"):
            return aberto
        self.fontes = await self._ler_fontes()
        self.pedido_legenda, self.pedido_audio = legenda, audio_pedido(audio)
        if not self.fontes:
            return para_falar(await self._frase_sem_fontes(nome))
        await self.mostrar()                 # the person picks the source on screen
        if tipo == "series" and nome:
            nome += f", temporada {temporada}, episódio {episodio}"
        return para_falar(f"Abri {nome or 'o título'}. Escolha a fonte na tela ou diga o número.",
                          [lista_de_fontes(self.fontes)])

    async def _sincronizar(self, fonte):
        """Keeps the phone page on what plays on the PC. Never fails the playback."""
        try:
            await self._preparar_celular(fonte, "", self.pedido_legenda)
            return "Pronto para transmitir."
        except Exception as erro:
            return f"Não preparei a transmissão: {erro}."

    async def legenda(self, idioma):
        pagina = await self._conectar()
        if "#/player" not in pagina.url:
            return "Só funciona com o player aberto."
        codigos = IDIOMAS.get(_simples(idioma), [])
        nomes = [NOMES_LEGENDA[c] for c in codigos if c in NOMES_LEGENDA] or [idioma]
        if not await _menu_legenda_aberto(pagina):
            await pagina.keyboard.press("s")
            await asyncio.sleep(1)
        try:
            for nome in nomes:
                item = pagina.get_by_text(nome, exact=True)
                if await item.count():
                    await item.first.click(timeout=4000)
                    return f"Legenda {nome} escolhida."
            return f"Não achei legenda {nomes[0]} no menu do player."
        finally:
            await _fechar_menu_legenda(pagina)

    async def trocar_audio(self, pedido, tentativas=5):
        """Picks the audio track in the player's "Audio Tracks" menu and reads it back.
        (status, sentence): status "ok", "guess" (unlabeled track), "none" (no track in that
        language), "hidden" (the player listed no tracks) or "failed"."""
        pagina = await self._conectar()
        nome = "inglês" if pedido == "en" else "português"
        faixas = []
        try:
            for _ in range(tentativas):          # tracks show up a little after the video
                if not await pagina.locator(MENU_AUDIO).count():
                    await pagina.keyboard.press("a")
                await asyncio.sleep(1)
                faixas = await pagina.evaluate(LER_FAIXAS)
                if faixas:
                    break
            if not faixas:
                return "hidden", "O player não mostrou as faixas de áudio."
            faixa, certa = escolher_faixa(faixas, pedido)
            lista = "; ".join(f"{f['lang']} / {f['label']}" for f in faixas)
            registrar("audio", f"faixas: {lista}")
            if not faixa:
                return "none", f"Essa fonte não tem faixa em {nome} que eu reconheça."
            if not faixa["selected"]:
                await pagina.locator(f'{MENU_AUDIO} [data-id="{faixa["id"]}"]').click(timeout=4000)
                await asyncio.sleep(1)
                if not await pagina.locator(MENU_AUDIO).count():
                    await pagina.keyboard.press("a")
                    await asyncio.sleep(1)
                depois = await pagina.evaluate(LER_FAIXAS)
                if not any(f["id"] == faixa["id"] and f["selected"] for f in depois):
                    return "failed", "Tentei trocar o áudio, mas o player não confirmou."
            if certa:
                return "ok", f"O áudio está em {nome}."
            return "guess", ("Coloquei a faixa que não é a portuguesa. Ela vem sem idioma marcado: "
                             "confira se é inglês.")
        except Exception as erro:
            registrar("audio", f"FALHOU {type(erro).__name__}: {erro}")
            return "failed", "Não consegui trocar o áudio."
        finally:
            try:
                if await pagina.locator(MENU_AUDIO).count():
                    await pagina.keyboard.press("a")
            except Exception:
                pass

    def _outras_fontes(self):
        """Numbers of the playable sources whose only audio fits what was asked."""
        serve = "original" if self.pedido_audio == "en" else "dublado"
        return [str(f["indice"]) for f in self.fontes
                if f.get("href") and f.get("audio") == serve][:3]

    async def audio(self, idioma):
        pedido = audio_pedido(idioma) or self.pedido_audio
        if not pedido:
            return "Diga o idioma do áudio."
        self.pedido_audio = pedido
        pagina = await self._conectar()
        if "#/player" not in pagina.url:
            return "Só funciona com o player aberto."
        status, frase = await self.trocar_audio(pedido)
        outras = self._outras_fontes()
        if status not in ("ok", "guess") and outras:
            frase += f" Posso tocar a fonte {' ou '.join(outras)}, que só tem esse áudio."
        return para_falar(frase)

    async def tecla(self, tecla):
        pagina = await self._conectar()
        if "#/player" not in pagina.url:
            return "Teclas só funcionam no player."
        await pagina.keyboard.press(tecla)
        await asyncio.sleep(1)
        return f"Tecla {tecla} enviada. {await self.tela()}"

    async def voltar(self, forcar=False):
        pagina = await self._conectar()
        if "#/player" in pagina.url and not forcar:
            return "Isso fecha o vídeo. Pergunte antes (forcar = true)."
        await pagina.go_back()
        await asyncio.sleep(2)
        return await self.tela()

    async def celular(self, alvo, titulo="", legenda="", aparelho=""):
        fonte = self._fonte(alvo)
        if fonte.get("externo"):
            return "Essa fonte abre outro aplicativo ou site; não dá para mandar para o celular."
        dados = await self._preparar_celular(fonte, titulo, legenda)
        import devices
        if not any(d["kind"] == "browser" for d in devices.load()["devices"]):
            abrir_janela_qr()
            return para_falar("Primeiro preciso parear o celular. Abri no PC a tela com o QR code: "
                              "leia com o celular e dê um nome a ele. Depois peça de novo.",
                              [f"preparado: {dados['titulo']}"])
        return await self.transmitir(aparelho or "celular", pausar_pc=False)

    async def _preparar_celular(self, fonte, titulo, legenda):
        """Writes the current title (current.json): what transmitir sends to a device."""
        raiz = pasta(criar=True)
        ip = await asyncio.to_thread(ip_da_rede_local)
        base = f"http://{ip}:{PORTA_STREAM}"
        dados = {"titulo": titulo or fonte["nome"], "video": video_do_celular(fonte, base),
                 "legenda": ""}
        if _sem_legenda(legenda):
            legenda = ""
        aviso, codigo = "", None
        if legenda and self.video:
            codigo, url = await asyncio.to_thread(legendas_disponiveis, self.video[0],
                                                  self.video[2], legenda, urlopen, self._addons)
            if url:
                dados["legenda"] = f"{base}/subtitles.srt?from={quote(url, safe='')}"
            else:
                aviso = f" Não achei legenda {legenda}."
        if dados["legenda"]:
            dados["legenda_idioma"] = codigo
        dados["audio"] = fonte.get("audio", "")
        if self.video:
            try:
                extra = await asyncio.to_thread(metadados, self.video[0], self.video[1],
                                                self.video[2])
                extra.pop("poster_url", "")
                dados.update(extra)
                if not titulo:
                    dados["titulo"] = extra.get("serie") or extra.get("filme") or dados["titulo"]
            except Exception as erro:            # the screen still works with the title only
                aviso += f" Sem detalhes do título: {erro}."
        destino = arquivo_atual(raiz)
        destino.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
        if usou_pagina_antiga(raiz):
            try:                                 # old shortcuts: show where the page went
                await asyncio.to_thread(ligar_servidor_celular, raiz)
            except Exception as erro:
                registrar("celular", f"endereço antigo não subiu: {erro}")
        if aviso:
            dados["aviso"] = aviso.strip()
        return dados

    async def executar(self, acao, alvo="", tipo="movie", temporada=None, episodio=None,
                       audio="", legenda="", titulo="", forcar=False, aparelho=""):
        raiz = pasta(criar=True)
        self._retomar()
        try:
            return await self._executar(raiz, acao, alvo, tipo, temporada, episodio, audio,
                                        legenda, titulo, forcar, aparelho)
        finally:
            self._salvar()

    async def _executar(self, raiz, acao, alvo, tipo, temporada, episodio, audio, legenda,
                        titulo, forcar, aparelho):
        if acao == "assistir":
            return await self.assistir(alvo, tipo, temporada, episodio, legenda, audio)
        if acao == "status":
            return await self.status()
        if acao == "abrir":
            return await asyncio.to_thread(abrir_stremio, raiz, 20, True)
        if acao == "buscar":
            return await self.buscar(alvo, forcar)
        if acao == "abrir_titulo":
            return await self.abrir_titulo(alvo.strip(), tipo, temporada, episodio, forcar)
        if acao == "fontes":
            return await self.listar_fontes(legenda, audio)
        if acao == "tocar":
            return await self.tocar(alvo, forcar)
        if acao == "legenda":
            idioma = alvo or legenda
            resultado = await self.legenda(idioma)
            if resultado.endswith("escolhida."):      # chosen by hand: the TV gets it too
                self.pedido_legenda = idioma
                await self._sincronizar_player()
            return resultado
        if acao == "audio":
            return await self.audio(alvo or audio)
        if acao == "tecla":
            return await self.tecla(alvo)
        if acao == "celular":
            return await self.celular(alvo, titulo, legenda, aparelho)
        if acao == "voltar":
            return await self.voltar(forcar)
        if acao == "transmitir":
            return await self.transmitir(alvo)
        if acao == "transmissao":
            return await self.transmissao(alvo)
        if acao == "dispositivos":
            return await self.dispositivos()
        return "Ação desconhecida."

    # ---------- casting to a device (devices.py, cast.py, the hub) ----------

    async def _quem_esta_ligado(self, dados):
        """{id: online}. Phones: the hub's open pages; TVs: a short probe."""
        import call_server
        import devices
        resposta = await asyncio.to_thread(call_server.cast_request, "receivers")
        celulares = (resposta or {}).get("online") or []
        return await asyncio.to_thread(devices.check_online, dados, celulares)

    async def _procurar(self, dados):
        """Searches the network and adds new TVs to the list (a few seconds)."""
        import devices
        try:
            ip = await asyncio.to_thread(ip_da_rede_local)
        except Exception:
            ip = None
        achados = await asyncio.to_thread(devices.search, ip)
        devices.merge(dados, achados)
        return achados

    async def dispositivos(self):
        import devices
        dados = devices.load()
        if not dados["devices"]:
            await self._procurar(dados)
        ligados = await self._quem_esta_ligado(dados)
        devices.save(dados)
        if not dados["devices"]:
            return para_falar(devices.message({"reason": "none"}, "", dados), _sem_chromecast())
        partes = [d["name"] + ("" if ligados.get(d["id"]) else " (desligado)")
                  for d in dados["devices"]]
        return para_falar("Conheço: " + ", ".join(partes) + ".",
                          [f"{d['name']}: {devices.KINDS.get(d['kind'], d['kind'])} "
                           f"{d.get('model', '')}".strip() for d in dados["devices"]]
                          + _sem_chromecast())

    def _atual(self):
        raiz = pasta()
        try:
            return json.loads(arquivo_atual(raiz).read_text(encoding="utf-8")) if raiz else {}
        except (OSError, ValueError):
            return {}

    async def _sincronizar_player(self):
        """A source the person clicked on screen becomes the current title too."""
        estado = situacao()
        if not (estado["app"] or estado["web"]):
            return
        try:
            pagina = await self._conectar()
            stream = decodificar_fonte(pagina.url)
            if not stream:
                return
            self._mudar_video(video_da_rota(pagina.url))
            fonte = resumir_fonte(stream)
            ip = await asyncio.to_thread(ip_da_rede_local)
            atual = self._atual()
            pedida = self.pedido_legenda
            codigos = IDIOMAS.get(_simples(pedida), [])
            sem_a_legenda = not _sem_legenda(pedida) and (
                not atual.get("legenda")
                or bool(codigos) and atual.get("legenda_idioma") not in codigos)
            if sem_a_legenda or video_do_celular(
                    fonte, f"http://{ip}:{PORTA_STREAM}") != atual.get("video"):
                await self._preparar_celular(fonte, "", self.pedido_legenda)
        except Exception as erro:            # keeps what was prepared before
            registrar("transmitir", f"não li o player: {erro}")

    async def transmitir(self, alvo="", pausar_pc=True):
        import devices
        if pausar_pc:                        # False: "celular" just prepared its own source
            await self._sincronizar_player()
        atual = self._atual()
        if not atual.get("video"):
            return para_falar("Não tem nada tocando para transmitir. O que quer assistir?")
        if ":11470" in atual["video"] \
                and not escutando(PORTA_STREAM):
            return para_falar("O servidor de vídeo do Stremio está desligado. Abra o Stremio no PC.")
        dados = devices.load()
        ligados = await self._quem_esta_ligado(dados)
        escolha = devices.resolve(dados, alvo, ligados)
        tipos, _ = devices.wanted(alvo)
        if escolha.get("reason") in ("none", "not_found", "offline") and tipos != {"browser"}:
            await self._procurar(dados)          # a new TV, or one that changed address
            ligados = await self._quem_esta_ligado(dados)
            escolha = devices.resolve(dados, alvo, ligados)
        devices.save(dados)
        aparelho = escolha.get("device")
        if not aparelho:
            return para_falar(devices.message(escolha, alvo, dados))
        try:
            detalhes = await self._enviar(aparelho, atual)
        except Exception as erro:
            registrar("transmitir", f"{aparelho['kind']}: {erro}")
            if aparelho["kind"] == "browser":
                return para_falar(devices.offline_hint(aparelho), [str(erro)])
            return para_falar(f"{aparelho['name']} não aceitou o vídeo. Veja se está ligada e no "
                              "mesmo Wi-Fi; se continuar, procure novos dispositivos no painel.",
                              [str(erro)])
        dados["last"] = aparelho["id"]
        devices.save(dados)
        if pausar_pc:
            try:                                  # the device plays now; the PC would play twice
                pagina = await self._conectar()
                if "#/player" in pagina.url:
                    await pagina.evaluate("() => { const v = document.querySelector('video'); "
                                          "if (v) v.pause(); }")
            except Exception as erro:
                registrar("transmitir", f"não pausei o PC: {erro}")
        fala = f"Pronto, mandei para {aparelho['name']}."
        if aparelho["kind"] == "browser":
            fala += " Se não começar sozinho, toque em Tocar no celular."
        if not _sem_legenda(self.pedido_legenda) and not atual.get("legenda"):
            fala += " Foi sem a legenda: não consegui incluir."
        if self.pedido_audio == "en" and atual.get("audio") == "dual":
            fala += " Se vier dublado, troque o áudio no aparelho."
        return para_falar(fala, detalhes)

    async def _enviar(self, aparelho, atual):
        """Sends current.json to one device. Returns details for "SÓ SE PEDIREM"."""
        import call_server
        import cast
        import media_link
        hub = await asyncio.to_thread(call_server.server_status)
        titulo = atual.get("titulo") or "Stremio"
        if atual.get("temporada") and atual.get("episodio"):
            titulo += f" T{atual['temporada']}E{atual['episodio']}"
        if aparelho["kind"] == "browser":
            if not hub:
                raise RuntimeError("o ponto de entrada da Nyx (rede de casa) está desligado: "
                                   "ligue em Painel > Criar outro ponto de entrada")
            chave = media_link.key_from_token(await asyncio.to_thread(call_server.load_token))
            links = media_link.links(chave, atual)
            mime = await asyncio.to_thread(cast.tipo_do_video, atual["video"])
            mensagem = {"type": "play", "title": titulo, "video": links["video"],
                        "hls": links["hls"], "subtitle": links["subtitle_vtt"],
                        "language": cast.IDIOMA_BCP47.get(atual.get("legenda_idioma"), "pt-BR"),
                        "mime": mime, "media_port": call_server.MEDIA_PORT}
            resposta = await asyncio.to_thread(call_server.cast_request, "send",
                                               {"id": aparelho["id"], "message": mensagem})
            if not resposta or not resposta.get("ok"):
                raise RuntimeError("a página do celular está fechada")
            return ["celular pelo hub, links assinados (6 h)"]
        links, como = None, "link direto do Stremio (porta 11470, sem proteção)"
        if hub and hub.get("lan"):
            try:
                ip = await asyncio.to_thread(ip_da_rede_local)
            except Exception:
                ip = hub["lan"][0]
            ip = ip if ip in hub["lan"] else hub["lan"][0]
            if await asyncio.to_thread(call_server.media_firewall_ready):
                chave = media_link.key_from_token(await asyncio.to_thread(call_server.load_token))
                links = media_link.links(chave, atual, f"http://{ip}:{call_server.MEDIA_PORT}")
                como = "link assinado pelo hub (6 h)"
        midia = await asyncio.to_thread(cast.midia_do_atual, atual, urlopen, links)
        await asyncio.to_thread(cast.enviar, aparelho, midia)
        detalhes = [f"{devices_label(aparelho)} {aparelho.get('model', '')}".strip(), como,
                    "legenda junto" if midia.get("legenda") else "sem legenda"]
        if not links:
            detalhes.append("Se a TV não tocar: liberar a porta 11470 no Firewall do Windows, "
                            "ou ligar o ponto de entrada e liberar o Firewall de novo no painel")
        return detalhes

    async def transmissao(self, acao):
        import call_server
        import cast
        import devices
        acao = _simples(acao)
        acao = {"pausa": "pausar", "pause": "pausar", "play": "continuar", "volta": "continuar",
                "retomar": "continuar", "stop": "parar", "para": "parar", "fechar": "parar",
                "encerrar": "parar"}.get(acao, acao)
        if acao not in ("pausar", "continuar", "parar"):
            return "alvo = pausar, continuar ou parar."
        dados = devices.load()
        aparelho = devices.find(dados, dados.get("last") or "")
        if not aparelho:
            return "Não estou transmitindo nada."
        if aparelho["kind"] == "browser":
            resposta = await asyncio.to_thread(call_server.cast_request, "send", {
                "id": aparelho["id"], "message": {"type": "control", "action": acao}})
            if not resposta or not resposta.get("ok"):
                return para_falar(devices.offline_hint(aparelho))
            nome = aparelho["name"]
        else:
            nome = await asyncio.to_thread(cast.controlar, aparelho, acao)
        return {"pausar": f"Pausado em {nome}.", "continuar": f"Continuando em {nome}.",
                "parar": f"Parei a transmissão em {nome}."}[acao]

    async def desligar(self):
        """Drops the connection without closing Stremio."""
        if self.motor:
            await self.motor.stop()
        self.motor = self.browser = self.pagina = None

    def parar(self):
        if self.tarefa:
            self.tarefa.cancel()

    def servidor(self):
        """'stremio' tool for Claude, running inside this process."""
        from claude_agent_sdk import create_sdk_mcp_server, tool

        @tool("stremio", DESCRICAO, ESQUEMA)
        async def stremio(argumentos):
            self.tarefa = asyncio.ensure_future(self.executar(**argumentos))
            try:
                await asyncio.wait([self.tarefa])
                if self.tarefa.cancelled():
                    return {"content": [{"type": "text", "text": "O usuário mandou parar."}],
                            "is_error": True}
                saida = self.tarefa.result()
                registrar(argumentos.get("acao", "?"), saida)
                return {"content": [{"type": "text", "text": saida}]}
            except Exception as erro:
                registrar(argumentos.get("acao", "?"), f"FALHOU {type(erro).__name__}: {erro}")
                return {"content": [{"type": "text", "text": f"Falhou: {erro}"[:600]}],
                        "is_error": True}

        return create_sdk_mcp_server("stremio", tools=[stremio])


def devices_label(aparelho):
    import devices
    return devices.KINDS.get(aparelho["kind"], aparelho["kind"])


def _sem_chromecast():
    import cast
    return [] if cast.tem_chromecast() else ["Chromecast indisponível: falta o pacote pychromecast"]


def video_do_celular(fonte, base):
    """Video address the phone can reach: torrents through the Stremio server; direct links as
    they are (a link to this PC's own address gets the home network address)."""
    if fonte.get("infoHash"):
        return f"{base}/{fonte['infoHash']}/{fonte.get('fileIdx') or 0}"
    if not fonte.get("url"):
        raise RuntimeError("a fonte não tem vídeo")
    return re.sub(r"^http://(127\.0\.0\.1|localhost)(?=[:/])", base.rsplit(":", 1)[0],
                  fonte["url"])


def _ler_stats(info_hash):
    url = f"http://127.0.0.1:{PORTA_STREAM}/{info_hash}/stats.json"
    with urlopen(url, timeout=5) as resposta:
        return json.load(resposta)


def _pares(info_hash):
    """Peers of a torrent in the streaming server, or None when unknown."""
    return _ler_stats(info_hash).get("peers")


def _stats(info_hash, _file_idx=None):
    dados = _ler_stats(info_hash)
    pares = dados.get("peers")
    velocidade = dados.get("downloadSpeed")
    if pares is None:
        return ""
    texto = f"{pares} peers"
    if velocidade:
        texto += f", {velocidade / 1_000_000:.1f} MB/s"
    return texto


def abrir_janela_qr():
    """Opens the panel's device window on "Parear celular" (QR code and short code)."""
    painel = Path(__file__).resolve().parent.parent / "Nyx-Panel.exe"
    if painel.is_file():
        subprocess.Popen([str(painel), "--tela", "devices-pair"],
                         creationflags=subprocess.DETACHED_PROCESS)


def disponivel():
    """The tool is on when Stremio is installed or a working folder exists."""
    return RUNTIME.is_file() or pasta() is not None
