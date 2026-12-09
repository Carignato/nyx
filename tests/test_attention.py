"""Checks who the conversation listens to (name, follow-up window) and the privacy microphone cut.

Runs the real conversation loop with a fake microphone, transcriber, voice and Claude: no network,
no tokens, no sound. `--mic` also opens the real microphone and checks that the cut closes it.
"""
import asyncio
import io
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

PASTA_TESTE = Path(tempfile.mkdtemp(prefix="nyx-attention-"))
os.environ["NYX_ESTADO"] = str(PASTA_TESTE / "state.txt")
os.environ["NYX_LISTENING"] = str(PASTA_TESTE / "listening.json")
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))

import conversation as c  # noqa: E402
import state  # noqa: E402

falhas = []


def confere(nome, obtido, esperado):
    ok = obtido == esperado
    print(("ok   " if ok else "FALHA"), nome, "" if ok else f"(obtido {obtido!r}, esperado {esperado!r})")
    if not ok:
        falhas.append(nome)


def ajustes(**valores):
    Path(os.environ["NYX_LISTENING"]).write_text(json.dumps(valores), encoding="utf-8")


# --- name detection --------------------------------------------------------------------------
for frase, esperado in [("Nyx, abre o navegador", True), ("Nix abre o navegador", True),
                        ("Onyx, que horas são?", True), ("ixi, peraí", False),
                        ("vou ali na cozinha", False), ("Nick, aumenta o volume", True)]:
    confere(f"cita o nome: {frase}", c.cita_o_nome(frase), esperado)
for frase, esperado in [("Nyx.", True), ("Ei, Nix?", True), ("Nyx abre o navegador", False)]:
    confere(f"só chamou: {frase}", c.so_chamou(frase), esperado)


# --- fakes -----------------------------------------------------------------------------------
class Voz:
    def __init__(self):
        self.ditos = []
        self.dizendo = ""

    def falar(self, texto):
        self.ditos.append(texto)

    async def terminar(self):
        await asyncio.sleep(0)

    async def preparar(self):
        pass

    def tocando(self):
        return False

    def calar(self):
        pass


class Mic:
    """Plays a script: (pause in seconds, text). None as text = nobody spoke until the deadline."""

    def __init__(self, roteiro, transcritor):
        self.roteiro, self.transcritor = list(roteiro), transcritor
        self.aberto, self.cortes = True, 0
        self.silence_seconds = 1.0
        self.adiantado = None

    def gravar(self, espera, mudo=None, fim=None):
        assert self.aberto, "listened with the microphone cut"
        if fim:                   # like the real one: a request that ends stops the listening
            limite = time.time() + 0.3
            while time.time() < limite:
                if fim():
                    return None
                time.sleep(0.01)
        if not self.roteiro:
            raise SystemExit      # end of the script
        pausa, texto = self.roteiro.pop(0)
        time.sleep(pausa)
        if texto is None:
            return None
        self.transcritor.proximo = texto
        return b"\0" * 6400       # 0.2 s

    def cortar(self):
        self.aberto = False
        self.cortes += 1

    def ligar(self):
        self.aberto = True


class Transcritor:
    proximo = ""
    pronto = threading.Event()
    idioma = "pt"

    def texto(self, pcm, rapido=False):
        return self.proximo


class Interruptor:
    def __init__(self):
        self.disparou = threading.Event()
        self.ouvido_parar = ""

    def ligar(self):
        pass

    def desligar(self):
        pass


class Cliente:
    async def get_context_usage(self):
        return {"totalTokens": 0}

    async def disconnect(self):
        pass


class Nada:
    def __getattr__(self, nome):
        async def assincrono(*a, **k):
            pass
        return assincrono


class Terminal:
    def fechar(self):
        pass

    async def executar(self, comando):
        pass


