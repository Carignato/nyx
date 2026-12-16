"""Old address of the Stremio phone page (port 8787), kept for one version only.

The phone page moved to the Nyx hub (call_server.py, HTTPS port 8766, page /watch), where a
phone is paired once with a name and receives what the Nyx casts. This server no longer plays
anything, keeps no code and serves no video: every request gets a short page that explains the
change and links to the new address on the same PC. Started by stremio.py only when the old
page was used on this PC (<data>\\config.json exists). Remove in the next version.

Usage: python server.py [--data <folder>]   (the folder is accepted and ignored)
"""
import argparse
import html
import ipaddress
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8787
HUB_PORT = int(os.environ.get("NYX_CALL_LAN_PORT") or 8766)


def new_address(host_header):
    """https://<same PC address>:8766/watch, or "" when the Host is not a private IPv4."""
    host = (host_header or "").rsplit(":", 1)[0].strip("[]")
    try:
        if not ipaddress.ip_address(host).is_private:
            return ""
    except ValueError:
        return ""
    return f"https://{host}:{HUB_PORT}/watch"


def page(address):
    link = (f'<p><a href="{html.escape(address)}">Abrir a nova página</a></p>'
            if address else "<p>Abra o painel da Nyx no PC para ver o novo endereço.</p>")
    return f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Nyx: página nova</title>
<style>body{{background:#0f1420;color:#e8ecf4;font:17px/1.5 system-ui,sans-serif;margin:0;padding:22px}}
a{{display:inline-block;background:#f39c33;color:#111;padding:12px 16px;border-radius:10px;
font-weight:600;text-decoration:none}}</style></head><body>
<h1>A página do celular mudou</h1>
<p>Agora a Nyx manda o vídeo direto para este celular: basta parear uma vez, dar um nome a ele
e deixar a página nova aberta. Depois peça: "transmitir para o celular".</p>
<p>No PC: Painel da Nyx &gt; Stremio &gt; Dispositivos &gt; Parear celular.</p>
{link}
<p style="color:#9aa6bd;font-size:14px">Na primeira vez o navegador avisa sobre o certificado,
porque ele foi criado pelo seu PC. É seguro continuar: a página só existe na rede da sua casa.
Depois apague o atalho antigo da tela inicial.</p></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = page(new_address(self.headers.get("Host"))).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_HEAD = do_GET


def main(arguments=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="")
    parser.add_argument("--port", type=int, default=PORT)
    options = parser.parse_args(arguments)
    ThreadingHTTPServer(("0.0.0.0", options.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
