"""Phone page of the Nyx's Stremio tool, served on the home network (same Wi-Fi as the PC).

Standard library only. Port 8787. Access only with the access code (HttpOnly cookie).
The code lives in <data>\\config.json ("code") and is created on the first run; this server
never prints it. The Nyx (assistente/stremio.py) writes <data>\\current.json (what to play) and
<data>\\poster.jpg; the icons are next to this file.

Usage: python server.py --data <folder>   (default: <install folder>\\stremio\\phone)
"""
import argparse
import hashlib
import hmac
import html
import json
import os
import secrets
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
from urllib.parse import parse_qs, quote, urlparse
from urllib.request import urlopen

HERE = os.path.dirname(os.path.abspath(__file__))          # icons
# Default data folder: <install folder>\stremio\phone (this file is in assistente\stremio_phone).
DATA = os.path.join(os.path.dirname(os.path.dirname(HERE)), "stremio", "phone")
PORTA = 8787
COOKIE = "stremio_celular"


VIRTUAIS = ("tailscale", "hyper-v", "vethernet", "wsl", "virtualbox", "vmware", "vpn", "tap-",
            "wireguard", "wintun", "loopback", "bluetooth")
LISTAR_REDES = (
    "Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and "
    "$_.NetAdapter.Status -eq 'Up' } | ForEach-Object { [pscustomobject]@{ "
    "alias = $_.InterfaceAlias; description = $_.InterfaceDescription; "
    "ip = @($_.IPv4Address)[0].IPAddress; metric = (Get-NetIPInterface "
    "-InterfaceIndex $_.InterfaceIndex -AddressFamily IPv4).InterfaceMetric } } | "
    "ConvertTo-Json -Compress")


def ip_local(ip):
    try:
        a, b, _, _ = (int(p) for p in str(ip).split("."))
    except ValueError:
        return False
    return a == 10 or (a == 192 and b == 168) or (a == 172 and 16 <= b <= 31)


def ip_da_rede():
    # IP of this PC on the home network, found now (it may change).
    # Override: "phone_ip" in %LOCALAPPDATA%\Nyx\stremio.json (the Nyx's own file).
    import subprocess
    try:
        cfg = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Nyx", "stremio.json")
        with open(cfg, encoding="utf-8") as f:
            fixo = json.load(f).get("phone_ip")
        if fixo:
            return str(fixo)
    except (OSError, ValueError, AttributeError):
        pass
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", LISTAR_REDES],
                             capture_output=True, text=True, timeout=15,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
        redes = json.loads(out) if out else []
        redes = redes if isinstance(redes, list) else [redes]
        boas = [r for r in redes if ip_local(r.get("ip")) and not any(
            v in f"{r.get('alias', '')} {r.get('description', '')}".lower() for v in VIRTUAIS)]
        boas.sort(key=lambda r: r.get("metric") or 9999)
        if boas:
            return boas[0]["ip"]
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))  # picks the default-route interface; nothing is sent
        return s.getsockname()[0]
    finally:
        s.close()


def carregar_codigo():
    """Access code, created on the first run (the Nyx may have created it already)."""
    arquivo = os.path.join(DATA, "config.json")
    try:
        with open(arquivo, encoding="utf-8") as f:
            codigo = json.load(f).get("code")
        if codigo:
            return str(codigo)
    except (OSError, ValueError, AttributeError):
        pass
    codigo = secrets.token_urlsafe(9)
    os.makedirs(DATA, exist_ok=True)
    with open(arquivo, "w", encoding="utf-8") as f:
        json.dump({"code": codigo}, f)
    return codigo


def token(codigo):
    return hmac.new(codigo.encode(), b"celular", hashlib.sha256).hexdigest()


ICONES = {"/icon-192.png": "icon-192.png", "/icon-512.png": "icon-512.png",
          "/apple-touch-icon.png": "apple-touch-icon.png"}

