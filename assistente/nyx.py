"""Listens to the microphone offline and opens conversation mode when it hears "Olá Nyx" or "Hi Nyx".

"Olá Nyx" opens the conversation in Portuguese and "Hi Nyx" in English.

This script does not use the network. The audio stays only in memory and is discarded.
conversation.py, opened after the wake call, uses the network (see the top of that file).

  python nyx.py --instalar   starts with Windows
  python nyx.py --remover    removes it from startup

The reply (reply.mp3) was generated once with the local Kokoro voice:
  configure.cmd (which also sets how the assistant addresses you)
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import legacy_names  # noqa: F401  (moves files saved under the old Portuguese names)
import array
import ctypes
import json
import logging
import os
import queue
import re
import subprocess
import sys
import time
import winreg
from collections import deque
from pathlib import Path

import config
import state

PASTA = Path(__file__).resolve().parent
RESPOSTA = PASTA / "reply.mp3"
ACORDANDO = PASTA / "waking.mp3"         # "Um minuto, estou acordando": used when there is a password
GREETING_EN = PASTA / "reply_en.mp3"     # the same two, for "Hi Nyx"
WAKING_EN = PASTA / "waking_en.mp3"
MODEL_EN = PASTA / "model-en"            # English recognizer; without it only "Olá Nyx" works
SENHA = Path(os.environ["LOCALAPPDATA"]) / "Nyx" / "password.json"
PAUSA = 3                    # conversation.py exit code for "modo pausa"
TAXA = 16000
BLOCO = 4000                 # 0,25 s
VOLUME_MINIMO = 120          # RMS (0-32767); lower it if the microphone is too quiet
SILENCIO_FINAL = 4           # silence blocks that end the sentence (1 s)
SILENCIO_CEDO = 2            # from 0.5 s on it already responds, if what was heard so far is the wake call
FRASES = [*(f"olá {c}" for c in config.CHAMADOS), "olá", config.CHAMADOS[0],
          *config.ISCAS, *(f"olá {i}" for i in config.ISCAS), "[unk]"]
# What the recognizer writes when it hears the wake name badly: the decoys that sound closest to
# "nique" (henrique, monique) and the lone syllables it picks when the name is mumbled. "olá me" or
# "olá e" are not sentences anyone says, so they are safe to accept. Other names (olá carlos) are not.
QUASE_CHAMADO = ("henrique", "monique", "me", "de", "que", "o", "a", "e") \
    if config.NOME.lower() == "nyx" else ()
ACEITOS = [*config.CHAMADOS, *QUASE_CHAMADO]
# The whole sentence must be the wake call: mentioning the name in the middle of a conversation does not count.
GATILHO = re.compile(rf"^(\[unk\] )?olá ({config.alternativas(ACEITOS)})$")
# The Portuguese model cannot hear "hi", so a small English one listens to the same audio.
PHRASES_EN = ["hi nyx", "hi nix", "hi nick", "hi there", "hi mike", "hi anna", "hi", "hey", "hello",
              "bye", "nyx", "nick", "nice", "need", "knee", "my", "high", "school", "everyone", "[unk]"]
TRIGGER_EN = re.compile(r"^(\[unk\] )?hi (nyx|nix)$")
CHAVE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOME_RUN = "Nyx"


class Detector:
    """Only runs recognition when there is sound, so it uses almost no CPU."""

    def __init__(self):
        from vosk import KaldiRecognizer, Model, SetLogLevel
        SetLogLevel(-1)
        modelo = Model(str(PASTA / "model"))
        self.rec = KaldiRecognizer(modelo, TAXA, json.dumps(FRASES, ensure_ascii=False))
        self.rec_en = None
        if MODEL_EN.exists():
            self.rec_en = KaldiRecognizer(Model(str(MODEL_EN)), TAXA, json.dumps(PHRASES_EN))
        else:
            logging.warning('Sem o modelo em inglês (model-en): "Hi Nyx" desativado')
        self.heard_en = []                  # English text of the current utterance
        self.heard_ola = False              # the Portuguese model heard "olá": never English
        self.anteriores = deque(maxlen=2)   # keeps the start of the speech
        self.ruido = VOLUME_MINIMO / 3
        self.silencio = 0
        self.ativo = False
        self.ola = 0.0                      # when a lone "olá" was heard: the name may come right after
        self.pico = 0.0                     # loudest block of the current utterance (diagnosis)

    def reiniciar(self):
        self.rec.Reset()
        if self.rec_en:
            self.rec_en.Reset()
        self.heard_en = []
        self.heard_ola = False
        self.anteriores.clear()
        self.ativo = False

    def _english(self, final):
        """What the English model heard in this utterance so far."""
        if final:
            last = json.loads(self.rec_en.FinalResult())["text"]
        else:
            last = json.loads(self.rec_en.PartialResult()).get("partial", "")
        return " ".join(t for t in [*self.heard_en, last] if t)

    def _is_hi(self, final):
        """"Hi Nyx"? The Portuguese wake call wins: the English model confuses "olá" with "hi"."""
        if not self.rec_en or self.heard_ola or time.time() - self.ola < 2.5:
            return False
        if "olá" in json.loads(self.rec.PartialResult()).get("partial", ""):
            return False
        text = self._english(final)
        if final and text:
            logging.info("Ouvi em inglês: %r", text)
        return bool(TRIGGER_EN.search(text))

    def processar(self, bloco):
        """Recebe um bloco PCM 16 bits mono. Retorna "pt" ou "en" se ouviu o gatilho, senão None."""
        amostras = array.array("h", bloco)
        rms = (sum(a * a for a in amostras[::4]) / max(1, len(amostras[::4]))) ** 0.5
        # Background noise goes down fast and up slowly.
        self.ruido = rms if rms < self.ruido else self.ruido * 0.98 + rms * 0.02
        com_som = rms > max(VOLUME_MINIMO, self.ruido * 2.5)

        if not self.ativo:
            if not com_som:
                self.anteriores.append(bloco)
                return None
            self.ativo = True
            self.silencio = 0
            bloco = b"".join(self.anteriores) + bloco
            self.anteriores.clear()

        self.silencio = 0 if com_som else self.silencio + 1
        self.pico = max(self.pico, rms)
        if self.rec_en and self.rec_en.AcceptWaveform(bloco):
            self.heard_en.append(json.loads(self.rec_en.Result())["text"])
        final = self.silencio >= SILENCIO_FINAL
        if self.rec.AcceptWaveform(bloco):
            texto = json.loads(self.rec.Result())["text"]
        elif final:
            texto = json.loads(self.rec.FinalResult())["text"]
        elif self.silencio >= SILENCIO_CEDO:
            if GATILHO.search(json.loads(self.rec.PartialResult())["partial"]):
                self.reiniciar()
                return "pt"
            # No early "hi nyx" here: the Portuguese partial may not have the "olá" yet, and the
            # English model hears "olá Nyx" as "hi Nyx". English waits for the final result below.
            return None
        else:
            return None
        if texto:
            # Only words of the small wake grammar reach this log: never what was really said.
            logging.info("Ouvi: %r (volume %d, ruído %d)", texto, self.pico, self.ruido)
            self.pico = 0.0
        self.heard_ola = self.heard_ola or "olá" in texto
        # "olá" and the name split by a short pause arrive as two results.
        if texto.endswith("olá"):
            self.ola = time.time()
            wake = None
        elif texto in ACEITOS and time.time() - self.ola < 2.5:
            self.ola = 0.0
            wake = "pt"
        elif GATILHO.search(texto):
            wake = "pt"
        elif self.silencio >= SILENCIO_CEDO and self._is_hi(final):
            wake = "en"
        else:
            wake = None
        if final or wake:
            self.reiniciar()
        return wake


def tocar(arquivo, parar=None):
    """Plays an MP3 with Windows itself (MCI) until it ends or `parar()` returns True."""
    mci = ctypes.windll.winmm.mciSendStringW
    erro = mci(f'open "{arquivo}" type mpegvideo alias resposta', None, 0, None)
    if erro:
        logging.error("Falha ao abrir o áudio (MCI %s)", erro)
        return
    try:
        mci("play resposta", None, 0, None)
        estado = ctypes.create_unicode_buffer(32)
        while not (parar and parar()):
            mci("status resposta mode", estado, len(estado), None)
            if estado.value != "playing":
                break
            time.sleep(0.05)
    finally:
        mci("close resposta", None, 0, None)


def preparar():
    """Deixa o modo conversa carregado, escondido, esperando o chamado."""
    python = Path(sys.executable).with_name("python.exe")
    inicio = time.time()
    processo = subprocess.Popen(
        [str(python), str(PASTA / "conversation.py"), "--espera"], cwd=PASTA,
        stdin=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW,
        env={**os.environ, "NYX_PID": str(os.getpid())})    # face.py ties the face to it
    processo.inicio = inicio
    return processo


def avisar(processo, linha):
    try:
        processo.stdin.write(f"{linha}\n".encode())
        processo.stdin.flush()
    except OSError:
        pass                     # died: the exit code tells the reason


# The preloaded conversation keeps a Claude session open; renewed now and then, while idle.
RENOVAR_APOS = 6 * 3600


def precisa_renovar(processo):
    """Why the preloaded conversation must be redone, or "" when it is fine."""
    if processo.poll() is not None:
        return "o processo pré-carregado terminou"
    if any(a.stat().st_mtime > processo.inicio for a in PASTA.glob("*.py")):
        return "o código mudou"
    if time.time() - processo.inicio > RENOVAR_APOS:
        return "sessão antiga"
    return ""


def renovar(processo):
    """Called while listening: redoes the preloaded conversation in the background."""
    motivo = precisa_renovar(processo)
    if not motivo:
        return processo
    logging.info("Renovando a conversa pré-carregada (%s)", motivo)
    processo.kill()
    return preparar()


def conversar(processo, language="pt", gatilho=None):
    """Greets right away, releases conversation mode and waits for it to finish."""
    if precisa_renovar(processo) in ("o processo pré-carregado terminou", "o código mudou"):
        processo.kill()
        processo = preparar()
    avisar(processo, f"ir {language} {gatilho or time.time():.3f}")
    # With a password, "o que deseja" only comes after it is accepted.
    waking, greeting = (WAKING_EN, GREETING_EN) if language == "en" else (ACORDANDO, RESPOSTA)
    tocar(waking if SENHA.exists() and waking.exists() else greeting)
    avisar(processo, "saudou")
    codigo = processo.wait()
    if codigo == PAUSA:
        logging.info("Modo pausa pedido por voz")
    elif codigo:
        logging.error("Conversa terminou com erro %s (veja conversation.log)", codigo)
    return codigo == PAUSA


def ouvir():
    import sounddevice as sd

    detector = Detector()
    fila = queue.Queue(maxsize=40)

    def ao_capturar(dados, quadros, tempo, status):
        try:
            fila.put_nowait(bytes(dados))
        except queue.Full:
            pass

    conversa = preparar()
    conferido = time.time()
    pausada = False                  # "Pausar a escuta" no menu da carinha
    while True:
        try:
            with sd.RawInputStream(samplerate=TAXA, blocksize=BLOCO, dtype="int16",
                                   channels=1, callback=ao_capturar):
                logging.info("Ouvindo")
                state.definir("pausada" if pausada else "dormindo")
                # No audio for 5 s = microphone gone; reopens.
                while True:
                    bloco = fila.get(timeout=5)
                    if time.time() - conferido > 30:
                        conversa, conferido = renovar(conversa), time.time()
                    ordem = state.comando("acordar", "pausar", "retomar")   # comes from the mouse, on the face
                    if ordem == "pausar":
                        pausada = True
                        state.definir("pausada")
                    elif ordem == "retomar":
                        pausada = False
                        detector.reiniciar()
                        state.definir("dormindo")
                    elif ordem == "acordar" and not pausada:
                        language = "pt"
                        break
                    if not pausada:
                        language = detector.processar(bloco)
                        if language:
                            break
            if config.LANGUAGE == "en":
                language = "en"       # English install: both wake calls open the conversation in English
            gatilho = time.time()
            logging.info("Gatilho detectado (%s)", language)
            state.definir("acordando")
            pausada = conversar(conversa, language, gatilho)
            state.definir("pausada" if pausada else "dormindo")
            conversa = preparar()
            with fila.mutex:     # do not hear the end of the conversation
                fila.queue.clear()
            detector.reiniciar()
        except Exception as erro:
            logging.warning("Microfone indisponível: %r", erro)
            state.definir("erro")
            time.sleep(10)
            # Recarrega a lista de dispositivos do PortAudio.
            sd._terminate()
            sd._initialize()


def abrir_carinha():
    """Liga a carinha na tela (Nyx-Face.exe, ao lado da pasta do assistente), se existir."""
    exe = PASTA.parent / "Nyx-Face.exe"
    if not exe.exists():
        return
    try:
        subprocess.Popen([str(exe), "--pai", str(os.getpid())], cwd=exe.parent,
                         creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError:
        logging.warning("Não consegui abrir a carinha")


def instalar():
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    comando = f'"{pythonw}" "{Path(__file__).resolve()}"'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_RUN, 0, winreg.KEY_SET_VALUE) as chave:
        winreg.SetValueEx(chave, NOME_RUN, 0, winreg.REG_SZ, comando)
    print("Instalado:", comando)


def remover():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_RUN, 0, winreg.KEY_SET_VALUE) as chave:
            winreg.DeleteValue(chave, NOME_RUN)
    except FileNotFoundError:
        pass
    print("Removido da inicialização")


def main():
    if "--instalar" in sys.argv:
        return instalar()
    if "--remover" in sys.argv:
        return remover()
    # Prevents two copies listening at the same time.
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    trava = kernel32.CreateMutexW(None, False, "Local\\Nyx")
    if ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS
        return
    # Emptied here, then appended to: the conversation also writes its "ready" time in it.
    (PASTA / "nyx.log").write_text("", encoding="utf-8")
    logging.basicConfig(filename=PASTA / "nyx.log", filemode="a",
                        level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(message)s")
    state.definir("dormindo")
    abrir_carinha()
    try:
        ouvir()
    except Exception:
        logging.exception("Erro fatal")
        raise


if __name__ == "__main__":
    main()
