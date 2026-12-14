"""Text chat with Nyx: write to her and she writes back, on the PC or on the phone.

  pythonw chat_server.py            runs the server (127.0.0.1:8767); started on demand
  python chat_server.py open        starts it if needed and opens the chat window on the PC

One process and one Claude session, shared by every open chat page (PC window and phone).
The conversation is conversation.Conversa with text in place of the microphone and speaker,
so the tools, the rules, the permission table, the protected files, "pare" and the
confirmations are the same as by voice. A confirmation becomes the buttons Confirmo / Não
(or the typed word "confirmo").

Who can write:
  - PC: the window opened by the panel or by the face carries a one-time ticket (60 s) that
    becomes an HttpOnly, SameSite=Strict cookie. Host and Origin must be 127.0.0.1:8767.
  - phone: only through call_server.py (the pairing token of "Outro ponto de entrada"), which
    forwards with this process's secret. Never reachable from the network directly.
  - in both, the spoken password (typed here) unlocks the chat when one is set; the phone
    always needs it. 3 wrong tries lock that client for 5 minutes. 30 minutes without
    writing locks it again. The password never enters the history or the logs.

Voice and text never share a Claude session. While a voice conversation is running (state.txt
not "dormindo", "pausada" or "erro"), new chat messages wait for it to end; voice has priority.

The Claude session is opened when the process starts (and again when a chat page shows up
after it was closed), so the first answer does not wait for it. 30 minutes without messages
close the session; 5 minutes with no page open end the process.
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import asyncio
import hmac
import json
import logging
import os
import secrets
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
PAGE = FOLDER / "chat.html"
LOGO = FOLDER.parent / "assets" / "logo.png"
LOGO_ICO = FOLDER.parent / "assets" / "logo.ico"
MANIFEST = {"name": "Nyx - Chat", "short_name": "Nyx", "display": "standalone",
            "background_color": "#111114", "theme_color": "#111114", "start_url": ".",
            "icons": [{"src": "chat-icon.png", "sizes": "720x720", "type": "image/png",
                       "purpose": "any"}]}
PORT = int(os.environ.get("NYX_CHAT_PORT") or 8767)
LOCAL = f"http://127.0.0.1:{PORT}"
DATA = Path(os.environ.get("LOCALAPPDATA", ".")) / "Nyx"
SECRET_FILE = Path(os.environ.get("NYX_CHAT_SECRET") or DATA / "chat_secret.json")
WINDOW_PROFILE = DATA / "chat-window"
STATE_FILE = Path(os.environ.get("NYX_ESTADO") or DATA / "state.txt")

TICKET_SECONDS = 60
UNLOCK_IDLE = 30 * 60
TRIES = 3
LOCKOUT = 5 * 60
CONFIRM_WAIT = 120
SESSION_IDLE = 30 * 60
PROCESS_IDLE = 5 * 60
MAX_TEXT = 4000
MAX_EVENTS = 400
VOICE_FREE = {"", "dormindo", "pausada", "erro"}

CHAT_NOTE = ("[Chat por texto: o usuário está ESCREVENDO, não falando. Responda por escrito, "
             "curto e direto; pode usar listas curtas. Não diga que vai falar nem peça para "
             "dizer algo em voz alta.] ")


# ---------- the secret shared with panel_api.py and call_server.py ----------

def save_secret(secret):
    import secret_store
    SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
    SECRET_FILE.write_text(json.dumps({"secret": secret_store.protect(secret.encode())}),
                           encoding="utf-8")


def load_secret():
    import secret_store
    try:
        dados = json.loads(SECRET_FILE.read_text(encoding="utf-8"))
        return secret_store.unprotect(dados["secret"]).decode()
    except (OSError, ValueError, KeyError):
        return ""


def local(method, path, body=None, headers=None, timeout=5):
    """Calls this server from another process of the same user, with the secret."""
    pedido = urllib.request.Request(
        LOCAL + path, method=method,
        data=None if body is None else json.dumps(body).encode("utf-8"),
        headers={"X-Nyx-Chat-Secret": load_secret(), "Content-Type": "application/json",
                 **(headers or {})})
    with urllib.request.urlopen(pedido, timeout=timeout) as resposta:
        return json.loads(resposta.read().decode("utf-8") or "{}")


def forward(method, path, body, client="phone"):
    """(status, JSON bytes) from this server, for call_server.py; starts it when it is down."""
    import urllib.error
    for tentativa in (1, 2):
        pedido = urllib.request.Request(
            LOCAL + path, method=method, data=body or (b"{}" if method == "POST" else None),
            headers={"X-Nyx-Chat-Secret": load_secret(), "X-Nyx-Client": client,
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(pedido, timeout=35) as resposta:
                return resposta.status, resposta.read()
        except urllib.error.HTTPError as erro:
            return erro.code, erro.read()
        except (urllib.error.URLError, ConnectionError):
            if tentativa == 2:
                raise
            ensure_running()


def info():
    try:
        return local("GET", "/internal/info", timeout=2)
    except Exception:
        return None


def code_changed(started):
    return any(f.stat().st_mtime > started for f in FOLDER.glob("*.py")) or \
        (PAGE.exists() and PAGE.stat().st_mtime > started)


def python_for_background():
    """Console python.exe: started with CREATE_NO_WINDOW it gets a hidden console that
    claude.exe inherits. pythonw/DETACHED_PROCESS would make claude.exe open a visible one."""
    exe = Path(sys.executable)
    console = exe.with_name("python.exe")
    return console if console.is_file() else exe


def ensure_running(wait=25):
    """Starts the server when it is not up (or restarts it, idle, after a code update)."""
    atual = info()
    if atual and code_changed(atual.get("started", 0)) and not atual.get("busy"):
        try:
            local("POST", "/internal/quit", {})
        except Exception:
            pass
        for _ in range(40):
            if not info():
                break
            time.sleep(0.25)
        atual = None
    if atual:
        return "running"
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    for extra in (subprocess.CREATE_BREAKAWAY_FROM_JOB, 0):   # outlive the caller when allowed
        try:
            subprocess.Popen([str(python_for_background()), str(FOLDER / "chat_server.py")],
                             cwd=str(FOLDER), stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=flags | extra)
            break
        except OSError:
            if not extra:
                raise
    for _ in range(wait * 4):
        if info():
            return "started"
        time.sleep(0.25)
    raise RuntimeError("o chat não subiu")


def find_edge():
    for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        caminho = Path(os.environ.get(base, "")) / "Microsoft/Edge/Application/msedge.exe"
        if caminho.is_file():
            return caminho
    raise RuntimeError("não achei o Microsoft Edge")


def open_window(position=None):
    """The chat window on the PC: Edge in app mode, own profile, one-time ticket."""
    ensure_running()
    ticket = local("POST", "/internal/ticket", {})["ticket"]
    argumentos = [str(find_edge()), f"--user-data-dir={WINDOW_PROFILE}", "--no-first-run",
                  "--no-default-browser-check", "--window-size=460,720",
                  f"--app={LOCAL}/?ticket={ticket}"]
    if position:
        argumentos.append(f"--window-position={position}")
    subprocess.Popen(argumentos, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
    return "Chat aberto."


def voice_state():
    try:
        texto = STATE_FILE.read_text(encoding="ascii", errors="ignore").split()
        return texto[0] if texto else ""
    except OSError:
        return ""


# ---------- history ----------

class Hub:
    """What every open chat page shows: the shared history and live events."""

    def __init__(self):
        self.events, self.next = [], 1
        self.wake = asyncio.Event()

    def add(self, kind, text="", **extra):
        self.events.append({"n": self.next, "kind": kind, "text": text, **extra})
        self.next += 1
        del self.events[:-MAX_EVENTS]
        self.wake.set()
        self.wake = asyncio.Event()

    async def since(self, after, wait):
        if not any(e["n"] > after for e in self.events) and wait:
            sinal = self.wake
            try:
                await asyncio.wait_for(sinal.wait(), wait)
            except asyncio.TimeoutError:
                pass
        return [e for e in self.events if e["n"] > after]


# ---------- the conversation, with text in place of audio ----------

def make_conversation(hub):
    import conversation as c

    quiet = set(c.UM_MOMENTO) | set(c.english.ON_IT)

    class Voice:
        """Receives what she would say; each sentence goes to the chat."""
        modo, usuario_en = None, False

        def __init__(self):
            self.turn = 0

        def falar(self, texto):
            texto = (texto or "").strip()
            if not texto:
                return
            if texto in quiet:
                hub.add("status", "Trabalhando...")
                return
            texto = (texto.replace("Diga confirmo.", "Toque em Confirmo ou escreva confirmo.")
                     .replace("Say confirm.", "Tap Confirmo or type confirm."))
            hub.add("nyx", texto, turn=self.turn)

        async def terminar(self):
            return None

        def calar(self):
            return None

        def tocando(self):
            return False

    class Ears:
        idioma, preferred = "pt", "pt"
        pronto = threading.Event()

    class Brake:
        def __init__(self):
            self.disparou = threading.Event()

        def ligar(self):
            return None

        def desligar(self):
            return None

    class ChatConversation(c.Conversa):
        def nota_de_voz(self, pedido=""):
            return CHAT_NOTE

        async def autorizar(self, entrada, id_uso, contexto):
            # After a denial the rest of her answer is silenced (as by voice): say why here.
            saida = await super().autorizar(entrada, id_uso, contexto)
            motivo = saida.get("hookSpecificOutput", {}).get("permissionDecisionReason", "")
            if motivo.startswith("O dono bloqueou"):
                hub.add("nyx", "Não posso: essa ação está bloqueada nas permissões do painel.",
                        turn=self.voz.turn)
            elif motivo.startswith("Arquivo protegido"):
                hub.add("nyx", "Não posso: esse arquivo guarda uma senha ou sessão.",
                        turn=self.voz.turn)
            return saida

        async def ouvir_confirmacao(self):
            resposta = asyncio.get_running_loop().create_future()
            self.confirmacao = (resposta, time.time())
            hub.add("confirm")
            try:
                return await asyncio.wait_for(resposta, CONFIRM_WAIT)
            except asyncio.TimeoutError:
                hub.add("status", "Sem resposta: não fiz.")
                return None
            finally:
                self.confirmacao = None
                hub.add("confirm_end")

    Ears.pronto.set()
    return ChatConversation(Voice(), None, Ears(), Brake()), c


class Chat:
    def __init__(self):
        self.hub = Hub()
        self.conversa, self.c = make_conversation(self.hub)
        self.queue = asyncio.Queue()
        self.client = None
        self.opening = None
        self.marca = None
        self.busy = False
        self.started = time.time()
        self.last_message = time.time()
        self.last_page = time.time()
        self.unlocked = {}        # who -> unlocked until
        self.failures = {}        # who -> (count, locked until)
        self.tickets = {}         # one-time ticket -> expiry
        self.sessions = set()     # cookies of the PC window
        self.secret = secrets.token_urlsafe(32)
        self.stopping = asyncio.Event()

    # --- Claude session ---

    def warm(self):
        """Opens the Claude session in the background if it is not open."""
        if self.client is None and (self.opening is None or self.opening.done()):
            self.opening = asyncio.ensure_future(self._open())

    async def _open(self):
        self.marca = self.c.marca_dos_dados()
        inicio = time.time()
        cliente = await self.conversa._nova_sessao()
        logging.info("Sessão do chat aberta em %.1f s", time.time() - inicio)
        self.client = cliente
        return cliente

    async def _close(self):
        cliente, self.client = self.client, None
        if cliente:
            try:
                await cliente.disconnect()
            except Exception:
                pass

    async def session(self):
        if self.client and (not self.c.sessao_viva(self.client)
                            or self.c.marca_dos_dados() != self.marca):
            logging.info("Sessão do chat renovada (regras, contas ou processo mudaram)")
            if self.conversa.trechos:
                self.conversa.fio = (await self.conversa.resumir(self.conversa.trechos)).strip()[:3000]
                self.conversa.trechos.clear()
            await self._close()
        self.warm()
        return await self.opening if self.client is None else self.client

    # --- who may write ---

    def needs_password(self, who):
        import password
        return who == "phone" or password.configurada()

    def is_unlocked(self, who):
        if not self.needs_password(who):
            return True
        return self.unlocked.get(who, 0) > time.time()

    def locked_for(self, who):
        _, ate = self.failures.get(who, (0, 0))
        return max(0, int(ate - time.time()))

    async def unlock(self, who, typed):
        import password
        if not password.configurada():
            return {"ok": False, "error": "Crie a senha falada no painel antes de usar o chat "
                                          "pelo celular."}
        espera = self.locked_for(who)
        if espera:
            return {"ok": False, "error": f"Muitas tentativas. Espere {espera // 60 + 1} min."}
        if typed and await asyncio.to_thread(password.confere, typed[:200]):
            self.failures.pop(who, None)
            self.unlocked[who] = time.time() + UNLOCK_IDLE
            logging.info("Senha aceita (chat, %s)", who.split(":")[0])
            return {"ok": True}
        tentativas = self.failures.get(who, (0, 0))[0] + 1
        logging.info("Senha recusada (chat, %s)", who.split(":")[0])
        if tentativas >= TRIES:
            self.failures[who] = (0, time.time() + LOCKOUT)
            return {"ok": False, "error": "Senha incorreta. Bloqueado por 5 minutos."}
        self.failures[who] = (tentativas, 0)
        return {"ok": False, "error": f"Senha incorreta. Restam {TRIES - tentativas} tentativas."}

    # --- messages ---

    def send(self, who, text):
        text = " ".join(str(text or "").split())[:MAX_TEXT]
        if not text:
            return {"ok": False}
        self.unlocked[who] = max(self.unlocked.get(who, 0), time.time() + UNLOCK_IDLE) \
            if self.needs_password(who) else 0
        self.last_message = time.time()
        origem = "celular" if who == "phone" else "pc"
        espera = self.conversa.confirmacao
        if espera and not espera[0].done():          # the answer to "Posso fazer?"
            self.hub.add("user", text, origin=origem)
            espera[0].set_result(text)
            return {"ok": True}
        if self.c.e_ordem_de_parar(text):
            self.hub.add("user", text, origin=origem)
            self.stop()
            return {"ok": True}
        self.hub.add("user", text, origin=origem)
        logging.info("Você (%s): %s", origem, text)
        self.queue.put_nowait(text)
        self.warm()
        return {"ok": True}

    def stop(self):
        self.conversa.interruptor.disparou.set()
        espera = self.conversa.confirmacao
        if espera and not espera[0].done():
            espera[0].set_result("")
        while not self.queue.empty():
            self.queue.get_nowait()
        self.hub.add("status", "Parei.")

    async def worker(self):
        while True:
            texto = await self.queue.get()
            if voice_state() not in VOICE_FREE:
                self.hub.add("status", "Estou numa conversa por voz. Respondo aqui quando ela acabar.")
                while voice_state() not in VOICE_FREE:
                    await asyncio.sleep(2)
            self.busy = True
            self.hub.add("status", "Pensando...")
            try:
                cliente = await self.session()
                self.conversa.voz.turn += 1
                await self.conversa.responder(cliente, texto)
                if self.conversa.trocar_sessao:
                    self.conversa.trocar_sessao = False
                    await self._close()
                    self.warm()
            except Exception as erro:
                logging.exception("Erro no chat")
                self.hub.add("error", f"Deu erro: {type(erro).__name__}. Veja o chat.log.")
                await self._close()
            finally:
                self.busy = False
                self.hub.add("done")

    async def housekeeping(self):
        while not self.stopping.is_set():
            await asyncio.sleep(20)
            agora = time.time()
            if self.busy or not self.queue.empty():
                continue
            if self.client and agora - self.last_message > SESSION_IDLE:
                logging.info("Chat parado há 30 min: fechei a sessão do Claude")
                await self._close()
            if agora - self.last_page > PROCESS_IDLE and agora - self.last_message > PROCESS_IDLE:
                logging.info("Nenhuma janela de chat aberta: encerrando")
                self.stopping.set()

    # --- HTTP ---

    def who(self, request):
        """'phone' (forwarded by call_server.py), 'pc:<cookie>' (the PC window) or None."""
        endereco = request.transport.get_extra_info("peername")[0]
        if not endereco.startswith("127."):
            return None
        if request.host not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            return None                                  # DNS rebinding
        dado = request.headers.get("X-Nyx-Chat-Secret", "")
        if dado and hmac.compare_digest(dado.encode(), self.secret.encode()):
            return request.headers.get("X-Nyx-Client", "local")
        origem = request.headers.get("Origin")
        if origem and origem not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return None
        cookie = request.cookies.get("nyx_chat", "")
        return f"pc:{cookie}" if cookie in self.sessions else None

    def application(self):
        from aiohttp import web

        def negado():
            return web.json_response({"error": "forbidden"}, status=403)

        async def page(request):
            ticket = request.query.get("ticket", "")
            if ticket:
                validade = self.tickets.pop(ticket, 0)
                resposta = web.Response(status=302, headers={"Location": "/",
                                                             "Cache-Control": "no-store"})
                if validade > time.time():
                    sid = secrets.token_urlsafe(24)
                    self.sessions.add(sid)
                    resposta.set_cookie("nyx_chat", sid, httponly=True, samesite="Strict",
                                        path="/")
                return resposta
            return web.Response(text=PAGE.read_text(encoding="utf-8"), content_type="text/html",
                                headers=PAGE_HEADERS)

        async def state(request):
            quem = self.who(request)
            if not quem:
                return negado()
            self.last_page = time.time()
            livre = self.is_unlocked(quem)
            if livre:
                self.warm()
            return web.json_response({"locked": not livre, "wait": self.locked_for(quem)})

        async def unlock(request):
            quem = self.who(request)
            if not quem:
                return negado()
            try:
                dados = await request.json()
            except ValueError:
                return web.json_response({"error": "request"}, status=400)
            resposta = await self.unlock(quem, str(dados.get("password", "")))
            if resposta.get("ok"):
                self.warm()
            return web.json_response(resposta)

        async def send(request):
            quem = self.who(request)
            if not quem:
                return negado()
            if not self.is_unlocked(quem):
                return web.json_response({"locked": True}, status=401)
            try:
                dados = await request.json()
            except ValueError:
                return web.json_response({"error": "request"}, status=400)
            return web.json_response(self.send(quem, dados.get("text", "")))

        async def stop(request):
            quem = self.who(request)
            if not quem:
                return negado()
            if not self.is_unlocked(quem):
                return web.json_response({"locked": True}, status=401)
            self.stop()
            return web.json_response({"ok": True})

        async def events(request):
            quem = self.who(request)
            if not quem:
                return negado()
            self.last_page = time.time()
            if not self.is_unlocked(quem):
                return web.json_response({"locked": True}, status=401)
            try:
                depois = int(request.query.get("after", "0"))
            except ValueError:
                depois = 0
            novos = await self.hub.since(depois, 20)
            self.last_page = time.time()
            espera = self.conversa.confirmacao
            return web.json_response({
                "events": novos, "next": self.hub.next - 1, "busy": self.busy,
                "activity": (self.conversa.atividade.replace("você dizer confirmo",
                                                             "sua confirmação")
                             if self.busy else ""),
                "confirm": bool(espera and not espera[0].done()),
                "voice": voice_state() not in VOICE_FREE})

        async def internal(request):
            if self.who(request) != "local":
                return negado()
            nome = request.match_info["name"]
            if nome == "info":
                return web.json_response({"started": self.started, "busy": self.busy,
                                          "session": self.client is not None})
            if nome == "ticket" and request.method == "POST":
                for velho in [t for t, v in self.tickets.items() if v < time.time()]:
                    del self.tickets[velho]
                ticket = secrets.token_urlsafe(24)
                self.tickets[ticket] = time.time() + TICKET_SECONDS
                return web.json_response({"ticket": ticket})
            if nome == "quit" and request.method == "POST":
                self.stopping.set()
                return web.json_response({"ok": True})
            return negado()

        app = web.Application(client_max_size=64 * 1024)
        app.router.add_get("/", page)
        for rota, tratar in icon_routes().items():          # the Nyx logo only: no login needed
            app.router.add_get(rota, tratar)
        app.router.add_get("/api/state", state)
        app.router.add_post("/api/unlock", unlock)
        app.router.add_post("/api/send", send)
        app.router.add_post("/api/stop", stop)
        app.router.add_get("/api/events", events)
        app.router.add_route("*", "/internal/{name}", internal)
        return app


def icon_routes():
    """Logo, favicon and manifest of the chat page (also served by call_server.py)."""
    from aiohttp import web
    cache = {"Cache-Control": "max-age=86400", "X-Content-Type-Options": "nosniff"}

    async def logo(request):
        return web.FileResponse(LOGO, headers={**cache, "Content-Type": "image/png"})

    async def favicon(request):
        return web.FileResponse(LOGO_ICO, headers={**cache, "Content-Type": "image/x-icon"})

    async def manifest(request):
        return web.json_response(MANIFEST, content_type="application/manifest+json",
                                 headers=cache)
    return {"/chat-icon.png": logo, "/favicon.ico": favicon, "/chat.webmanifest": manifest}


PAGE_HEADERS = {
    "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; "
                               "style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; manifest-src 'self'; "
                               "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"}


async def serve():
    from aiohttp import web
    chat = Chat()
    runner = web.AppRunner(chat.application(), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", PORT).start()     # fails if another one is running
    save_secret(chat.secret)
    logging.info("Chat no ar em %s", LOCAL)
    chat.warm()
    tarefas = [asyncio.ensure_future(chat.worker()), asyncio.ensure_future(chat.housekeeping())]
    await chat.stopping.wait()
    for tarefa in tarefas:
        tarefa.cancel()
    await chat._close()
    await runner.cleanup()


def main():
    if sys.argv[1:2] == ["open"]:
        posicao = sys.argv[2] if len(sys.argv) > 2 else None
        print(open_window(posicao))
        return 0
    logging.basicConfig(filename=FOLDER / "chat.log", filemode="w", level=logging.INFO,
                        encoding="utf-8", format="%(asctime)s %(message)s")
    try:
        asyncio.run(serve())
    except OSError as erro:
        logging.error("Não abri a porta %s: %s", PORT, erro)
        return 1
    except BaseException:
        logging.exception("Erro no chat")
        return 1
    finally:
        logging.shutdown()
    return 0


if __name__ == "__main__":
    os._exit(main())          # threads of the tools must not keep the process alive
