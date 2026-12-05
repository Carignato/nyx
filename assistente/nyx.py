"""Ouve o microfone offline e abre o modo conversa quando ouve "Olá Nyx" (ou o nome escolhido).

Este script não usa a rede. O áudio fica só na memória e é descartado.
O conversa.py, aberto após o chamado, usa a rede (veja o topo dele).

  python nyx.py --instalar   inicia junto com o Windows
  python nyx.py --remover    tira da inicialização

A resposta (resposta.mp3) foi gerada uma única vez com a voz da Microsoft:
  configurar.cmd (que também define o nome do assistente e o seu tratamento)
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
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
import estado

PASTA = Path(__file__).resolve().parent
RESPOSTA = PASTA / "resposta.mp3"
TAXA = 16000
BLOCO = 4000                 # 0,25 s
VOLUME_MINIMO = 120          # RMS (0-32767); diminua se o microfone for muito baixo
SILENCIO_FINAL = 4           # blocos de silêncio que encerram a frase (1 s)
SILENCIO_CEDO = 2            # a partir de 0,5 s já atende, se o ouvido até aqui for o chamado
FRASES = [*(f"olá {c}" for c in config.CHAMADOS), "olá", config.CHAMADOS[0],
          *config.ISCAS, *(f"olá {i}" for i in config.ISCAS), "[unk]"]
# A frase inteira deve ser o chamado: citar o nome no meio de uma conversa não conta.
GATILHO = re.compile(rf"^(\[unk\] )?olá ({config.alternativas(config.CHAMADOS)})$")
CHAVE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOME_RUN = "Nyx"


class Detector:
    """Só roda o reconhecimento quando há som, para quase não usar CPU."""

    def __init__(self):
        from vosk import KaldiRecognizer, Model, SetLogLevel
        SetLogLevel(-1)
        modelo = Model(str(PASTA / "model"))
        self.rec = KaldiRecognizer(modelo, TAXA, json.dumps(FRASES, ensure_ascii=False))
        self.anteriores = deque(maxlen=2)   # guarda o começo da fala
        self.ruido = VOLUME_MINIMO / 3
        self.silencio = 0
        self.ativo = False

    def reiniciar(self):
        self.rec.Reset()
        self.anteriores.clear()
        self.ativo = False

    def processar(self, bloco):
        """Recebe um bloco PCM 16 bits mono. Retorna True se ouviu o gatilho."""
        amostras = array.array("h", bloco)
        rms = (sum(a * a for a in amostras[::4]) / max(1, len(amostras[::4]))) ** 0.5
        # O ruído de fundo desce rápido e sobe devagar.
        self.ruido = rms if rms < self.ruido else self.ruido * 0.98 + rms * 0.02
        com_som = rms > max(VOLUME_MINIMO, self.ruido * 2.5)

        if not self.ativo:
            if not com_som:
                self.anteriores.append(bloco)
                return False
            self.ativo = True
            self.silencio = 0
            bloco = b"".join(self.anteriores) + bloco
            self.anteriores.clear()

        self.silencio = 0 if com_som else self.silencio + 1
        if self.rec.AcceptWaveform(bloco):
            texto = json.loads(self.rec.Result())["text"]
        elif self.silencio >= SILENCIO_FINAL:
            texto = json.loads(self.rec.FinalResult())["text"]
        elif self.silencio >= SILENCIO_CEDO and GATILHO.search(
                json.loads(self.rec.PartialResult())["partial"]):
            self.reiniciar()
            return True
        else:
            return False
        if self.silencio >= SILENCIO_FINAL:
            self.reiniciar()
        return bool(GATILHO.search(texto))


def tocar(arquivo, parar=None):
    """Toca um MP3 com o próprio Windows (MCI) até terminar ou `parar()` dar True."""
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
        [str(python), str(PASTA / "conversa.py"), "--espera"], cwd=PASTA,
        stdin=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
    processo.inicio = inicio
    return processo


def avisar(processo, linha):
    try:
        processo.stdin.write(f"{linha}\n".encode())
        processo.stdin.flush()
    except OSError:
        pass                     # morreu: o código de saída conta o motivo


def conversar(processo):
    """Saúda na hora, libera o modo conversa e espera ele terminar."""
    mudou = any(a.stat().st_mtime > processo.inicio for a in PASTA.glob("*.py"))
    if mudou or processo.poll() is not None:     # código novo, ou o pré-carregado caiu
        processo.kill()
        processo = preparar()
    avisar(processo, "ir")
    tocar(RESPOSTA)
    avisar(processo, "saudou")
    codigo = processo.wait()
    if codigo:
        logging.error("Conversa terminou com erro %s (veja conversa.log)", codigo)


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
    while True:
        try:
            with sd.RawInputStream(samplerate=TAXA, blocksize=BLOCO, dtype="int16",
                                   channels=1, callback=ao_capturar):
                logging.info("Ouvindo")
                estado.definir("dormindo")
                # Sem áudio por 5 s = microfone sumiu; reabre.
                while not detector.processar(fila.get(timeout=5)):
                    pass
            logging.info("Gatilho detectado")
            estado.definir("acordando")
            conversar(conversa)
            estado.definir("dormindo")
            conversa = preparar()
            with fila.mutex:     # não ouvir o fim da conversa
                fila.queue.clear()
            detector.reiniciar()
        except Exception as erro:
            logging.warning("Microfone indisponível: %r", erro)
            estado.definir("erro")
            time.sleep(10)
            # Recarrega a lista de dispositivos do PortAudio.
            sd._terminate()
            sd._initialize()


def abrir_carinha():
    """Liga a carinha na tela (Nyx-Carinha.exe, ao lado da pasta do assistente), se existir."""
    exe = PASTA.parent / "Nyx-Carinha.exe"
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
    # Impede duas cópias ouvindo ao mesmo tempo.
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    trava = kernel32.CreateMutexW(None, False, "Local\\Nyx")
    if ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS
        return
    logging.basicConfig(filename=PASTA / "nyx.log", filemode="w",
                        level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(message)s")
    estado.definir("dormindo")
    abrir_carinha()
    try:
        ouvir()
    except Exception:
        logging.exception("Erro fatal")
        raise


if __name__ == "__main__":
    main()
