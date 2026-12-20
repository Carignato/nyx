"""Writes Nyx's state to state.txt (Nyx folder in LOCALAPPDATA), for the on-screen face.

States: dormindo, acordando, ouvindo, pensando, trabalhando, falando, erro, pausada,
mudo (microphone cut inside a conversation; "microfone" in command.txt turns it back on).
While working, the file may carry a second word with what is being done ("trabalhando navegador"),
which the face turns into an animated icon (see `classificar`).
Only the face (Nyx-Face.exe) reads that file; failing here must never take the conversation down.
"""
import os
import time
from pathlib import Path

ARQUIVO = Path(os.environ.get("NYX_ESTADO") or
               Path(os.environ.get("LOCALAPPDATA", ".")) / "Nyx" / "state.txt")
ARQUIVO_COMANDO = ARQUIVO.with_name("command.txt")
_atual = None


ATIVIDADES = ("navegador", "web", "whatsapp", "teams", "facebook", "email", "celular", "steam",
              "jogo", "terminal", "arquivos", "busca", "engrenagem")


def classificar(ferramenta, entrada=""):
    """Icon the face should show for a tool: one of ATIVIDADES."""
    f = (ferramenta or "").lower()
    partes = f.split("__")
    if len(partes) == 3 and partes[1] == "mensagens" and partes[2] in ("whatsapp", "teams", "facebook"):
        return partes[2]
    if f.endswith("navegador"):
        return "navegador"
    if f.endswith("__gmail") or f.endswith("__email"):
        return "email"
    if f.endswith("__celular"):
        return "celular"
    if f.endswith("__steam"):
        return "steam"
    if f in ("websearch", "webfetch") or f.endswith("__web"):
        return "web"
    if f in ("read", "write", "edit", "notebookedit") or f.endswith("__anotar"):
        return "arquivos"
    if f in ("glob", "grep"):
        return "busca"
    if f in ("bash", "powershell") or "terminal" in f or "'command'" in str(entrada):
        return "terminal"
    return "engrenagem"


def definir(nome, atividade=""):
    global _atual
    texto = nome + (" " + atividade if atividade else "")
    if texto == _atual:
        return
    _atual = texto
    try:
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        temporario = ARQUIVO.with_suffix(".tmp")
        temporario.write_text(texto, encoding="ascii")
        os.replace(temporario, ARQUIVO)
    except OSError:
        pass


def comando(*aceitos, validade=3.0):
    """Order given with the mouse on the face: acordar, pausar, retomar, parar or microfone.

    Returns the order if it is among `aceitos` (and deletes it). An old order, which nobody
    handled in time, is discarded: it must not fire minutes later.
    """
    try:
        velha = time.time() - ARQUIVO_COMANDO.stat().st_mtime > validade
        texto = ARQUIVO_COMANDO.read_text(encoding="ascii", errors="ignore").strip()
        if velha or texto in aceitos:
            ARQUIVO_COMANDO.unlink()
    except OSError:
        return None
    return None if velha or texto not in aceitos else texto


class Conversa:
    """Traduz os eventos de tempos.marcar no estado da carinha."""

    def __init__(self):
        self.falando = 0              # stretches of sound playing right now
        self.pendente = False         # request sent, answer not finished yet
        self.atividade = ""           # icon of the tool running now (shown even while she speaks)

    def _mostrar(self, nome):
        """Writes the state, with the running tool's icon when the face can show it."""
        definir(nome, self.atividade if nome in ("pensando", "trabalhando", "falando") else "")

    def evento(self, nome, dados=None):
        dados = dados or {}
        if nome == "conversa":
            definir("acordando")
        elif nome == "pronto_para_ouvir":
            self.falando = 0
            self.atividade = ""
            definir("ouvindo")
        elif nome in ("enviado", "fala_fim", "fala_durante"):
            self.pendente = nome == "enviado" or self.pendente
            if not self.falando:
                self._mostrar("pensando")
        elif nome == "ferramenta_pedida":
            self.atividade = classificar(dados.get("nome"), dados.get("entrada", ""))
            self._mostrar("falando" if self.falando else "trabalhando")
        elif nome == "ferramenta_fim":
            self.atividade = ""
            self._mostrar("falando" if self.falando else "pensando")
        elif nome == "som_inicio":
            self.falando += 1
            self._mostrar("falando")
        elif nome == "som_fim":
            self.falando = max(0, self.falando - 1)
            if not self.falando:
                self._mostrar("pensando" if self.pendente else "ouvindo")
        elif nome == "resposta_fim":
            self.pendente = False
            self.atividade = ""
            try:
                import tasks
                tasks.finalizar()         # closes a checklist the answer left open
            except Exception:
                pass
            if not self.falando:
                definir("ouvindo")


conversa = Conversa()