# Same theme as the Nyx panel (installer/Theme.cs).
ESTILO = """
:root{--fundo:#101624;--painel:#182033;--texto:#f0f3fa;--mudo:#96a3be;--laranja:#f28c28;--verde:#6ed68c}
*{box-sizing:border-box}
body{margin:0;background:var(--fundo);color:var(--texto);
 font-family:"Segoe UI",system-ui,-apple-system,Roboto,sans-serif;min-height:100vh}
header{display:flex;align-items:center;gap:12px;padding:16px 20px;background:var(--painel)}
header img{width:44px;height:44px;border-radius:12px}
header b{font-size:20px}header span{color:var(--mudo);font-size:14px;display:block}
main{padding:22px 20px;max-width:460px;margin:0 auto;text-align:center}
h2{color:var(--laranja);font-size:22px;margin:6px 0 18px}
p{color:var(--mudo)}
a.b,button.b{display:block;width:100%;margin:12px 0;padding:16px;border-radius:12px;font-size:18px;
 text-decoration:none;border:1px solid var(--laranja);background:var(--painel);color:var(--texto);
 font-family:inherit;cursor:pointer}
a.b.principal,button.b.principal{background:var(--laranja);color:var(--fundo);font-weight:600}
input{font-size:20px;padding:12px;width:220px;text-align:center;border-radius:10px;
 border:1px solid var(--laranja);background:var(--painel);color:var(--texto)}
#instalar{margin-top:28px;font-size:16px;padding:12px}
#guia{display:none;position:fixed;inset:0;background:var(--fundo);padding:24px;text-align:left;z-index:10}
#guia.aberto{display:block}
#guia .seta{position:absolute;top:6px;right:14px;font-size:44px;color:var(--laranja);
 animation:pulo 1s infinite alternate}
@keyframes pulo{to{transform:translateY(-8px)}}
#guia ol{font-size:18px;line-height:1.7;margin:70px 0 0;padding:18px 18px 18px 44px;
 background:var(--painel);border:1px solid var(--laranja);border-radius:14px}
#guia b{color:var(--laranja)}
@media (display-mode: standalone){#instalar{display:none}}
img.poster{width:62%;max-width:260px;border-radius:14px;box-shadow:0 8px 30px rgba(0,0,0,.5);margin:4px 0 8px}
p.ep{color:var(--texto);font-size:17px;margin-top:-8px}p.ep b{color:var(--mudo);font-weight:400}
.aviso{background:var(--painel);border-left:4px solid var(--laranja);border-radius:10px;padding:14px;
 margin:16px 0;text-align:left;color:var(--texto);font-size:15px;line-height:1.45}
a.vlc{color:var(--mudo);font-size:14px}
video{width:100%;border-radius:12px;background:#000;margin:6px 0}
"""

# "Add to home screen" button: Chrome's prompt when there is one (HTTPS only); on plain http
# in the home network it shows a guide with an arrow to the browser menu.
SCRIPT = """
<div id="guia" onclick="this.classList.remove('aberto')">
 <div class="seta" id="seta">&#8599;</div>
 <ol id="passos"></ol>
 <p style="text-align:center">Toque em qualquer lugar para fechar.</p>
</div>
<script>
var pedido=null;
var ios=/iphone|ipad|ipod/i.test(navigator.userAgent);
var instalado=window.matchMedia('(display-mode: standalone)').matches||navigator.standalone;
var botao=document.getElementById('instalar');
if(botao&&instalado)botao.style.display='none';
window.addEventListener('beforeinstallprompt',function(e){e.preventDefault();pedido=e;});
function guia(){
 var g=document.getElementById('guia'),l=document.getElementById('passos');
 if(ios){
  document.getElementById('seta').style.cssText='top:auto;bottom:10px;left:50%;right:auto';
  document.getElementById('seta').innerHTML='&#8595;';
  l.innerHTML='<li>Toque em <b>Compartilhar</b> (quadrado com seta, embaixo).</li>'+
   '<li>Toque em <b>Adicionar &agrave; Tela de In&iacute;cio</b>.</li><li>Toque em <b>Adicionar</b>.</li>';
 }else{
  l.innerHTML='<li>Toque no <b>&#8942;</b> do Chrome (canto de cima, &agrave; direita).</li>'+
   '<li>Toque em <b>Adicionar &agrave; tela inicial</b>.</li><li>Toque em <b>Adicionar</b>.</li>';
 }
 g.classList.add('aberto');
}
function instalar(){
 if(pedido){pedido.prompt();pedido.userChoice.then(function(){pedido=null;});}
 else guia();
}
if(location.hash==='#guia')guia();
window.addEventListener('hashchange',function(){if(location.hash==='#guia')guia();});
</script>"""


