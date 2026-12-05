"""Conversation mode: your speech becomes text on the PC, goes to Claude, and the answer is spoken.

Network used: the text goes to Claude (Anthropic) and the answers go to
Microsoft (Thalita voice). The microphone audio never leaves the PC.
It is opened by nyx.py and ends by itself, freeing the memory.
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import array
import asyncio
import ctypes
import functools
import json
import logging
import os
import queue
import re
import sys
import sysconfig
import threading
import time
import unicodedata
import winsound
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from navegador import Navegador
from celular import Celular
from mensagens import Mensagens, descrever_envio, servico_da_ferramenta
from gmail import SENDING_ACTIONS, Gmail
import conectores
import config
import modo_jogo
import senha
import steam
import estado
import tempos
import web
from tempos import marcar
from terminal import Terminal
import kokoro_voz
import perfil
from fluxo import (AMBIGUAS, Fluxo, FluxoKokoro, gravar_em_contexto, sem_cortar,
                   tocar_fluxo)
from nyx import RESPOSTA, TAXA, VOLUME_MINIMO, tocar

PASTA = Path(__file__).resolve().parent
PASTA_WHISPER = PASTA / "whisper"
VOZ = "pt-BR-ThalitaMultilingualNeural"
VOZ_EN = "en-US-AvaMultilingualNeural"   # speaks real English, for the user to imitate
PALAVRAS_EN = set("the a an is are was were be to of and in on for with that this it you i my me we do does did not no yes can could would should have has had what how why when where who which your our they there here just like so but if or at by from as about will then than them too very really right now okay ok hello hi hey thanks thank please sorry want need let lets going gonna know think mean said say tell give get got make made good great nice well sure".split())
PALAVRAS_PT = set("o a os as um uma de do da dos das em no na nos nas para por com que e é eu você voce meu minha me se não nao sim está esta são sao foi ser ter tem tenho como mais mas ou já ja isso isto esse essa aqui ali pra pro então entao muito bem obrigado oi olá ola tá ta né ne vai vou fazer faz pode quero preciso".split())


def eh_ingles(texto):
    """English text (most words recognized)? Mixed goes to the Portuguese voice."""
    palavras = re.findall(r"[a-zà-ú']+", texto.lower())
    en = sum(p in PALAVRAS_EN for p in palavras)
    pt = sum(p in PALAVRAS_PT for p in palavras)
    return en >= 2 and en > pt * 1.5


def voz_do(texto):
    return VOZ_EN if eh_ingles(texto) else VOZ


PEDE_INGLES = re.compile(
    r"(only (in )?english|english only|in english only|speak (only )?english|talk (only )?in english|"
    r"(fale|fala|falar|responda|responde|responder|converse|conversa|conversar|fale so|so fale|apenas|somente) .*ingles|"
    r"(vamos|bora|quero|quer) (praticar|treinar|falar|conversar).*ingles|pratic\w+ (o )?ingles|practice english)")
PEDE_PORTUGUES = re.compile(
    r"(back to portuguese|speak portuguese|only portuguese|in portuguese now|"
    r"(fale|fala|falar|volte|volta|voltar|responda|responde|converse) .*portugues|portugues (agora|de novo|normal))")
ACENTOS_PT = re.compile(r"[ãõçáéíóúâêôà]", re.I)


def tem_cara_de_portugues(frase):
    palavras = re.findall(r"[a-zà-ú']+", frase.lower())
    return bool(ACENTOS_PT.search(frase)) or sum(p in PALAVRAS_PT for p in palavras) >= 1


def idioma_do(texto):
    return "en-us" if eh_ingles(texto) else "pt-br"
VELOCIDADE = "+8%"                # less drawn-out speech
# Voice engine (config.json, "voz"): kokoro, microsoft or mista (Portuguese on Microsoft and
# English on Kokoro). Without the local model files, everything comes out in the Microsoft voice.
def aplicar_motor(motor):
    """Sets the voice engine. May be called again when the user asks for another voice."""
    global MOTOR, KOKORO_PRONTA, KOKORO, KOKORO_CARREGAR, NOME_VOZ
    MOTOR = motor
    KOKORO_PRONTA = kokoro_voz.disponivel()
    KOKORO = KOKORO_PRONTA and MOTOR == "kokoro"        # ready-made phrases and fully local speech
    KOKORO_CARREGAR = KOKORO_PRONTA and MOTOR in ("kokoro", "mista")
    NOME_VOZ = (f"kokoro-{kokoro_voz.VOZ}-{kokoro_voz.VELOCIDADE}" if KOKORO
                else f"{VOZ}{VELOCIDADE}")


aplicar_motor(config.VOZ_MOTOR)
CONHECER = "--conhecer" in sys.argv      # "Faça a Nyx te conhecer" interview
if CONHECER:
    aplicar_motor("microsoft")           # as perguntas saem na voz da Microsoft
FIM_ENTREVISTA = config.com_tratamento(
    "Tudo bem, paramos por aqui. Obrigada por me contar. Quando quiser continuar, abra o "
    "Faça a Nyx te conhecer no Painel do Nyx")
FRASE_MOTOR = {"kokoro": "Pronto, agora falo com a voz local Kokoro.",
               "microsoft": "Pronto, agora falo com a voz da Microsoft.",
               "mista": "Pronto, voz mista: português na Microsoft e inglês na Kokoro."}


def pedido_de_voz(texto):
    """"Troque para a voz da Microsoft": returns kokoro, microsoft, mista or None."""
    t = normalizar(texto)
    if len(t.split()) > 16 or re.match(r"(como|qual|o que|quem|quando|onde|por que|porque|que )", t):
        return None
    if not re.search(r"\b(tro[cq]\w*|mud\w*|us[ae]\w*|volt\w*|coloc\w*|pon[hg]\w*|quero|passa\w*|"
                     r"escolh\w*|prefiro|ativ\w*|bota\w*|fal[ae]\w*)\b", t):
        return None
    voz = re.search(r"\bvoz\b", t)
    if voz and re.search(r"\b(mist[ao]|misturad[ao])\b", t):
        return "mista"
    if re.search(r"\bmicro ?soft\w*|\bthalita\b", t) or (voz and re.search(r"\b(online|nuvem)\b", t)):
        return "microsoft"
    if re.search(r"\b(k|c)o(k|c)o ?r[oua]\b", t) or (
            voz and re.search(r"\b(local|offline|kok\w*|coc\w*)\b", t)):
        return "kokoro"
    return None
# Request level -> (model, effort). Opus costs more: only when the user asks.
# The conversation opens at NORMAL: Haiku with medium effort.
NIVEIS = {"RAPIDO": ("haiku", "medium"), "NORMAL": ("haiku", "medium"),
          "DIFICIL": ("sonnet", "high"), "MAXIMO": ("opus", "high")}
# Chosen by keywords: instant and costs no tokens.
PEDE_MAXIMO = re.compile(r"\b(opus|pense bem|pensa bem|com calma)\b")
PEDE_DIFICIL = re.compile(r"\b(program(e|ar|acao)|codigo|script|bug|depur\w*|debug\w*|"
                          r"corrij\w*|conserta\w*|analis\w*|investig\w*|planej\w*|refator\w*|"
                          r"desenvolv\w*|implement\w*)\b")
PEDE_RAPIDO = re.compile(r"^(oi|ola|bom dia|boa tarde|boa noite|quanto e|quanto sao|abr[aei]\w*|"
                         r"paus[ae]\w*|cli(ca|que)\w*|fech[ae]\w*|volt[ae]\w*|entr[ae]\w*|"
                         r"pesquis[ae]\w*|toqu?[ae]\w*)\b|\bhaiku\b")
ESFORCOS = {"low": "baixo", "medium": "médio", "high": "alto", "xhigh": "extra alto",
            "max": "máximo"}
# Order matters: "extra alto" must be tested before "alto".
PALAVRAS_ESFORCO = (("xhigh", r"extra alto|muito alto|x ?high"), ("max", r"maximo|max"),
                    ("high", r"alto|high"), ("medium", r"medio|medium|normal"),
                    ("low", r"baixo|minimo|low|leve"), ("auto", r"automatico|auto|padrao"))
# If the utterance has only these words, it is an adjustment command and does not go to Claude.
SO_AJUSTE = set("""mude muda mudar troque troca trocar coloque coloca colocar bote bota use usa
    usar defina define deixe deixa ajuste ajusta altere altera aumente aumenta aumentar diminua
    diminui diminuir reduza reduz reduzir volte volta voltar o a de do da seu para pra no na em
    com um pouco mais menos nivel esforco modo agora ai por favor quero queria que voce
    pode poderia qual e esta atual extra muito alto high x xhigh maximo max medio medium normal
    baixo minimo low leve automatico auto padrao""".split()) | set(config.NOMES)
# How Whisper tends to write the model names spoken in Portuguese.
APELIDOS = (
    ("haiku", re.compile(r"\b([hr]{0,2}a[iy] ?[ouiy]? ?[ck]u|[hr]?ai ?k[oa]i?|haico|"
                         r"high ?[ck]u|hi ?ku|reiku|heiku)\b")),
    ("sonnet", re.compile(r"\b(sonn?ett?[eio]?|so ?net[ei]?|sonit[ei]?|sonato|solet[eio]?)\b")),
    ("opus", re.compile(r"\b(h?opu[sz]|opos|opis|o pus|oppus)\b")),
)
MODELOS = {"haiku": "Haiku", "sonnet": "Sonnet", "opus": "Opus"}
SO_MODELO = set("""haiku sonnet opus modelo modelos usando usa esta voce qual automatico pro
    ao pelo esse este entao""".split())
LIMITE_CONTEXTO = 40000           # tokens; above this the session starts over from scratch
BLOCO = 1600                      # 0,1 s
FIM_DE_FALA = 5                   # silence blocks (0.5 s); raise it if it cuts your speech
FIM_DE_FALA_EN = 20               # in English you think the sentence through: waits 2 s if it looks incomplete
FIM_DE_FALA_EN_FRASE = 7          # in English, a sentence that already ends in . ? ! is cut at 0.7 s
ADIANTAR = 3                      # with this much silence (0.3 s) the transcription already starts
ESPERA_CONVERSA = 120             # seconds without speech until it ends
ESPERA_CONFIRMACAO = 15
ESPERA_SENHA = 10
TENTATIVAS_SENHA = 3
DESPEDIDAS = {"tchau", "ate mais", "encerrar", "encerrar conversa", "pode encerrar",
              *(f"{d} {n}" for d in ("tchau", "ate mais") for n in config.NOMES)}
CONFIRMACOES = {"confirmo", "sim confirmo", "eu confirmo", "confirmado"}
_NOME = config.CHAMADOS[0]
FRASES_PARAR = [f"pare {_NOME}", f"para {_NOME}", f"{_NOME} pare", f"{_NOME} para",
                f"chega {_NOME}", f"{_NOME} chega", "pare", "para", "chega", _NOME, "[unk]"]
# Only "pare <name>" and "chega <name>": "para" and the reversed order caused false cuts.
PARAR = re.compile(rf"\b(pare|chega) ({config.alternativas(config.CHAMADOS)})\b")
# Only these actions ask for confirmation: deleting (or destroying) something and touching this program.
EXCLUI = re.compile(r"""(?ix)
    (?<![\w-])(rm|rmdir|rd|del|erase|ri|clc|shred|unlink|truncate|diskpart|sdelete|
        mkfs(\.\w+)?|clear-content|clear-recyclebin|format-volume|clear-disk|
        remove-[a-z]+|rp)(?![\w-])
  | (?<![\w-])-delete\b | \bformat(\.com)?\s+[a-z]: | \bdd\s[^|;&]*of=
  | \bgit\b[^|;&]*\s(clean|restore|reset\s+--hard|checkout\s+(--|\.)|stash\s+(drop|clear)|
        branch\s[^|;&]*-d|push\s[^|;&]*(--force|--delete|-f\b))
  | \b(reg|schtasks|sc|vssadmin|wmic|net|winget|choco|pip|npm)(\.exe)?\b[^|;&]*
        [\s/](delete|uninstall)\b
  | \bdocker\b[^|;&]*\s(rm|rmi|prune|down)\b
  | \b(uninstall|purge)\b | --unregister | \brobocopy\b.*/(mir|purge) | \brsync\b.*--delete
  | \bcipher\s+/w | rmtree | os\.remove | \.unlink\( | removedirs | rmsync | unlinksync
  | \.delete\( | \]::delete | deletefile | deletedirectory
  | \bdrop\s+(table|database|schema) | \bdelete\s+from\b
  | \s-e(nc|ncodedcommand)?\s+[a-z0-9+/=]{16,}      # encoded command: unreadable
""")
DIZ_QUE_EXCLUI = re.compile(r"(?i)\b(exclu|apag|delet|remov|desinstal)\w*")
# Description that declares deletion ("sem apagar arquivos" or "apagar o texto" do not count).
DECLARA_EXCLUSAO = re.compile(r"(?i)^\s*(exclu|delet|desinstal)\w*")
# Browser script that aims at a delete button or item (the Delete key does not count).
CLIQUE_QUE_EXCLUI = re.compile(
    r"(?i)(get_by_\w+|locator|click)\([^\n]*?(exclu|apag|delet|remov|desinstal)")
PROTEGIDOS = re.compile(
    r"(?i)nyx\.py|conversa\.py|voz_regras|senha\.py|definir-senha|conectores\.(py|json|cmd)"
    r"|\\Nyx\\")
DIAS = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira",
        "sábado", "domingo")
# Short phrases are kept on disk and play without waiting for the voice service.
DESPEDIDA = config.com_tratamento("Até mais")
EM_ESPERA = config.com_tratamento("Vou voltar a ficar em espera")
FRASES_PRONTAS = ("Diga a senha.", "Senha incorreta.", "Liberado.", "Pronto.","Um momento.", "Está autorizado.", "Não vou fazer.",
                  DESPEDIDA, EM_ESPERA,
                  "De nada.", "Esforço baixo.", "Esforço médio.", "Esforço alto.",
                  "Esforço extra alto.", "Esforço máximo.", "Esforço automático.",
                  "Modelo Haiku.", "Modelo Sonnet.", "Modelo Opus.", "Modelo automático.")
PASTA_FRASES = PASTA / "frases"
# Questions about progress: answered by the program, instantly and with no tokens.
PEDE_SITUACAO = re.compile(
    r"\b(o que( que)?( e que)?( voce)? (esta|ta) (fazendo|acontecendo)|que que (voce )?(esta|ta) fazendo|"
    r"travou|travado|ja (terminou|acabou|fez|foi|conseguiu)|terminou|falta muito|vai demorar|"
    r"(esta|ta) ai|(esta|ta) me ouvindo|como (esta|ta) indo|status|em que pe)\b")
PEDE_MODO_JOGO = re.compile(
    rf"((ok|ei|{config.alternativas(config.NOMES)}|por favor|agora) )*"
    r"((ativ\w*|lig\w*|entr\w*|inici\w*|coloc\w*|coloqu\w*|bot[ae]\w*) )?"
    r"((o|no|em) )?modo (de )?(jogo|jogos|game|gamer)"
    rf"( (ai|agora|por favor|{config.alternativas(config.NOMES)}))*")
REGRAS_ATENDENTE = """Você atende o usuário por voz enquanto outro agente executa o pedido dele.
Cada mensagem traz entre colchetes o pedido em andamento e o que o agente faz agora.
Pergunta: responda em uma frase curta, no idioma do usuário (português do Brasil ou
inglês), sem markdown. Não invente
progresso além do que está nos colchetes.
Pedido novo de ação, ou correção do pedido em andamento: responda só PEDIDO.
Ruído, frase sem sentido ou conversa que não é com você: responda só IGNORAR."""
# Orders to stop.
FORTES = {"pare", "chega", "stop", "silencio", "cancela", "cancele", "calado"}
PALAVRAS_PARAR = FORTES | {"para", "parar", "cala"}
APOIO_PARAR = (set("ai agora por favor ja de falar pode isso a boca".split())
               | {palavra for n in config.NOMES for palavra in n.split()})
# How Whisper tends to write the name said over the voice ("para Nyx" becomes "para mix").
VARIANTES_NOME = ({palavra for n in config.NOMES for palavra in n.split()}
                  | set("onyx onix mix vix mics nyks niques claudio claude cloud nick".split()))
JANELA_PARAR = 2.0                # seconds of audio analyzed at a time
FANTASMAS = ("amara org", "legendas pela comunidade", "inscreva se no canal")


def normalizar(texto):
    sem_acento = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", sem_acento))


def e_despedida(texto):
    """Goodbye, even when Whisper hears the wrong name ("tchau Lix", "tchau Nix")."""
    palavras = normalizar(texto).split()
    if " ".join(palavras) in DESPEDIDAS:
        return True
    if palavras[:1] in (["tchau"], ["xau"], ["adeus"]):
        return len(palavras) <= 2
    return palavras[:2] == ["ate", "mais"] and len(palavras) <= 3


def limpar_para_voz(texto):
    texto = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", texto)
    texto = re.sub(r"https?://\S+", "um link", texto)
    # If the voice itself said the name, it could trigger "pare <name>".
    texto = re.sub(rf"(?i)(?<![\w-])({re.escape(config.NOME)})(?![\w-])",
                   "assistente", texto)
    # The voice makes a long pause at the comma of the vocative ("até mais... senhor").
    if config.TRATAMENTO:
        texto = re.sub(rf"(?i),\s*({re.escape(config.TRATAMENTO)})\b", r" \1", texto)
    return re.sub(r"[*`#_|>]+", " ", texto).strip()


class Microfone:
    parcial = None                    # function that starts transcribing before the end
    adiantado = None                  # Future of that transcription, if it is still valid
    idioma = None                     # function that returns "pt"/"en" for the last transcribed utterance

    def __init__(self):
        import sounddevice as sd
        self.copia = None             # fila do Interruptor
        self.fila = queue.Queue(maxsize=100)
        self.volumes = deque(maxlen=100)
        self.fluxo = sd.RawInputStream(samplerate=TAXA, blocksize=BLOCO, dtype="int16",
                                       channels=1, callback=self._capturar)
        self.fluxo.start()

    def _capturar(self, dados, quadros, tempo, status):
        for fila in (self.fila, self.copia):
            try:
                if fila is not None:
                    fila.put_nowait(bytes(dados))
            except queue.Full:
                pass

    def _frase_completa(self):
        """The early transcription is already done and ends like a finished sentence."""
        futuro = self.adiantado
        if not futuro or not futuro.done() or futuro.exception():
            return False
        return futuro.result().rstrip().endswith((".", "?", "!"))

    def gravar(self, espera, mudo=None, fim=None):
        """Returns the PCM of an utterance, or None if nobody speaks within `espera` seconds.

        `mudo()` discards the sound (the voice itself playing); `fim()` ends the listening
        when no speech is in progress. `espera` None listens with no deadline.
        """
        with self.fila.mutex:          # discard what played before
            self.fila.queue.clear()
        anteriores, fala = deque(maxlen=5), []
        self.adiantado = None
        seguidos = silencio = blocos = 0
        while True:
            if not fala and fim and fim():
                return None
            bloco = self.fila.get(timeout=5)
            if mudo and mudo():
                fala = []
                anteriores.clear()
                seguidos = silencio = 0
                continue
            amostras = array.array("h", bloco)[::4]
            rms = (sum(a * a for a in amostras) / len(amostras)) ** 0.5
            self.volumes.append(rms)
            ruido = sorted(self.volumes)[len(self.volumes) // 5]
            com_som = rms > max(VOLUME_MINIMO, ruido * 2.5)
            if not fala:
                blocos += 1
                anteriores.append(bloco)
                seguidos = seguidos + 1 if com_som else 0
                if seguidos >= 2:
                    fala = list(anteriores)
                elif espera is not None and blocos * BLOCO / TAXA >= espera:
                    return None
            else:
                fala.append(bloco)
                silencio = 0 if com_som else silencio + 1
                if com_som:
                    self.adiantado = None       # you kept talking: the early transcription is no longer valid
                elif silencio == ADIANTAR and self.parcial:
                    self.adiantado = self.parcial(b"".join(fala))
                limite = FIM_DE_FALA
                if self.idioma and silencio >= FIM_DE_FALA and self.adiantado:
                    try:    # the early transcription already says whether you are speaking English
                        self.adiantado.result(timeout=2)
                    except Exception:
                        pass
                if self.idioma and self.idioma() == "en":
                    limite = FIM_DE_FALA_EN_FRASE if self._frase_completa() else FIM_DE_FALA_EN
                if silencio >= limite or len(fala) * BLOCO / TAXA >= 60:
                    if silencio < limite:
                        self.adiantado = None
                    return b"".join(fala)


def preparar_dlls():
    """NVIDIA DLLs installed by pip."""
    base = Path(sysconfig.get_paths()["purelib"]) / "nvidia"
    for pasta in base.glob("*/bin"):
        os.add_dll_directory(str(pasta))
        os.environ["PATH"] = f"{pasta}{os.pathsep}{os.environ['PATH']}"


@functools.cache
def modelo_vosk():
    from vosk import Model, SetLogLevel
    SetLogLevel(-1)
    return Model(str(PASTA / "model"))


class Transcritor:
    """Local Whisper. Uses the graphics card and falls back to the CPU if it cannot."""

    def __init__(self):
        self.pronto = threading.Event()
        self.trava = threading.Lock()
        self.modelo = None
        self.idioma = "pt"            # language of the last utterance (pt or en)
        self.fila_adiantada = ThreadPoolExecutor(max_workers=1)
        threading.Thread(target=self._carregar, daemon=True).start()

    def adiantar(self, pcm):
        return self.fila_adiantada.submit(self.texto, pcm)

    def _carregar(self):
        try:
            preparar_dlls()
            import numpy as np
            from faster_whisper import WhisperModel
            try:
                modelo = WhisperModel("large-v3-turbo", device="cuda",
                                      compute_type="int8_float16",
                                      download_root=str(PASTA_WHISPER), local_files_only=True)
                list(modelo.transcribe(np.zeros(TAXA, dtype=np.float32), language="pt")[0])
                logging.info("Whisper na placa de vídeo")
            except Exception as erro:
                logging.warning("Sem GPU (%r); usando CPU", erro)
                modelo = WhisperModel("small", device="cpu", compute_type="int8",
                                      download_root=str(PASTA_WHISPER), local_files_only=True)
            self.modelo = modelo
        except Exception:
            logging.exception("Falha ao carregar o Whisper")
        finally:
            self.pronto.set()

    def _idioma(self, audio):
        """pt or en. Short or doubtful speech stays Portuguese."""
        try:
            _, _, todas = self.modelo.detect_language(audio)
            prob = dict(todas)
            idioma = "en" if prob.get("en", 0) > 1.2 * prob.get("pt", 0) else "pt"
        except Exception:
            idioma = "pt"
        self.idioma = idioma
        return idioma

    def texto(self, pcm, rapido=False):
        import numpy as np
        self.pronto.wait()
        if self.modelo is None:
            raise RuntimeError("Whisper indisponível")
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768
        extras = ({"beam_size": 1, "temperature": 0.0} if rapido else
                  {"beam_size": 5,
                   "hotwords": f"{config.NOME}, Haiku, Sonnet, Opus, tokens"})
        with self.trava:
            idioma = "pt" if rapido else self._idioma(audio)
            trechos, _ = self.modelo.transcribe(audio, language=idioma, vad_filter=True,
                                                condition_on_previous_text=False, **extras)
            texto = " ".join(t.text.strip() for t in trechos
                             if not (t.no_speech_prob > 0.6 and t.avg_logprob < -1)).strip()
        if any(f in normalizar(texto) for f in FANTASMAS):
            return ""
        return texto


class Voz:
    """Speaks the text in blocks: the first sentence right away, whatever piles up later goes together.

    Joining sentences keeps the intonation natural and avoids pauses between them.
    """

    def __init__(self):
        self.textos = asyncio.Queue()
        self.audios = asyncio.Queue(maxsize=1)
        self.geracao = 0              # changes when told to be quiet
        self.fim_da_fala = None
        self.modo = None              # "en": English only, until the user asks for Portuguese
        self.usuario_en = False       # the user's last utterance was in English
        self.dizendo = ""
        self.ditos = deque(maxlen=4)  # (end, text) of the utterances just played
        self.tarefas = [asyncio.create_task(self._sintetizador()),
                        asyncio.create_task(self._tocador())]

    def idioma_da_frase(self, frase):
        """Voice language for this sentence: real English comes out with English phonemes."""
        if self.modo == "en" or eh_ingles(frase):
            return "en-us"
        if self.usuario_en and not tem_cara_de_portugues(frase):
            return "en-us"
        return "pt-br"

    def falar(self, texto):
        texto = limpar_para_voz(texto)
        if not re.search(r"\w", texto):
            return
        logging.info("Claude: %s", texto)
        marcar("texto", texto=texto[:120])
        self.textos.put_nowait((self.geracao, texto))

    def dito_recente(self):
        """What the voice is saying or has just said (to ignore its own echo)."""
        limite = time.time() - JANELA_PARAR - 0.5
        return " ".join([t for fim, t in self.ditos if fim > limite] + [self.dizendo])

    def tocando(self):
        """Is the voice's own sound coming out now (or did it just come out)?"""
        return bool(self.dizendo) or bool(self.ditos and time.time() - self.ditos[-1][0] < 0.4)

    def calar(self):
        """Stops the current sound and discards everything that was in the queue."""
        self.geracao += 1

    async def _gravar(self, texto, destino):
        import edge_tts
        parcial = destino.with_suffix(".parcial")
        if KOKORO:
            try:
                await asyncio.to_thread(kokoro_voz.gravar_mp3, texto, idioma_do(texto), destino)
                return destino
            except Exception:
                logging.exception("Falha ao gravar frase com a Kokoro")
                return None
        for tentativa in (1, 2):
            try:
                if normalizar(texto) in AMBIGUAS:
                    gravacao = gravar_em_contexto(texto, VOZ, VELOCIDADE, parcial)
                else:
                    gravacao = edge_tts.Communicate(
                        sem_cortar(texto), VOZ, rate=VELOCIDADE).save(str(parcial))
                await asyncio.wait_for(gravacao, 30)
                parcial.replace(destino)
                return destino
            except Exception as erro:
                logging.warning("Falha na voz (tentativa %s): %r", tentativa, erro)
        return None

    def _pronta(self, texto):
        """Path on disk if it is a ready-made phrase, otherwise None."""
        for frase in FRASES_PRONTAS:
            if normalizar(frase) == normalizar(texto):
                return PASTA_FRASES / f"{NOME_VOZ}-{normalizar(frase).replace(' ', '-')}.mp3"
        return None

    async def preparar(self):
        PASTA_FRASES.mkdir(exist_ok=True)
        if KOKORO_CARREGAR:
            await asyncio.to_thread(kokoro_voz.carregar)
        await asyncio.gather(*(self._gravar(f, self._pronta(f)) for f in FRASES_PRONTAS
                               if not self._pronta(f).exists()))

    async def _sintetizador(self):
        while True:
            itens = [await self.textos.get()]
            # Short blocks: they generate fast and do not stall the voice on long answers.
            while not self.textos.empty() and sum(len(t) for _, t in itens) < 250:
                itens.append(self.textos.get_nowait())
            texto = " ".join(t for g, t in itens if g == self.geracao)
            audio = None              # ready-made phrase file, or Fluxo
            inicio = time.time()
            if texto:
                pronta = self._pronta(texto)
                if pronta and pronta.exists():
                    audio = pronta
                else:
                    # Mixed: only what comes out in English uses Kokoro.
                    local = KOKORO or (KOKORO_CARREGAR and self.idioma_da_frase(texto) == "en-us")
                    fluxo = (FluxoKokoro(texto, self.idioma_da_frase) if local
                             else Fluxo(texto, voz_do(texto), VELOCIDADE))
                    # If told to be quiet, abandons the generation instead of waiting for the service.
                    while not fluxo.chegou.is_set() and itens[-1][0] == self.geracao:
                        await asyncio.sleep(0.02)
                    if local and not fluxo.ok and itens[-1][0] == self.geracao:
                        logging.warning("Kokoro sem som: usando a voz da Microsoft")
                        fluxo = Fluxo(texto, voz_do(texto), VELOCIDADE)
                        while not fluxo.chegou.is_set() and itens[-1][0] == self.geracao:
                            await asyncio.sleep(0.02)
                    if fluxo.ok:
                        audio = fluxo
                    else:
                        fluxo.tarefa.cancel()
                marcar("voz_pronta", levou=round(time.time() - inicio, 2),
                       gravada=isinstance(audio, Path), letras=len(texto))
            await self.audios.put((itens[-1][0], texto, audio, len(itens)))

    async def _tocador(self):
        while True:
            geracao, texto, audio, quantos = await self.audios.get()
            try:
                if texto and geracao == self.geracao:
                    if audio:
                        if self.fim_da_fala:
                            logging.info("Atraso até a voz: %.1f s (mais %.1f s de silêncio)",
                                         time.time() - self.fim_da_fala,
                                         FIM_DE_FALA * BLOCO / TAXA)
                            self.fim_da_fala = None
                        marcar("som_inicio")
                        self.dizendo = texto
                        tocador = tocar if isinstance(audio, Path) else tocar_fluxo
                        try:
                            await asyncio.to_thread(tocador, audio,
                                                    lambda: geracao != self.geracao)
                        except Exception as erro:
                            logging.error("Falha ao tocar a voz: %r", erro)
                            winsound.Beep(300, 400)
                        self.ditos.append((time.time(), texto))
                        self.dizendo = ""
                        marcar("som_fim")
                    else:
                        winsound.Beep(300, 400)
            finally:
                if isinstance(audio, Fluxo):
                    audio.tarefa.cancel()
                for _ in range(quantos):
                    self.textos.task_done()

    async def terminar(self):
        await self.textos.join()
        await asyncio.sleep(0.3)      # lets the echo die out


def e_ordem_de_parar(texto):
    """Is the whole utterance an order to stop? ("pare", "chega, Nyx", "para ai")."""
    palavras = normalizar(texto).split()
    return (0 < len(palavras) <= 5 and set(palavras) <= PALAVRAS_PARAR | APOIO_PARAR
            and bool(set(palavras) & PALAVRAS_PARAR))


def e_pare(texto):
    """Only "pare" or "parar" end the interview; Whisper misunderstands "chega" and "para"."""
    return bool({"pare", "parar"} & set(normalizar(texto).split()))


def mandou_parar(ouvido, dito):
    """Procura a ordem no que o microfone captou enquanto a voz dizia `dito`."""
    palavras = normalizar(ouvido).split()
    ditas = set(normalizar(dito).split())
    if FORTES & set(palavras) - ditas:
        return True
    for palavra in palavras:      # stuck together: "paramix"
        if palavra[:4] in ("para", "pare") and palavra[4:] in VARIANTES_NOME:
            return True
    for posicao, palavra in enumerate(palavras):
        # "para" is too common: it only counts alone or followed by "claude", "ai", "agora".
        if palavra in ("para", "parar") and (
                len(palavras) == 1
                or palavras[posicao + 1:posicao + 2] in [["ai"], ["agora"], *([n] for n in VARIANTES_NOME)]):
            if not (len(palavras) == 1 and palavra in ditas):
                return True
    return False


class Interruptor:
    """While Claude speaks or works, waits for an order to stop or Ctrl+Alt+X.

    Two ears: Vosk ("pare Nyx", immediate) and Whisper, which transcribes the
    last seconds and ignores the words the voice itself is saying.
    """

    def __init__(self, mic=None, transcritor=None, voz=None):
        from vosk import KaldiRecognizer
        self.rec = KaldiRecognizer(modelo_vosk(), TAXA,
                                   json.dumps(FRASES_PARAR, ensure_ascii=False))
        self.transcritor, self.voz = transcritor, voz
        self.fila = queue.Queue(maxsize=100)
        self.recentes = deque(maxlen=int(JANELA_PARAR * TAXA / BLOCO))
        self.ativo = threading.Event()
        self.disparou = threading.Event()
        self.ouvido_parar = ""        # last utterance that ordered a stop (the interview only ends with "pare")
        self.reiniciar = False
        if mic:
            mic.copia = self.fila
        threading.Thread(target=self._vigiar, daemon=True).start()
        if transcritor:
            threading.Thread(target=self._transcrever, daemon=True).start()

    def ligar(self):
        with self.fila.mutex:
            self.fila.queue.clear()
        self.reiniciar = True
        self.ativo.set()

    def desligar(self):
        self.ativo.clear()

    def _disparar(self, origem):
        if self.ativo.is_set() and not self.disparou.is_set():
            logging.info("Interrompido por %s", origem)
            marcar("interrompido", origem=origem)
            self.disparou.set()

    def ouviu_parar(self, bloco):
        if self.rec.AcceptWaveform(bloco):
            texto = json.loads(self.rec.Result())["text"]
        else:
            texto = json.loads(self.rec.PartialResult())["partial"]
        achou = bool(PARAR.search(texto))
        if achou:
            self.ouvido_parar = texto
        return achou

    def _vigiar(self):
        tecla = ctypes.windll.user32.GetAsyncKeyState
        while True:
            try:
                bloco = self.fila.get(timeout=0.05)
            except queue.Empty:
                bloco = None
            if not self.ativo.is_set() or self.disparou.is_set():
                self.recentes.clear()
                continue
            if self.reiniciar:
                self.rec.Reset()
                self.recentes.clear()
                self.reiniciar = False
            if estado.comando("parar"):          # click on the face while it speaks
                self._disparar("mouse")
            elif all(tecla(k) & 0x8000 for k in (0x11, 0x12, 0x58)):
                self._disparar("atalho")
            elif bloco:
                self.recentes.append(bloco)
                if self.ouviu_parar(bloco):
                    self._disparar("voz")

    def conferir(self, pcm, dito):
        """True if the audio stretch contains an order to stop."""
        ouvido = self.transcritor.texto(pcm, rapido=True)
        if ouvido and mandou_parar(ouvido, dito):
            logging.info("Ouvi %r por cima da fala", ouvido)
            self.ouvido_parar = ouvido
            return True
        if ouvido:                      # to find out why a "pare" was not picked up
            logging.info("Por cima ouvi %r (não é ordem de parar)", ouvido)
            marcar("ouvido_por_cima", texto=ouvido[:120])
        return False

    def _transcrever(self):
        while True:
            time.sleep(0.4)
            if not self.ativo.is_set() or self.disparou.is_set():
                continue
            blocos = list(self.recentes)
            if len(blocos) < 4:
                continue
            # Only uses the graphics card if there was sound in this stretch.
            if max(max(array.array("h", b), default=0) for b in blocos) < VOLUME_MINIMO * 4:
                continue
            try:
                dito = self.voz.dito_recente() if self.voz else ""
                if self.conferir(b"".join(blocos), dito):
                    self._disparar("voz")
            except Exception as erro:
                logging.warning("Falha ao procurar ordem de parar: %r", erro)
                time.sleep(2)


# Files holding passwords or sessions: no tool may read, change or send them.
PROTECTED_FILES = ("senha.json", "gmail.json", "mensageiros/perfis")


def touches_protected_file(tool_input):
    text = str(tool_input).lower().replace("\\\\", "/").replace("\\", "/")
    return any(name in text for name in PROTECTED_FILES)


def motivo_confirmacao(ferramenta, dados):
    """Returns "excluir", "programa" or None when the action is allowed."""
    comando = str(dados.get("command", ""))
    if comando:
        if (EXCLUI.search(comando)
                or DECLARA_EXCLUSAO.search(str(dados.get("description", "")))):
            return "excluir"
        return "programa" if PROTEGIDOS.search(comando) else None
    if ferramenta.endswith("__steam"):
        return "excluir" if dados.get("acao") == "desinstalar" else None
    if ferramenta.endswith("navegador"):
        alvo = str(dados.get("alvo", ""))
        if dados.get("acao") == "script":
            tudo = f"{alvo}\n{dados.get('texto', '')}"
            codigo = str(dados.get("texto", ""))
            if (DECLARA_EXCLUSAO.search(alvo) or EXCLUI.search(codigo)
                    or CLIQUE_QUE_EXCLUI.search(codigo)):
                return "excluir"
            return "programa" if PROTEGIDOS.search(tudo) else None
        clica = dados.get("acao") in ("clicar", "tecla")
        return "excluir" if clica and DIZ_QUE_EXCLUI.search(alvo) else None
    if re.search(r"(?i)delete|remove|uninstall|destroy|drop|trash|excluir|apagar",
                 ferramenta):
        return "excluir"
    if ferramenta in ("Write", "Edit", "NotebookEdit"):
        alvo = dados.get("file_path") or dados.get("notebook_path")
        if not alvo:
            return None
        alvo = (Path.home() / alvo).resolve()
        esvazia = (ferramenta == "Write" and not str(dados.get("content", "")).strip()
                   and alvo.exists() and alvo.stat().st_size > 0)
        if esvazia or dados.get("edit_mode") == "delete":
            return "excluir"
        # Without this, malicious text could order removal of the confirmation itself.
        if alvo.is_relative_to(PASTA) and alvo.suffix.lower() in (".py", ".md", ".pth", ".cmd"):
            return "programa"
    return None


def descrever(ferramenta, dados, motivo, acao_falada=None):
    """Confirmation request in natural language. The full command stays only in the log."""
    porque = {"excluir": "isto vai excluir algo",
              "celular": "isto pode enviar, pagar ou instalar algo no celular",
              "conector": "este conector pede confirmação",
              "mensagem": "isto envia uma mensagem em seu nome",
              "email": "isto envia um e-mail em seu nome",
              }.get(motivo, "isto mexe no meu próprio programa")
    if acao_falada:
        return f"Preciso da sua autorização, porque {porque}: {acao_falada.rstrip('. ')}"
    alvo = dados.get("file_path") or dados.get("notebook_path")
    if dados.get("command"):
        acao = str(dados.get("description") or "executar um comando sem descrição")
    elif ferramenta.endswith("__steam"):
        acao = f"desinstalar o jogo {dados.get('alvo', '')}"
    elif ferramenta.endswith("navegador") and dados.get("acao") == "script":
        acao = str(dados.get("alvo") or "executar um script sem descrição no navegador")
    elif ferramenta.endswith("navegador"):
        acao = f"clicar em {alvo_clicado}" if (alvo_clicado := dados.get("alvo")) else "clicar"
    elif alvo:
        acao = f"alterar o arquivo {Path(alvo).name}"
    else:
        acao = f"usar a ferramenta {ferramenta.replace('_', ' ')}"
    return f"Preciso da sua autorização, porque {porque}: {acao.rstrip('. ')}"


def pergunta_situacao(texto):
    pedido = normalizar(texto)
    return len(pedido.split()) <= 12 and bool(PEDE_SITUACAO.search(pedido))


def atividade_de(ferramenta, dados):
    """What the tool is doing, in words to speak."""
    if dados.get("command"):
        frase = str(dados.get("description") or "rodando um comando")
    elif ferramenta == "mcp__email__gmail":
        frase = {"search": "procurando e-mails", "read": "lendo o e-mail"}.get(
            dados.get("action"), "mandando o e-mail")
    elif servico_da_ferramenta(ferramenta):
        frase = {"conversas": "olhando as conversas", "ler": "lendo as mensagens",
                 "enviar": "mandando a mensagem"}.get(dados.get("acao"), "olhando as mensagens")
    elif ferramenta.endswith("navegador"):
        acao, alvo = dados.get("acao"), str(dados.get("alvo") or "")
        frase = alvo if acao == "script" and alvo else {
            "abrir": "abrindo uma página", "clicar": f"clicando em {alvo}",
            "escrever": "escrevendo no navegador", "ver": "lendo a página",
        }.get(acao, "mexendo no navegador")
    else:
        frase = {"Read": "lendo um arquivo", "Write": "gravando um arquivo",
                 "Edit": "alterando um arquivo", "Glob": "procurando arquivos",
                 "Grep": "procurando em arquivos", "WebSearch": "pesquisando na internet",
                 "WebFetch": "lendo uma página da internet",
                 "mcp__steam__steam": "usando a Steam",
                 "mcp__web__web": "consultando a internet",
                 "mcp__celular__celular": "mexendo no celular",
                 }.get(ferramenta, "usando uma ferramenta")
    return frase[:120].rstrip(". ")


def pede_modo_jogo(texto):
    """Only the direct order: "modo jogo", "ativa o modo jogo", "entrar no modo gamer"."""
    return bool(PEDE_MODO_JOGO.fullmatch(normalizar(texto)))


def com_data(texto, nota=""):
    """Adds date and time to the request, so Claude does not need a tool."""
    agora = datetime.now()
    return (f"[Agora: {DIAS[agora.weekday()]}, {agora:%d/%m/%Y %H:%M}. {nota}"
            f"Informação automática.]\n{texto}")


def escolher_nivel(texto, anterior):
    pedido = nomes_de_modelo(normalizar(texto))
    if "sonnet" in pedido.split():
        return "NORMAL"
    if PEDE_MAXIMO.search(pedido):
        return "MAXIMO"
    if PEDE_DIFICIL.search(pedido):
        return "DIFICIL"
    if PEDE_RAPIDO.search(pedido):
        return "RAPIDO"
    # "Faz isso", "tente de novo": continues the hard task.
    if anterior in ("DIFICIL", "MAXIMO") and len(pedido.split()) <= 6:
        return anterior
    return "NORMAL"


def nomes_de_modelo(pedido):
    """Replaces the spoken variants with the right name. Receives already normalized text."""
    for nome, padrao in APELIDOS:
        pedido = padrao.sub(nome, pedido)
    return pedido


def pedido_de_modelo(texto):
    """Returns (model, "auto", "qual" or None, whether the utterance is only this adjustment)."""
    pedido = nomes_de_modelo(normalizar(texto))
    palavras = set(pedido.split())
    so_ajuste = palavras <= SO_AJUSTE | SO_MODELO
    for nome in MODELOS:
        if nome in palavras:
            return nome, so_ajuste
    if "modelo" in palavras and so_ajuste:
        if palavras & {"automatico", "auto", "padrao"}:
            return "auto", True
        if "qual" in palavras:
            return "qual", True
    return None, False


def pedido_de_esforco(texto, atual):
    """Returns (effort or None, whether the utterance is only the adjustment). "auto" goes back to automatic choice."""
    pedido = nomes_de_modelo(normalizar(texto))
    palavras = pedido.split()
    if "esforco" not in palavras:
        return None, False
    so_ajuste = set(palavras) <= SO_AJUSTE | SO_MODELO
    depois = pedido[pedido.index("esforco"):]
    # In sentences with a task, the level must come together with the word "esforço".
    onde = pedido if so_ajuste else depois[:30]
    for nivel, padrao in PALAVRAS_ESFORCO:
        if re.search(rf"\b({padrao})\b", onde):
            return nivel, so_ajuste
    passo = (1 if re.search(r"\b(aument\w*|mais)\b", pedido)
             else -1 if re.search(r"\b(diminu\w*|reduz\w*|menos)\b", pedido) else 0)
    if passo and so_ajuste:
        ordem = list(ESFORCOS)
        return ordem[max(0, min(len(ordem) - 1, ordem.index(atual) + passo))], True
    return None, so_ajuste


CAMPOS_USO = (("inputTokens", "de entrada"), ("cacheCreationInputTokens", "gravados em cache"),
              ("cacheReadInputTokens", "lidos do cache"), ("outputTokens", "de resposta"))


def pergunta_de_tokens(texto):
    pedido = normalizar(texto)
    if re.search(r"\b(notepad|bloco de notas|arquivo|escrev\w*|escrit\w*|coloc\w*|coloqu\w*|"
                 r"anot\w*|salv\w*|digit\w*|copi\w*|cole)\b", pedido):
        return False              # and it is an action: Claude needs to receive the request
    return bool(re.search(r"\b(tokens?|toquens?|tokes|tolkens?|toukens?)\b", pedido)
                and re.search(r"\b(quant\w*|gast\w*|consum\w*|usou|usei|usad\w*|total)\b", pedido))


def somar_uso(*grupos):
    """Soma usos no formato {modelo: {campo: n}}."""
    total = {}
    for grupo in grupos:
        for modelo, uso in (grupo or {}).items():
            destino = total.setdefault(modelo, dict.fromkeys((c for c, _ in CAMPOS_USO), 0))
            for campo, _ in CAMPOS_USO:
                destino[campo] += uso.get(campo) or 0
    return total


def frase_de_tokens(uso, por_modelo=False):
    def numero(n):
        return f"{n:,}".replace(",", ".")

    if not uso:
        return "Nenhum token gasto nesta conversa ainda."
    somas = [sum(m[campo] for m in uso.values()) for campo, _ in CAMPOS_USO]
    entrada, gravados, lidos, resposta = somas
    frase = (f"Nesta conversa foram {numero(entrada + gravados + resposta)} tokens novos: "
             f"{numero(entrada)} de entrada, {numero(gravados)} gravados em cache e "
             f"{numero(resposta)} de resposta. Fora isso, {numero(lidos)} foram relidos do "
             f"cache, que custam bem menos. Total: {numero(sum(somas))}.")
    if por_modelo:
        for modelo, m in uso.items():
            nome = next((v for k, v in MODELOS.items() if k in modelo), modelo)
            frase += f" {nome}: {numero(sum(m.values()))}."
    return frase


def resposta_local(texto):
    """Answers what does not need Claude (zero tokens). None if it does."""
    pedido = normalizar(texto)
    agora = datetime.now()
    if pedido in ("que horas sao", "que horas sao agora", "me diga as horas", "que hora e"):
        return f"São {agora.hour} horas e {agora.minute} minutos."
    if pedido in ("que dia e hoje", "qual a data de hoje", "qual e a data de hoje"):
        return f"Hoje é {DIAS[agora.weekday()]}, {agora:%d/%m/%Y}."
    if pedido in ("obrigado", "muito obrigado", "obrigada", "valeu", *(f"obrigado {n}" for n in config.NOMES)):
        return "De nada."
    return None


class Conversa:
    def __init__(self, voz, mic, transcritor, interruptor):
        self.voz, self.mic, self.transcritor = voz, mic, transcritor
        self.interruptor = interruptor
        self.trava = asyncio.Lock()
        self.gerando = False
        self.negado = False
        self.nivel = "NORMAL"
        self.aplicado = NIVEIS["NORMAL"]
        self.esforco_fixo = None      # chosen by voice; lasts until the end of the conversation
        self.modelo_fixo = None
        self.locais = []              # answers given without Claude, not yet reported to it
        self.terminal = Terminal()    # a single PowerShell for the whole conversation
        self.mensagens = Mensagens()  # WhatsApp/Teams/Facebook; one browser per conversation
        self.email = Gmail()          # IMAP/SMTP; the app password is only decrypted here
        self.uso_sessao = {}          # accumulated in the current Claude session
        self.uso_anterior = {}        # from sessions already swapped in this conversation
        self.uso_atendente = {}
        self.confirmar = set()        # extra connectors that ask for confirmation
        self.atendente = None         # light session that chats while a request is running
        self.tarefa = None            # request in progress
        self.pedido, self.pedido_inicio = "", 0.0
        self.atividade, self.atividade_desde = "pensando", 0.0
        self.pedidos = []             # requests made during another one, in order
        self.confirmacao = None       # (Future, time) while waiting for the "confirmo"
        self.fim_ultima = 0.0
        self.saudar = None            # who plays the greeting; None = this process

    def uso_total(self):
        return somar_uso(self.uso_anterior, self.uso_sessao, self.uso_atendente)

    def nota_de_voz(self, pedido=""):
        """Tells Claude when the user asks to speak English only (and when they go back)."""
        pedido = normalizar(pedido)
        if re.match(r"(como|qual|o que|quem|quando|onde|por que|porque|que )", pedido):
            pedido = ""          # a question about languages does not switch the mode
        if PEDE_PORTUGUES.search(pedido):
            self.voz.modo = None
        elif PEDE_INGLES.search(pedido):
            self.voz.modo = "en"
        self.voz.usuario_en = self.transcritor.idioma == "en"
        if self.voz.modo == "en":
            return "Modo inglês: responda somente em inglês simples e natural, até pedirem português. "
        return ""

    def recado(self, pergunta):
        """What Claude did not see: answers given by the program and token usage."""
        notas, self.locais = self.locais, []
        if re.search(r"\bto(u|l)?(k|qu)\w*", normalizar(pergunta)):
            notas = notas + [frase_de_tokens(self.uso_total())]
        if not notas:
            return ""
        return "\n[O programa já disse ao usuário: " + " ".join(notas[-4:]) + "]"

    def comando_de_ajuste(self, texto):
        """Model and/or effort switch by voice. None if the utterance is not only that."""
        modelo, so_modelo = pedido_de_modelo(texto)
        partes = []
        if so_modelo and modelo == "qual":
            partes.append(f"Modelo {MODELOS[self.modelo_fixo or self.aplicado[0]]}.")
        elif so_modelo:
            self.modelo_fixo = None if modelo == "auto" else modelo
            partes.append("Modelo automático." if modelo == "auto"
                          else f"Modelo {MODELOS[modelo]}.")
        esforco = self.comando_de_esforco(texto)
        if esforco:
            partes.append(esforco)
        return " ".join(partes) or None

    def comando_de_esforco(self, texto):
        """Handles "mude o esforço para alto". Returns the answer, or None if it is not that."""
        esforco, so_ajuste = pedido_de_esforco(texto, self.esforco_fixo or self.aplicado[1])
        if not so_ajuste:
            return None
        if esforco is None:
            return f"Esforço {ESFORCOS[self.esforco_fixo or self.aplicado[1]]}."
        self.esforco_fixo = None if esforco == "auto" else esforco
        if esforco == "auto":
            return "Esforço automático."
        return f"Esforço {ESFORCOS[esforco]}."

    async def ajustar(self, cliente, texto):
        """Switches model and effort as requested."""
        nivel = escolher_nivel(texto, self.nivel)
        modelo, esforco = NIVEIS[nivel]
        self.nivel = nivel
        # A request inside the sentence itself applies only to it; otherwise, the one set by voice.
        no_pedido = pedido_de_esforco(texto, esforco)[0]
        if no_pedido == "auto":
            no_pedido = None
        esforco = no_pedido or self.esforco_fixo or esforco
        escolhido = pedido_de_modelo(texto)[0] or self.modelo_fixo
        if escolhido in MODELOS:
            modelo = escolhido
        elif modelo == "haiku" and esforco in ("high", "xhigh", "max"):
            modelo = "sonnet"
        logging.info("Nível %s: %s, esforço %s", nivel, modelo, esforco)
        marcar("modelo", modelo=modelo, esforco=esforco,
               trocou=(modelo, esforco) != self.aplicado)
        if (modelo, esforco) == self.aplicado:
            return
        try:
            await cliente.set_model(modelo)
            # The SDK does not expose the effort switch; uses the CLI control command.
            await cliente._query._send_control_request(
                {"subtype": "apply_flag_settings", "settings": {"effortLevel": esforco}})
            self.aplicado = (modelo, esforco)
            ajustes = await cliente._query._send_control_request({"subtype": "get_settings"})
            logging.info("Em uso: %s", {k: ajustes.get("applied", {}).get(k)
                                        for k in ("model", "effort")})
        except Exception as erro:
            logging.warning("Não troquei modelo ou esforço: %r", erro)

    async def ouvir(self, espera, ocupado=False):
        if ocupado:                   # no beep; ignores its own voice; stops if the request ends
            tarefa = self.tarefa
            pcm = await asyncio.to_thread(self.mic.gravar, None, mudo=self.voz.tocando,
                                          fim=tarefa.done)
        else:
            winsound.Beep(880, 120)   # "you may speak" signal
            pcm = await asyncio.to_thread(self.mic.gravar, espera)
        if pcm is None:
            return None
        self.fim_ultima = time.time()
        if self.voz and not ocupado:
            self.voz.fim_da_fala = self.fim_ultima
        marcar("fala_durante" if ocupado else "fala_fim",
               audio=round(len(pcm) / 2 / TAXA, 1), silencio_antes=FIM_DE_FALA * BLOCO / TAXA)
        adiantado = getattr(self.mic, "adiantado", None)
        if adiantado:
            texto = await asyncio.wrap_future(adiantado)
        else:
            texto = await asyncio.to_thread(self.transcritor.texto, pcm)
        logging.info("Você: %s", texto)
        marcar("transcrito", texto=texto)
        return texto

    async def ouvir_confirmacao(self):
        """Waits for the next utterance, delivered by the main loop. None if the deadline passes."""
        resposta = asyncio.get_running_loop().create_future()
        winsound.Beep(880, 120)
        self.confirmacao = (resposta, time.time())
        try:
            return await asyncio.wait_for(resposta, ESPERA_CONFIRMACAO)
        except asyncio.TimeoutError:
            return None
        finally:
            self.confirmacao = None

    def anotar(self, atividade):
        self.atividade, self.atividade_desde = atividade, time.time()

    async def registrar_fim(self, entrada, id_uso, contexto):
        self.anotar("pensando no próximo passo")
        marcar("ferramenta_fim", nome=entrada["tool_name"],
               falhou=entrada.get("hook_event_name") == "PostToolUseFailure")
        return {}

    async def autorizar(self, entrada, id_uso, contexto):
        """Runs before EVERY tool. Only asks when there is a deletion."""
        ferramenta, dados = entrada["tool_name"], entrada.get("tool_input", {})
        marcar("ferramenta_pedida", nome=ferramenta, entrada=str(dados)[:200])
        acao_falada = None
        partes = ferramenta.split("__")
        if len(partes) > 2 and partes[0] == "mcp" and partes[1] in self.confirmar:
            motivo = "conector"
            acao_falada = f"usar {partes[2].replace('_', ' ')} do conector {partes[1]}"
        elif ferramenta == "mcp__celular__celular":
            try:                      # reads the screen to judge the item that will be tapped
                await self.celular.preparar(dados)
            except Exception as erro:
                logging.warning("Não li a tela do celular: %r", erro)
            motivo = self.celular.motivo(dados)
            acao_falada = self.celular.descrever(dados) if motivo else None
        elif servico_da_ferramenta(ferramenta):
            # Reading is free; sending repeats the recipient and text and waits for "confirmo".
            motivo = "mensagem" if dados.get("acao") == "enviar" else None
            acao_falada = descrever_envio(ferramenta, dados) if motivo else None
        elif ferramenta == "mcp__email__gmail":
            motivo = "email" if dados.get("action") in SENDING_ACTIONS else None
            if motivo:
                try:                  # find out who a reply goes to, so it can be spoken
                    await self.email.prepare(dados)
                except Exception as error:
                    logging.warning("Could not read the original email: %r", error)
                acao_falada = self.email.describe(dados)
        else:
            motivo = motivo_confirmacao(ferramenta, dados)
        if touches_protected_file(dados):     # passwords and sessions are off limits
            return {"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": "Arquivo protegido: guarda uma senha ou sessão."}}
        if self.interruptor.disparou.is_set():      # after "pare" nothing else runs
            return {"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": "O usuário mandou parar."}}
        self.anotar(atividade_de(ferramenta, dados))
        permitido = motivo is None
        if permitido:
            logging.info("Liberado: %s %.300r", ferramenta, dados)
        if not permitido:
            async with self.trava:
                await asyncio.sleep(0.3)
                logging.info("Pedido: %s %r", ferramenta, dados)
                parou = self.interruptor.disparou
                if not parou.is_set():
                    self.voz.falar(descrever(ferramenta, dados, motivo, acao_falada)
                                   + ". Posso fazer? Diga confirmo.")
                    await self.voz.terminar()
                if not parou.is_set():          # interrupt the request and deny
                    self.interruptor.desligar()
                    marcar("confirmacao_inicio")
                    self.anotar("esperando você dizer confirmo")
                    resposta = await self.ouvir_confirmacao()
                    marcar("confirmacao_fim")
                    self.anotar(atividade_de(ferramenta, dados))
                    permitido = normalizar(resposta or "") in CONFIRMACOES
                    self.interruptor.ligar()
                    self.voz.falar("Está autorizado." if permitido else "Não vou fazer.")
                    # "Não vou fazer" already closes the subject: silences the rest of the answer.
                    self.negado = not permitido
                logging.info("%s: %s", ferramenta, "autorizado" if permitido else "negado")
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "allow" if permitido else "deny",
            "permissionDecisionReason": "ok" if permitido else "O usuário não confirmou por voz."}}

    def opcoes(self):
        from claude_agent_sdk import ClaudeAgentOptions, HookMatcher
        self.navegador = Navegador()
        self.celular = Celular()
        if CONHECER:
            # Interview: no terminal, browser or files; only the note-taking tool.
            return ClaudeAgentOptions(
                model=NIVEIS["NORMAL"][0],
                effort=NIVEIS["NORMAL"][1],
                cwd=str(Path.home()),
                system_prompt=(PASTA / "conhecer_regras.md").read_text(encoding="utf-8")
                              .replace("{IDENTIDADE}", config.identidade())
                              .replace("{SOBRE_MIM}", perfil.para_a_conversa()),
                tools=[], skills=[], setting_sources=[], strict_mcp_config=True,
                mcp_servers={"perfil": perfil.servidor()},
                allowed_tools=["mcp__perfil__anotar"],
                extra_args={"no-session-persistence": None},
                env={"ENABLE_TOOL_SEARCH": "false", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"},
                permission_mode="default",
                include_partial_messages=True,
            )
        extras, self.confirmar, _ = conectores.carregar()
        mensagens = self.mensagens.servidor()
        if mensagens:
            extras["mensagens"] = mensagens
        email_server = self.email.server()
        if email_server:
            extras["email"] = email_server
        return ClaudeAgentOptions(
            model=NIVEIS["NORMAL"][0],
            effort=NIVEIS["NORMAL"][1],
            cwd=str(Path.home()),
            # Own instructions in place of Claude Code's, and only the tools in use.
            system_prompt=(PASTA / "voz_regras.md").read_text(encoding="utf-8")
                          .replace("{PASTA}", str(PASTA))
                          .replace("{IDENTIDADE}", config.identidade())
                          .replace("{SOBRE_MIM}", perfil.para_a_conversa()),
            tools=["Read", "Write", "Edit", "Glob", "Grep", "WebSearch", "WebFetch"],
            skills=[],
            # The conversation is not saved to disk: when it ends, it is gone.
            extra_args={"no-session-persistence": None},
            setting_sources=[],       # no plugins or saved permissions
            strict_mcp_config=True,
            mcp_servers={"nav": self.navegador.servidor(), "ps": self.terminal.servidor(),
                         "steam": steam.servidor(), "web": web.servidor(),
                         "celular": self.celular.servidor(), **extras},
            # Loads the tools at once: avoids an extra round trip before using them.
            env={"ENABLE_TOOL_SEARCH": "false",
                 "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
                 "BASH_MAX_OUTPUT_LENGTH": "6000",
                 "MAX_MCP_OUTPUT_TOKENS": "3000"},
            permission_mode="default",
            disallowed_tools=["AskUserQuestion"],
            include_partial_messages=True,
            hooks={"PreToolUse": [HookMatcher(hooks=[self.autorizar], timeout=180,
                                              on_failure="block")],
                   "PostToolUse": [HookMatcher(hooks=[self.registrar_fim])],
                   "PostToolUseFailure": [HookMatcher(hooks=[self.registrar_fim])]},
        )

    async def falar_interrompivel(self, frase):
        parou = self.interruptor.disparou
        parou.clear()
        self.interruptor.ligar()
        self.voz.falar(frase)
        fim = asyncio.create_task(self.voz.terminar())
        while not fim.done():
            if parou.is_set():
                self.voz.calar()
            await asyncio.wait([fim], timeout=0.05)
        self.interruptor.desligar()

    async def _vigiar(self, cliente):
        while not self.interruptor.disparou.is_set():
            await asyncio.sleep(0.05)
        self.voz.calar()
        self.navegador.parar()
        self.mensagens.parar()
        self.email.stop()
        if self.terminal.trava.locked():
            self.terminal.fechar()
        if self.gerando:
            await cliente.interrupt()

    async def responder(self, cliente, pergunta):
        from claude_agent_sdk import ResultMessage
        from claude_agent_sdk.types import StreamEvent
        parou = self.interruptor.disparou
        parou.clear()
        self.negado = False
        await self.ajustar(cliente, pergunta)
        marcar("enviado")
        await cliente.query(com_data(pergunta, self.nota_de_voz(pergunta)) + self.recado(pergunta))
        self.gerando = True
        self.interruptor.ligar()
        vigia = asyncio.create_task(self._vigiar(cliente))
        pendente, comecou, falou = "", False, False
        async for msg in cliente.receive_response():
            if (isinstance(msg, StreamEvent) and msg.parent_tool_use_id is None
                    and not parou.is_set() and not self.negado):
                evento = msg.event
                if evento.get("type") == "message_start":
                    marcar("claude_comecou")
                elif evento.get("type") == "content_block_start":
                    tipo = evento["content_block"].get("type")
                    marcar("bloco", tipo=tipo)
                    # It will act on the PC and has not said anything yet: says it heard.
                    if tipo == "tool_use" and not falou:
                        self.voz.falar("One moment." if self.transcritor.idioma == "en" or self.voz.modo == "en"
                                       else "Um momento.")
                        falou = True
                if evento.get("type") == "content_block_delta":
                    pendente += evento["delta"].get("text", "")
                    # Speaks each sentence as soon as it is complete.
                    partes = re.split(r"(?<=[.!?])\s+|\n+", pendente)
                    pendente = partes.pop()
                    if not comecou and not partes:
                        virgula = pendente.find(", ", 60)
                        if virgula > 0:
                            partes = [pendente[:virgula + 1]]
                            pendente = pendente[virgula + 2:]
                    comecou = comecou or bool(partes)
                    for parte in partes:
                        self.voz.falar(parte)
                        falou = True
                elif evento.get("type") == "content_block_stop" and pendente:
                    self.voz.falar(pendente)
                    pendente, falou = "", True
            elif isinstance(msg, ResultMessage) and msg.usage:
                u = msg.usage
                marcar("resposta_fim", api_ms=msg.duration_api_ms, total_ms=msg.duration_ms,
                       chamadas=msg.num_turns, uso={k: u.get(k) for k in (
                           "input_tokens", "cache_creation_input_tokens",
                           "cache_read_input_tokens", "output_tokens")})
                logging.info("Tokens: novos %s, cache gravado %s, cache lido %s, saída %s",
                             u.get("input_tokens"), u.get("cache_creation_input_tokens"),
                             u.get("cache_read_input_tokens"), u.get("output_tokens"))
            if isinstance(msg, ResultMessage) and msg.model_usage:
                self.uso_sessao = msg.model_usage
            if isinstance(msg, ResultMessage) and msg.is_error and not parou.is_set():
                logging.error("Erro do Claude: %s %s", msg.subtype, msg.result)
                self.voz.falar("O Claude retornou um erro. Veja o log.")
        self.gerando = False
        await self.voz.terminar()
        self.interruptor.desligar()
        if parou.is_set():
            await vigia
        else:
            vigia.cancel()

    async def _nova_sessao(self):
        from claude_agent_sdk import ClaudeSDKClient
        cliente = ClaudeSDKClient(self.opcoes())
        await cliente.connect()
        self.nivel, self.aplicado = "NORMAL", NIVEIS["NORMAL"]
        self.uso_anterior, self.uso_sessao = somar_uso(self.uso_anterior, self.uso_sessao), {}
        return cliente

    def ocupado(self):
        return bool(self.tarefa and not self.tarefa.done())

    def iniciar(self, cliente, pedido):
        """Hands the request to the agent and goes back to listening without waiting."""
        self.pedido, self.pedido_inicio = pedido, time.time()
        self.anotar("pensando")
        self.tarefa = asyncio.create_task(self.responder(cliente, pedido))

    def situacao(self):
        if not self.ocupado():
            return "Não estou fazendo nada agora."
        agora = time.time()
        return (f"Ainda estou trabalhando, há {int(agora - self.pedido_inicio)} segundos. "
                f"Agora: {self.atividade}, há {int(agora - self.atividade_desde)} segundos.")

    async def concluir(self, cliente):
        """Closes the request that finished and starts the next one in the queue."""
        if not (self.tarefa and self.tarefa.done()):
            return cliente
        self.tarefa.result()          # a request error goes up to the general handler
        self.tarefa = None
        if self.interruptor.disparou.is_set():
            self.pedidos.clear()
        uso = (await cliente.get_context_usage()).get("totalTokens", 0)
        if uso > LIMITE_CONTEXTO:
            logging.info("Contexto em %s tokens: começando sessão nova", uso)
            await cliente.disconnect()
            cliente = await self._nova_sessao()
        if self.pedidos:
            self.iniciar(cliente, self.pedidos.pop(0))
        return cliente

    async def _perguntar_atendente(self, texto):
        from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, ResultMessage
        if self.atendente is None:
            novo = ClaudeSDKClient(ClaudeAgentOptions(
                model="haiku", effort="low", system_prompt=REGRAS_ATENDENTE, tools=[],
                skills=[], setting_sources=[], strict_mcp_config=True,
                extra_args={"no-session-persistence": None},
                env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}))
            await novo.connect()
            self.atendente = novo
        await self.atendente.query(f"[Pedido: {self.pedido[:300]}. {self.situacao()}]\n{texto}")
        resposta = ""
        async for msg in self.atendente.receive_response():
            if isinstance(msg, ResultMessage):
                resposta = "" if msg.is_error else (msg.result or "")
                self.uso_atendente = msg.model_usage or self.uso_atendente
        return resposta.strip()

    async def atender(self, texto):
        """Chat that arrived in the middle of a request and is not a known command."""
        try:
            resposta = await asyncio.wait_for(self._perguntar_atendente(texto), 30)
        except Exception as erro:
            logging.warning("Atendente falhou: %r", erro)
            self.atendente = None
            resposta = ""
        if not resposta:
            self.voz.falar(self.situacao())
        elif normalizar(resposta) == "pedido":
            self.pedidos.append(texto)
            self.voz.falar("Anotado, faço em seguida.")
        elif normalizar(resposta) != "ignorar":
            self.voz.falar(resposta)

    async def trocar_voz(self, motor):
        """Troca kokoro/microsoft/mista na hora e guarda a escolha. Devolve a frase a dizer."""
        if motor == MOTOR:
            return "Já estou nessa voz."
        if motor in ("kokoro", "mista") and not kokoro_voz.disponivel():
            self.voz.falar("A voz local ainda não está neste computador. Vou baixar, são uns "
                           "trezentos e cinquenta megas. Já volto.")
            await self.voz.terminar()
            try:
                await asyncio.to_thread(kokoro_voz.baixar)
            except Exception:
                logging.exception("Não baixei a Kokoro")
                return "Não consegui baixar a voz local. Continuo com a voz atual."
        antes = MOTOR
        try:
            aplicar_motor(motor)
            if KOKORO_CARREGAR:
                await asyncio.to_thread(kokoro_voz.carregar)
            config.gravar_voz(motor)
            await self.voz.preparar()                  # ready-made phrases in the new voice
        except Exception:
            logging.exception("Não troquei a voz")
            aplicar_motor(antes)
            config.gravar_voz(antes)
            return "Não consegui trocar a voz. Continuo com a atual."
        try:
            import configurar
            await configurar.gerar_saudacao(config.TRATAMENTO, motor)   # resposta.mp3 do chamado
        except Exception:
            logging.warning("Saudação do chamado não regravada", exc_info=True)
        logging.info("Voz trocada para %s", motor)
        return FRASE_MOTOR[motor]

    def resposta_sem_claude(self, texto):
        if pergunta_de_tokens(texto):
            return frase_de_tokens(self.uso_total(), "modelo" in normalizar(texto))
        return self.comando_de_ajuste(texto) or resposta_local(texto)

    async def durante_tarefa(self, texto):
        """Handles an utterance heard while a request is running. True ends the conversation."""
        despedida = e_despedida(texto)
        espera = self.confirmacao
        if espera and not espera[0].done() and self.fim_ultima >= espera[1]:
            if pergunta_situacao(texto):
                self.voz.falar("Estou esperando você dizer confirmo.")
                return False
            espera[0].set_result(texto)         # only "confirmo" releases
            if not (despedida or e_ordem_de_parar(texto)):
                return False
        if despedida or e_ordem_de_parar(texto):
            self.interruptor.disparou.set()
            self.pedidos.clear()
            return despedida
        if pergunta_situacao(texto):
            self.voz.falar(self.situacao())
            return False
        if pede_modo_jogo(texto):    # fecharia o navegador no meio da tarefa
            self.voz.falar("Estou no meio de uma tarefa. Peça o modo jogo quando ela acabar.")
            return False
        local = self.resposta_sem_claude(texto)
        if local:
            self.locais.append(local)
            self.voz.falar(local)
        else:
            await self.atender(texto)
        return False

    async def pedir_senha(self):
        """Opens the conversation only with the password. What is said here goes neither to Claude nor to the log."""
        if not senha.configurada():
            return True
        aviso = "Diga a senha."
        for _ in range(TENTATIVAS_SENHA):
            self.voz.falar(aviso)
            await self.voz.terminar()
            winsound.Beep(880, 120)
            pcm = await asyncio.to_thread(self.mic.gravar, ESPERA_SENHA)
            if pcm is None:
                break
            self.mic.adiantado = None
            dito = await asyncio.to_thread(self.transcritor.texto, pcm)
            if await asyncio.to_thread(senha.confere, dito):
                logging.info("Senha aceita")
                self.voz.falar("Liberado.")
                await self.voz.terminar()
                return True
            logging.info("Senha recusada")
            aviso = "Senha incorreta."
        self.voz.falar(EM_ESPERA)
        await self.voz.terminar()
        return False

    async def rodar(self):
        preparo = asyncio.create_task(self.voz.preparar())
        # Connects while the greeting plays.
        saudacao = asyncio.create_task(asyncio.to_thread(
            self.saudar or (lambda: tocar(RESPOSTA))))
        # In the interview there is no terminal or messaging: nothing to warm up.
        aquecer = asyncio.create_task(asyncio.sleep(0) if CONHECER
                                      else self.terminal.executar("$null"))
        aquecer_mensagens = asyncio.create_task(asyncio.sleep(0) if CONHECER
                                                else self.mensagens.aquecer())
        cliente = await self._nova_sessao()
        try:
            await saudacao
            await asyncio.sleep(0.3)
            if not CONHECER and not await self.pedir_senha():
                return
            marcar("pronto_para_ouvir")
            if CONHECER:
                self.iniciar(cliente, "Comece a entrevista agora.")
            ultima_fala = time.time()
            while True:
                if self.tarefa and self.tarefa.done():
                    cliente = await self.concluir(cliente)
                    ultima_fala = time.time()
                if (CONHECER and not self.ocupado() and self.interruptor.disparou.is_set()
                        and e_pare(self.interruptor.ouvido_parar)):
                    # "pare" over the speech: in the interview this ends it for good.
                    self.voz.falar(FIM_ENTREVISTA)
                    break
                if self.ocupado():
                    texto = await self.ouvir(None, ocupado=True)
                else:
                    # Noise without words does not renew the conversation deadline.
                    resta = ESPERA_CONVERSA - (time.time() - ultima_fala)
                    texto = await self.ouvir(resta) if resta > 0 else None
                    if texto is None:
                        self.voz.falar(EM_ESPERA)
                        break
                if not texto:
                    continue
                cliente = await self.concluir(cliente)
                if self.ocupado():
                    if await self.durante_tarefa(texto):
                        await asyncio.wait([self.tarefa], timeout=10)
                        self.voz.falar(DESPEDIDA)
                        break
                    continue
                if e_ordem_de_parar(texto):
                    if CONHECER and e_pare(texto):      # "pare" ou "parar" encerra a entrevista
                        self.voz.falar(FIM_ENTREVISTA)
                        break
                    logging.info("Ordem de parar sem nada em andamento")
                    continue
                if e_despedida(texto):
                    self.voz.falar(DESPEDIDA)
                    break
                motor = pedido_de_voz(texto)
                if motor:
                    local = await self.trocar_voz(motor)
                elif pede_modo_jogo(texto):
                    estado.definir("trabalhando", "jogo")     # gamepad on the face
                    local = await asyncio.to_thread(modo_jogo.ativar)
                else:
                    local = self.resposta_sem_claude(texto)
                if local:
                    self.locais.append(local)
                    await self.falar_interrompivel(local)
                    ultima_fala = time.time()
                    continue
                self.iniciar(cliente, texto)
            await self.voz.terminar()
        finally:
            preparo.cancel()
            aquecer.cancel()
            aquecer_mensagens.cancel()
            if self.ocupado():
                self.tarefa.cancel()
            logging.info("%s", frase_de_tokens(self.uso_total(), True))
            if self.atendente:
                await self.atendente.disconnect()
            await cliente.disconnect()
            self.terminal.fechar()
            await self.mensagens.fechar()
            await self.email.close()