def conversa(roteiro, respostas=None, language="pt"):
    """Runs the loop until the script ends. Returns (requests sent to Claude, voice, mic)."""
    Transcritor.pronto.set()
    transcritor = Transcritor()
    voz, mic = Voz(), Mic(roteiro, transcritor)
    voz.modo = None
    conv = c.Conversa.__new__(c.Conversa)
    # Not the real __init__: it would open PowerShell and a browser.
    for nome, valor in dict(voz=voz, mic=mic, transcritor=transcritor, interruptor=Interruptor(),
                            trava=asyncio.Lock(), gerando=False, negado=False, nivel="NORMAL",
                            aplicado=c.NIVEIS["NORMAL"], esforco_fixo=None, modelo_fixo=None,
                            locais=[], terminal=Terminal(), mensagens=Nada(), email=Nada(),
                            uso_sessao={}, uso_anterior={}, uso_atendente={}, confirmar=set(),
                            atendente=None, tarefa=None, pedido="", pedido_inicio=0.0,
                            atividade="pensando", atividade_desde=0.0, pedidos=[],
                            esperando_resposta=False, confirmacao=None, fim_ultima=0.0,
                            saudar=lambda: None, pausar=False, inicio_ultima=0.0,
                            janela=(0.0, 0.0), perguntou=False, escuta_tudo=None,
                            ultima_variada=None, fio="", trocar_sessao=False,
                            trechos=c.deque(maxlen=40), uso_resumo={}).items():
        setattr(conv, nome, valor)
    conv.start_language(language)
    enviados = []
    respostas = dict(respostas or {})

    async def responder(cliente, pedido):
        resposta = respostas.get(pedido, "Pronto.")
        conv.dizer(resposta)
        conv.perguntou = resposta.rstrip().endswith("?")

    def iniciar(cliente, pedido):
        enviados.append(pedido)
        conv.tarefa = asyncio.get_running_loop().create_task(responder(cliente, pedido))

    async def sessao():
        return Cliente()

    async def senha():
        return True

    conv.iniciar, conv._nova_sessao, conv.pedir_senha = iniciar, sessao, senha
    try:
        asyncio.run(conv.rodar())
    except SystemExit:
        pass
    return enviados, voz, mic, conv


ajustes(follow_up_seconds=1, question_follow_up_seconds=2)

# 1. Right after "o que deseja?" no name is needed; later, only with the name.
enviados, voz, _, _ = conversa([
    (0, "abre o bloco de notas"),       # window of the greeting
    (1.5, "ixi, peraí"),                # outside the window, no name: ignored
    (0, "vou ali buscar um café"),      # still ignored
    (0, "Nix, fecha o bloco de notas"),
])
confere("pedidos que chegaram ao Claude", enviados,
        ["abre o bloco de notas", "Nix, fecha o bloco de notas"])

# 2. Within the follow-up window after her answer, no name; a question opens a longer window.
enviados, voz, _, _ = conversa([
    (0, "Nyx, manda mensagem para a Ana"),
    (1.2, "diga que chego às oito"),    # she asked: 2 s window
    (0, "Nyx, que horas são no Japão"),
    (1.5, "nossa, que tarde"),          # 1 s window over
], respostas={"Nyx, manda mensagem para a Ana": "O que escrevo?"})
confere("resposta à pergunta dela passa sem nome",
        enviados, ["Nyx, manda mensagem para a Ana", "diga que chego às oito",
                   "Nyx, que horas são no Japão"])

# 3. "Pare" without the name still goes through; "tchau" without the name does not end it.
enviados, voz, _, conv = conversa([(2.5, "tchau"), (0, "pare")])
confere("tchau sem nome não encerra", c.DESPEDIDA in voz.ditos, False)

# 4. "Nyx" alone: answered locally, no Claude; then the reply needs no name.
enviados, voz, _, _ = conversa([(1.5, "Nyx?"), (0, "liga a luz")])
confere("só o nome responde 'Pois não' sem Claude", (c.POIS_NAO in voz.ditos, enviados),
        (True, ["liga a luz"]))