def pagina(corpo, titulo="Nyx", instalar=True):
    botao = ("<button class='b' id='instalar' onclick='instalar()'>"
             "Adicionar &agrave; tela inicial</button>" if instalar else "")
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#101624"><link rel="manifest" href="/manifest.json">
<link rel="icon" href="/icon-192.png"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Nyx">
<title>{html.escape(titulo)}</title><style>{ESTILO}</style></head>
<body><header><img src="/icon-192.png" alt=""><div><b>Nyx</b><span>Stremio no celular</span></div></header>
<main>{corpo}{botao}</main>{SCRIPT if instalar else ""}</body></html>"""


IDIOMAS_TRACK = {"pob": ("pt-BR", "Português (Brasil)"), "por": ("pt", "Português"),
                 "eng": ("en", "English"), "spa": ("es", "Español"), "fre": ("fr", "Français"),
                 "ita": ("it", "Italiano"), "ger": ("de", "Deutsch"), "jpn": ("ja", "日本語")}
PORTA_NYX = 8766        # "Outro ponto de entrada" da Nyx, rede de casa (HTTPS)
AVISO = ("Para mudar a s&eacute;rie, o filme ou o epis&oacute;dio, pe&ccedil;a para a Nyx: fale com ela "
         "em qualquer ponto de voz instalado ou toque em <b>Falar com a Nyx</b> aqui no celular.")


def ler_atual():
    try:
        with open(os.path.join(DATA, "current.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def srt_para_vtt(texto):
    texto = texto.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    texto = re.sub(r"(\d\d:\d\d:\d\d),(\d\d\d)", r"\1.\2", texto)
    return "WEBVTT\n\n" + texto.strip() + "\n"


def legenda_vtt(atual):
    url = atual.get("legenda") or ""
    if not url:
        return "WEBVTT\n"
    # The subtitle goes through the Stremio server on this PC; read it locally.
    url = re.sub(r"^http://[^/]+", "http://127.0.0.1:11470", url)
    with urlopen(url, timeout=20) as resposta:
        bruto = resposta.read()
    for codificacao in ("utf-8", "cp1252", "latin-1"):
        try:
            return srt_para_vtt(bruto.decode(codificacao))
        except UnicodeDecodeError:
            continue
    return "WEBVTT\n"


def nyx_ligada(ip):
    try:
        with socket.create_connection((ip, PORTA_NYX), timeout=0.5):
            return True
    except OSError:
        return False


def botao_nyx():
    ip = Handler.ip or ip_da_rede()
    if nyx_ligada(ip):
        return (f"<a class='b' href='https://{ip}:{PORTA_NYX}/'>Falar com a Nyx</a>"
                f"<a class='b' href='https://{ip}:{PORTA_NYX}/chat'>Chat com a Nyx</a>")
    return ("<button class='b' onclick=\"document.getElementById('nyxoff').style.display='block'\">"
            "Falar com a Nyx</button><div id='nyxoff' class='aviso' style='display:none'>"
            "O ponto de entrada da Nyx est&aacute; desligado. Para ligar, no PC: <b>Painel do Nyx &gt; "
            "Conversa &gt; Outro ponto de entrada &gt; Ligar</b>. Na primeira vez, leia o QR code "
            "que aparece l&aacute;.</div>")


def tela_inicial(atual):
    e = html.escape
    nyx = botao_nyx()
    if not atual.get("video"):
        return pagina(f"<h2>Nada configurado ainda</h2><div class='aviso'>{AVISO}</div>{nyx}")
    if atual.get("tipo") == "series":
        cabeca = (f"<h2>{e(atual.get('serie') or atual.get('titulo', ''))}</h2>"
                  f"<p class='ep'>Temporada {e(str(atual.get('temporada', '')))} &middot; "
                  f"Epis&oacute;dio {e(str(atual.get('episodio', '')))}"
                  + (f"<br><b>{e(atual['nome_episodio'])}</b>" if atual.get("nome_episodio") else "")
                  + "</p>")
    else:
        cabeca = f"<h2>{e(atual.get('filme') or atual.get('titulo', ''))}</h2>"
    try:
        versao = int(os.path.getmtime(os.path.join(DATA, "current.json")))
    except OSError:
        versao = 0
    poster = (f"<img class='poster' src='/poster.jpg?v={versao}' alt=''>"
              if atual.get("poster") and os.path.exists(os.path.join(DATA, "poster.jpg")) else "")
    trilha = ""
    if atual.get("legenda"):
        lang, nome = IDIOMAS_TRACK.get(atual.get("legenda_idioma", ""), ("pt-BR", "Legenda"))
        trilha = f"<track kind='subtitles' src='/legenda.vtt?v={versao}' srclang='{lang}' label='{e(nome)}' default>"
    video = e(atual["video"])
    hls = e(atual.get("video_hls", ""))      # direct links: the Nyx gives the HLS address
    achado = re.match(r"^(http://[^/]+)/", atual["video"])
    if achado and not hls:
        hls = e(f"{achado.group(1)}/hlsv2/{secrets.token_hex(6)}/master.m3u8?mediaURL="
                f"{quote(atual['video'], safe='')}&videoCodecs=h264&audioCodecs=aac&maxAudioChannels=2")
    return pagina(f"""<div id='inicio'>{poster}{cabeca}
