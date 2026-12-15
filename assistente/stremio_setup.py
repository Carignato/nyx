"""Getting Stremio ready for the Nyx: install the desktop app, sign in, recommended addons.

Used by the Stremio window of the panel (panel_api.py). Nothing here is bundled: the Stremio
installer is downloaded from Stremio's own site, checked (host, Authenticode signature of
Smart Code OOD) and started only after the user says yes in the panel.

Signing in happens in Stremio Web, in the Nyx's own Edge profile, typed by the user. The status
check reads only whether localStorage.profile has an account and which addon ids are installed:
never the e-mail, the account key or the addon links (they may carry debrid keys).
"""
import asyncio
import json
import os
import platform
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import stremio

PAGINA_DOWNLOADS = "https://www.stremio.com/downloads"
HOST_DOWNLOAD = "dl.strem.io"
# Used only when the downloads page cannot be read (checked on 2026-12-14).
RESERVA = {"x64": "https://dl.strem.io/stremio-shell-ng/v5.0.24/StremioSetup-v5.0.24_x64.exe",
           "arm64": "https://dl.strem.io/stremio-shell-ng/v5.0.24/StremioSetup-v5.0.24_arm64.exe"}
LINK_INSTALADOR = re.compile(
    r"https://dl\.strem\.io/stremio-shell-ng/v(\d+(?:\.\d+)+)/StremioSetup-v\1_(x64|arm64)\.exe")
EDITORA = "Smart Code OOD"            # publisher in the certificate of the official installer
DOWNLOADS = Path(tempfile.gettempdir()) / "Nyx" / "stremio-setup"
LISTA = Path(__file__).resolve().parent / "stremio_addons.json"
NAVEGADOR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Nyx"}
LOGIN = "https://web.stremio.com/#/intro"


# ---------- installing the desktop app ----------

def arquitetura():
    return "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"


def escolher_link(html, arq):
    """Newest official Windows installer link for this architecture found in the page."""
    achados = [(tuple(int(p) for p in m.group(1).split(".")), m.group(0))
               for m in LINK_INSTALADOR.finditer(html or "") if m.group(2) == arq]
    return max(achados)[1] if achados else None


def link_oficial(abrir=urlopen):
    """(url, version) of the official installer, read from stremio.com/downloads."""
    arq = arquitetura()
    try:
        with abrir(Request(PAGINA_DOWNLOADS, headers=NAVEGADOR), timeout=20) as resposta:
            achado = escolher_link(resposta.read().decode("utf-8", "replace"), arq)
    except OSError:
        achado = None
    url = achado or RESERVA[arq]
    return url, LINK_INSTALADOR.match(url).group(1)


def link_confiavel(url):
    partes = urlparse(url)
    return partes.scheme == "https" and partes.hostname == HOST_DOWNLOAD and bool(
        LINK_INSTALADOR.fullmatch(url))