def precarregar():
    """Loads libraries before the wake call. Does not open the microphone or use the graphics card."""
    preparar_dlls()
    import av, claude_agent_sdk, edge_tts, faster_whisper, numpy, sounddevice  # noqa: F401
    modelo_vosk()


async def principal(saudar=None):
    voz = Voz()
    try:
        mic = Microfone()
        transcritor = Transcritor()
        mic.parcial = transcritor.adiantar
        mic.idioma = lambda: transcritor.idioma
        interruptor = Interruptor(mic, transcritor, voz)
        conversa = Conversa(voz, mic, transcritor, interruptor)
        conversa.saudar = saudar
        await conversa.rodar()
    except Exception:
        logging.exception("Erro na conversa")
        voz.falar("Tive um erro e vou encerrar a conversa.")
        await voz.terminar()
        sys.exit(1)


if __name__ == "__main__":
    saudar = None
    if "--espera" in sys.argv:        # opened by nyx.py before the wake call
        precarregar()
        if sys.stdin.readline().strip() != "ir":
            sys.exit(0)               # nyx.py closed
        saudar = sys.stdin.readline   # comes back when it finishes greeting
        import sounddevice
        sounddevice._terminate()      # rereads the devices: they may have changed while waiting
        sounddevice._initialize()
    if CONHECER:                      # opened by the "Faça a Nyx te conhecer" button
        precarregar()
        saudar = lambda: None         # without the wake-call greeting: the interview opens by speaking
    tempos.ativo = True
    marcar("conversa")
    logging.basicConfig(filename=PASTA / "conversa.log", filemode="w", level=logging.INFO,
                        encoding="utf-8", format="%(asctime)s %(message)s")
    asyncio.run(principal(saudar))