<button class='b principal' onclick='assistir()'>Assistir</button>
{nyx}<div class='aviso'>{AVISO}</div>
<a class='vlc' href='{video}'>Abrir no VLC</a></div>
<div id='player' style='display:none'>{cabeca}
<video id='v' controls playsinline preload='none' data-hls='{hls}'>{trilha}</video>
<div id='erro' class='aviso' style='display:none'>Este v&iacute;deo n&atilde;o toca no navegador do
celular (formato de v&iacute;deo ou &aacute;udio). Use o VLC: <a class='vlc' href='{video}'>Abrir no VLC</a></div>
<button class='b' onclick='voltar()'>Voltar</button></div>
<script>
var v=document.getElementById('v'),tentouHls=false;
function assistir(){{document.getElementById('inicio').style.display='none';
 document.getElementById('player').style.display='block';
 if(!v.src){{v.src='{video}';}} v.play().catch(function(){{}});}}
function voltar(){{v.pause();document.getElementById('player').style.display='none';
 document.getElementById('inicio').style.display='block';}}
v.addEventListener('error',function(){{
 var h=v.getAttribute('data-hls');
 if(!tentouHls&&h&&v.canPlayType('application/vnd.apple.mpegurl')){{tentouHls=true;v.src=h;v.play().catch(function(){{}});return;}}
 document.getElementById('erro').style.display='block';}});