def assinatura(arquivo):
    """(status, signer subject) of a file's Authenticode signature, as Windows sees it."""
    comando = ("$s = Get-AuthenticodeSignature -LiteralPath $env:NYX_ARQUIVO; "
               "[pscustomobject]@{status = [string]$s.Status; "
               "subject = [string]$s.SignerCertificate.Subject} | ConvertTo-Json -Compress")
    saida = subprocess.run(["powershell", "-NoProfile", "-Command", comando],
                           capture_output=True, text=True, timeout=60,
                           env={**os.environ, "NYX_ARQUIVO": str(arquivo)},
                           creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()
    try:
        dados = json.loads(saida)
        return dados.get("status") or "", dados.get("subject") or ""
    except ValueError:
        return "", ""


def assinatura_oficial(status, assunto):
    """Valid signature whose certificate names Smart Code OOD (the Stremio publisher)."""
    campos = dict(p.strip().split("=", 1) for p in assunto.split(",") if "=" in p)
    return status == "Valid" and campos.get("CN") == EDITORA and campos.get("O") == EDITORA


def baixar_instalador(abrir=urlopen):
    """Downloads the official installer and checks its signature. Nothing runs here."""
    url, versao = link_oficial(abrir)
    if not link_confiavel(url):
        raise RuntimeError("O link do instalador não é do site oficial do Stremio.")
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    destino = DOWNLOADS / url.rsplit("/", 1)[1]
    parcial = destino.with_suffix(".parcial")
    with abrir(Request(url, headers=NAVEGADOR), timeout=60) as resposta, parcial.open("wb") as saida:
        final = urlparse(resposta.geturl())
        if final.scheme != "https" or not (final.hostname or "").endswith("strem.io"):
            raise RuntimeError("O download foi desviado para outro site.")
        while True:
            bloco = resposta.read(1 << 20)
            if not bloco:
                break
            saida.write(bloco)
    os.replace(parcial, destino)
    status, assunto = assinatura(destino)
    if not assinatura_oficial(status, assunto):
        destino.unlink(missing_ok=True)
        raise RuntimeError(f"A assinatura do instalador não confere ({status or 'sem assinatura'}). "
                           "Apaguei o arquivo.")
    return {"file": str(destino), "version": versao, "signer": EDITORA,
            "size_mb": round(destino.stat().st_size / 1_000_000)}


def rodar_instalador(arquivo):
    """Starts an installer downloaded by baixar_instalador, after checking it again."""
    caminho = Path(arquivo).resolve()
    if caminho.parent != DOWNLOADS.resolve() or caminho.suffix.lower() != ".exe" \
            or not caminho.is_file():
        raise RuntimeError("Esse arquivo não é o instalador que a Nyx baixou.")
    if not assinatura_oficial(*assinatura(caminho)):
        raise RuntimeError("A assinatura do instalador não confere. Não abri.")
    subprocess.Popen([str(caminho)], cwd=str(caminho.parent))
    return {"message": "Abri o instalador do Stremio. Siga as telas dele."}


# ---------- account ----------

LER_PERFIL = """() => {
  let p = null;
  try { p = JSON.parse(localStorage.getItem('profile') || 'null'); } catch (e) {}
  const conta = p && p.auth;
  return {found: !!p, logged: !!(conta && (conta.key || conta.user)),
          addons: (p && Array.isArray(p.addons))
            ? p.addons.map(a => a && a.manifest && a.manifest.id).filter(Boolean) : []};
}"""


def porta_aberta():
    if stremio.escutando(stremio.PORTA_APP):
        return stremio.PORTA_APP
    if stremio.escutando(stremio.PORTA_WEB):
        return stremio.PORTA_WEB
    return None


async def _ler_conta(pagina):
    dados = await pagina.evaluate(LER_PERFIL)
    return {"logged": bool(dados.get("logged")), "profile": bool(dados.get("found")),
            "addons": [str(i) for i in dados.get("addons") or []][:100]}


async def _conta():
    porta = porta_aberta()
    if not porta:
        return {"open": False}
    from playwright.async_api import async_playwright
    motor = await async_playwright().start()
    try:
        # Never browser.close(): over CDP it could close the user's Stremio.
        browser = await motor.chromium.connect_over_cdp(f"http://127.0.0.1:{porta}", timeout=4000)
        paginas = []
        for _ in range(6):                   # a window that just opened may still be loading
            paginas = [p for c in browser.contexts for p in c.pages if "stremio" in p.url]
            if paginas:
                break
            await asyncio.sleep(0.5)
        if not paginas:
            return {"open": True, "where": "app" if porta == stremio.PORTA_APP else "web",
                    "logged": None, "addons": []}
        dados = await _ler_conta(paginas[-1])
        dados.update({"open": True, "where": "app" if porta == stremio.PORTA_APP else "web"})
        return dados
    finally:
        await motor.stop()


def conta():
    """{"open", "where", "logged", "addons": [ids]}: no e-mail, no key, no links."""
    return asyncio.run(_conta())


async def _entrar():
    raiz = stremio.pasta(criar=True)
    if not porta_aberta():
        await asyncio.to_thread(stremio.abrir_stremio, raiz, 25, False)
        await asyncio.sleep(3)
    s = stremio.Stremio()
    try:
        pagina = await s._conectar()
        await s.mostrar()
        dados = await _ler_conta(pagina)
        if not dados["logged"] and s.no_navegador:
            await pagina.goto(LOGIN)
        return {"logged": dados["logged"],
                "message": ("Você já está na sua conta do Stremio." if dados["logged"] else
                            "Abri o Stremio. Entre com o seu e-mail e senha do Stremio "
                            "(ou crie uma conta) e depois clique em Atualizar.")}
    finally:
        await s.desligar()


def entrar():
    """Shows Stremio (Nyx's Edge profile) to the user, on the sign-in screen if needed."""
    return asyncio.run(_entrar())


# ---------- recommended addons ----------

def recomendados(arquivo=LISTA):
    """The list of stremio_addons.json, with only safe public links (https:// or stremio://)."""
    dados = json.loads(Path(arquivo).read_text(encoding="utf-8"))
    lista = []
    for item in dados.get("addons") or []:
        link = str(item.get("link") or "")
        if link and urlparse(link).scheme not in ("https", "stremio"):
            link = ""
        lista.append({"id": str(item.get("id") or ""), "name": str(item.get("name") or ""),
                      "builtin": bool(item.get("builtin")), "link": link,
                      "note": str(item.get("note") or "")})
    return lista


def conferir_links(arquivo=LISTA, abrir=urlopen):
    """Checks each public manifest (network): returns [(name, problem)] for the bad ones."""
    dados = json.loads(Path(arquivo).read_text(encoding="utf-8"))
    problemas = []
    for item in dados.get("addons") or []:
        url = item.get("manifest") or ""
        if not url or "127.0.0.1" in url:
            continue
        try:
            with abrir(Request(url, headers=NAVEGADOR), timeout=20) as resposta:
                manifesto = json.load(resposta)
            if manifesto.get("id") != item.get("id"):
                problemas.append((item.get("name"), f"id {manifesto.get('id')!r}"))
        except (OSError, ValueError) as erro:
            problemas.append((item.get("name"), type(erro).__name__))
    return problemas