# 5. "Escute tudo" turns the requirement off for the conversation.
enviados, voz, _, _ = conversa([(1.5, "Nyx, escute tudo"), (1.5, "abre a calculadora"),
                                (0, "Nyx, só com o nome"), (1.5, "abre o paint")])
confere("escute tudo / só com o nome", enviados, ["abre a calculadora"])

# 6. Claude answering IGNORAR stays silent.
enviados, voz, _, _ = conversa([(0, "ixi")], respostas={"ixi": "IGNORAR"})
confere("IGNORAR não é falado", any("IGNORAR" in d for d in voz.ditos), False)

# 7. Silence: cuts the microphone, warns, and the face turns it back on.
def clique_na_carinha():
    time.sleep(1.0)
    confere("estado da carinha com o microfone cortado",
            Path(os.environ["NYX_ESTADO"]).read_text(), "mudo")
    state.ARQUIVO_COMANDO.write_text("microfone", encoding="ascii")


threading.Thread(target=clique_na_carinha, daemon=True).start()
enviados, voz, mic, _ = conversa([(0, None), (0, "abre o paint")])
confere("avisa e corta o microfone", (c.MICROFONE_CORTADO in voz.ditos, mic.cortes), (True, 1))
confere("volta sem senha e sem nome logo depois", enviados, ["abre o paint"])

# 8. Locked screen (or too long): the conversation ends instead of staying unlocked.
c.tela_bloqueada = lambda: True
enviados, voz, mic, _ = conversa([(0, None), (0, "abre o paint")])
confere("tela bloqueada encerra a conversa cortada", (enviados, mic.aberto), ([], False))

# 9. "Hi Nyx": English phrases, English goodbye and confirmation; "Olá Nyx" stays in Portuguese.
c.tela_bloqueada = lambda: False
enviados, voz, _, conv = conversa([(1.5, "Nyx?"), (0, "open the notepad"), (0, "bye Nyx")],
                                  language="en")
confere("inglês: voz em inglês", (voz.modo, conv.transcritor.preferred), ("en", "en"))
confere("inglês: frases fixas", (c.english.yes() in voz.ditos, c.english.goodbye() in voz.ditos,
                                 enviados), (True, True, ["open the notepad"]))
confere("inglês: 'confirm' vale", (conv.confirmed("Confirm."), conv.confirmed("confirmo"),
                                   conv.confirmed("yes")), (True, True, False))
_, voz, _, conv = conversa([(0, "tchau Nyx")])
confere("português: despedida e confirmação",
        (voz.modo, c.DESPEDIDA in voz.ditos, conv.confirmed("confirm")), (None, True, False))

falante = c.Voz.__new__(c.Voz)
falante.modo, falante.usuario_en = "en", True
for frase, esperado in [("Done.", "en-us"), ("Your meeting is at three.", "en-us"),
                        ("São 3 horas e 10 minutos.", "pt-br"),
                        ("Excluir o arquivo de notas.", "pt-br")]:
    confere(f"voz na conversa em inglês: {frase}", falante.idioma_da_frase(frase), esperado)
falante.modo, falante.usuario_en = None, False
confere("voz na conversa em português", falante.idioma_da_frase("Pronto."), "pt-br")
confere("pedido de autorização em inglês",
        c.descrever("Bash", {"command": "rm x", "description": "Excluir x"}, "excluir",
                    in_english=True),
        "I need your permission, because this will delete something. Excluir x")

if "--mic" in sys.argv:
    mic = c.Microfone()
    time.sleep(0.5)
    confere("microfone captura", mic.fila.qsize() > 0, True)
    mic.cortar()
    time.sleep(0.5)
    confere("microfone cortado não captura", (mic.fluxo, mic.fila.qsize()), (None, 0))
    mic.ligar()
    time.sleep(0.5)
    confere("microfone volta a capturar", mic.fila.qsize() > 0, True)
    mic.cortar()

print("TUDO OK" if not falhas else f"{len(falhas)} FALHA(S)")
sys.exit(1 if falhas else 0)