if(location.hash==='#assistir')assistir();
</script>""", "Nyx - " + (atual.get("serie") or atual.get("filme") or atual.get("titulo", "Stremio")))


class Handler(BaseHTTPRequestHandler):
    codigo = ""
    ip = ""            # PC address on the home network, found at start

    def log_message(self, *args):
        pass  # no access log

    def enviar(self, status, corpo, tipo="text/html; charset=utf-8", extra=None):
        dados = corpo.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(dados)

    def enviar_arquivo(self, nome, tipo, pasta=HERE):
        with open(os.path.join(pasta, nome), "rb") as f:
            dados = f.read()
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(dados)

    def autorizado(self):
        for parte in self.headers.get("Cookie", "").split(";"):
            nome, _, valor = parte.strip().partition("=")
            if nome == COOKIE and hmac.compare_digest(valor.encode(), token(self.codigo).encode()):
                return True
        return False

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/entrar":
            cod = parse_qs(url.query).get("code", [""])[0]
            if hmac.compare_digest(cod.encode(), self.codigo.encode()):
                cookie = f"{COOKIE}={token(self.codigo)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=31536000"
                return self.enviar(200, self.pagina_atual(), extra=[("Set-Cookie", cookie)])
            return self.enviar(403, pagina("<h2>C&oacute;digo errado</h2><a class='b' href='/'>Tentar de novo</a>", instalar=False))

        # Public (Chrome fetches them without the cookie): only the manifest and the icons.
        if url.path == "/manifest.json":
            return self.enviar(200, json.dumps({
                "name": "Nyx Stremio", "short_name": "Nyx", "id": "/",
                "start_url": "/", "scope": "/", "display": "standalone",
                "background_color": "#101624", "theme_color": "#101624",
                "icons": [
                    {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                    {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                    {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}),
                "application/manifest+json")
        if url.path in ICONES:
            return self.enviar_arquivo(ICONES[url.path], "image/png")

        if url.path in ("/poster.jpg", "/legenda.vtt"):
            if not self.autorizado():
                return self.enviar(403, pagina("<h2>Entre primeiro</h2>", instalar=False))
            if url.path == "/poster.jpg":
                if not os.path.exists(os.path.join(DATA, "poster.jpg")):
                    return self.enviar(404, pagina("<h2>Sem p&ocirc;ster</h2>", instalar=False))
                return self.enviar_arquivo("poster.jpg", "image/jpeg", DATA)
            try:
                vtt = legenda_vtt(ler_atual())
            except Exception as erro:  # noqa: BLE001 - shown as an empty track
                vtt = "WEBVTT\n"
            return self.enviar(200, vtt, "text/vtt; charset=utf-8")

        if url.path != "/":
            return self.enviar(404, pagina("<h2>N&atilde;o encontrado</h2>", instalar=False))

        if not self.autorizado():
            return self.enviar(200, pagina("""<h2>Entrar</h2>
<p>Leia o QR code do PC (Painel do Nyx &gt; Conectores &gt; Stremio &gt; Celular). S&oacute; na primeira vez.</p>
<form action="/entrar" method="get"><input name="code" autocomplete="off" placeholder="c&oacute;digo">
<button class="b principal">Entrar</button></form>""", "Nyx - entrar", instalar=False))

        return self.enviar(200, self.pagina_atual())

    def pagina_atual(self):
        return tela_inicial(ler_atual())


def main(argumentos=None):
    global DATA
    leitor = argparse.ArgumentParser(description="Nyx phone page for Stremio")
    leitor.add_argument("--data", default=DATA, help="folder with config.json and current.json")
    leitor.add_argument("--port", type=int, default=PORTA, help="tests only")
    opcoes = leitor.parse_args(argumentos)
    DATA = os.path.abspath(opcoes.data)
    os.makedirs(DATA, exist_ok=True)
    Handler.codigo = carregar_codigo()
    Handler.ip = ip_da_rede()
    print(f"Página do celular na porta {opcoes.port}. Abra o QR code no Painel do Nyx > Stremio.",
          flush=True)
    ThreadingHTTPServer(("0.0.0.0", opcoes.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
