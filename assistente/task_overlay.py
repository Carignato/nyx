"""Small task checklist window in the corner of the screen (Nyx colors).

Reads tasks.json (written by tasks.py). Never takes focus and lets clicks pass through, so it does
not get in the way of what the owner is doing. When the list ends it shows "Concluído" and an OK
button and stays until the owner clicks OK; then it fades out and the process exits. One copy at
a time (named mutex).
"""
import ctypes
import json
import math
import os
import sys
import time
import tkinter as tk

import numpy as np
from ctypes import wintypes
from pathlib import Path
from tkinter import font as tkfont

ARQUIVO = Path(os.environ.get("NYX_TAREFAS") or
               Path(os.environ.get("LOCALAPPDATA", ".")) / "Nyx" / "tasks.json")
SOME = 1.6            # fade-out
ENTRA = 0.28          # fade-in and slide
MAX_PARADA = 30 * 60  # open list nobody updates: give up

FUNDO, PAINEL = "#111114", "#1b1b21"
TEXTO, SUAVE, APAGADO = "#f3ede3", "#a29c92", "#4a4a52"
LARANJA, VERDE, VERMELHO = "#f08a24", "#3ddc84", "#e5534b"
ALFA = 0.97

user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32


# ---- anti-aliased shapes ------------------------------------------------------------------------
# Tk's canvas has no anti-aliasing, so icons are drawn here with numpy: each pixel gets the exact
# share of it covered by the shape (from the distance to the shape), then goes to Tk as a PPM image.
def _cor(hexa):
    return np.array([int(hexa[i:i + 2], 16) for i in (1, 3, 5)], np.float32)


class Pintura:
    """Square canvas of n x n pixels with a solid background; shapes are blended in order."""

    def __init__(self, largura, altura, fundo):
        self.x, self.y = np.meshgrid(np.arange(largura, dtype=np.float32) + 0.5,
                                     np.arange(altura, dtype=np.float32) + 0.5)
        self.pixels = np.empty((altura, largura, 3), np.float32)
        self.pixels[:] = _cor(fundo)

    def _misturar(self, distancia, cor):
        cobertura = np.clip(0.5 - distancia, 0.0, 1.0)[..., None]
        self.pixels = self.pixels * (1 - cobertura) + _cor(cor) * cobertura

    def disco(self, cx, cy, raio, cor):
        self._misturar(np.hypot(self.x - cx, self.y - cy) - raio, cor)

    def anel(self, cx, cy, raio, espessura, cor):
        self._misturar(np.abs(np.hypot(self.x - cx, self.y - cy) - raio) - espessura / 2, cor)

    def arco(self, cx, cy, raio, espessura, inicio, extensao, cor):
        """Arc with round ends; angles in degrees, counter-clockwise from 3 o'clock."""
        dx, dy = self.x - cx, self.y - cy
        relativo = (np.degrees(np.arctan2(-dy, dx)) - inicio) % 360
        no_arco = np.abs(np.hypot(dx, dy) - raio)
        pontas = []
        for ang in (inicio, inicio + extensao):
            px = cx + raio * math.cos(math.radians(ang))
            py = cy - raio * math.sin(math.radians(ang))
            pontas.append(np.hypot(self.x - px, self.y - py))
        distancia = np.where(relativo <= extensao, no_arco, np.minimum(*pontas))
        self._misturar(distancia - espessura / 2, cor)

    def linha(self, pontos, espessura, cor):
        """Polyline with round ends and joins."""
        distancia = None
        for (ax, ay), (bx, by) in zip(pontos, pontos[1:]):
            dx, dy = bx - ax, by - ay
            t = np.clip(((self.x - ax) * dx + (self.y - ay) * dy) / (dx * dx + dy * dy + 1e-9), 0, 1)
            d = np.hypot(self.x - (ax + t * dx), self.y - (ay + t * dy))
            distancia = d if distancia is None else np.minimum(distancia, d)
        self._misturar(distancia - espessura / 2, cor)

    def capsula(self, x0, x1, cor):
        """Horizontal bar with round ends, as tall as the canvas."""
        meio, raio = self.pixels.shape[0] / 2, self.pixels.shape[0] / 2
        if x1 - x0 < 1e-3:
            return
        a, b = x0 + raio, max(x0 + raio, x1 - raio)
        t = np.clip(self.x, a, b)
        self._misturar(np.hypot(self.x - t, self.y - meio) - raio, cor)

    def imagem(self):
        dados = np.clip(self.pixels + 0.5, 0, 255).astype(np.uint8)
        altura, largura = dados.shape[:2]
        return tk.PhotoImage(data=b"P6 %d %d 255\n" % (largura, altura) + dados.tobytes(),
                             format="PPM")


def rgb(cor):
    return int(cor[5:7] + cor[3:5] + cor[1:3], 16)      # COLORREF is 0x00BBGGRR


def registrar_erro():
    """Errors of a frame go to tasks_overlay.log: the window runs without a console."""
    import traceback
    try:
        with open(ARQUIVO.with_name("tasks_overlay.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + traceback.format_exc() + "\n")
    except OSError:
        pass


def ler():
    try:
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) and dados.get("passos") else None
    except (OSError, ValueError):
        return None


def sem_foco(hwnd):
    """Tool window, never activated, clicks go through."""
    estilo = user32.GetWindowLongW(hwnd, -20)
    user32.SetWindowLongW(hwnd, -20, estilo | 0x80 | 0x08000000 | 0x20 | 0x80000)


def clicavel(hwnd, sim):
    """While the list runs clicks go through; once it ends the OK button must receive them.

    The window still never takes focus (WS_EX_NOACTIVATE), so clicking OK does not pull the
    owner out of what they were doing.
    """
    estilo = user32.GetWindowLongW(hwnd, -20)
    user32.SetWindowLongW(hwnd, -20, (estilo & ~0x20) if sim else (estilo | 0x20))


def cantos_e_borda(hwnd):
    dwm = ctypes.windll.dwmapi
    dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)       # rounded
    dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(ctypes.c_int(rgb("#6b4318"))), 4)


def area_util():
    r = wintypes.RECT()
    user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)       # primary monitor work area
    return r.left, r.top, r.right, r.bottom


class Janela:
    def __init__(self):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (OSError, AttributeError):
            pass
        self.raiz = tk.Tk()
        self.raiz.withdraw()
        self.raiz.overrideredirect(True)
        self.raiz.attributes("-topmost", True)
        self.raiz.attributes("-alpha", 0.0)
        self.raiz.configure(bg=FUNDO)
        self.e = max(1.0, user32.GetDpiForSystem() / 96.0)
        self.tela = tk.Canvas(self.raiz, bg=FUNDO, highlightthickness=0, bd=0)
        self.tela.pack(fill="both", expand=True)
        self.f_titulo = tkfont.Font(family="Segoe UI Semibold", size=-self.p(14))
        self.f_texto = tkfont.Font(family="Segoe UI", size=-self.p(13))
        self.f_pequeno = tkfont.Font(family="Segoe UI", size=-self.p(11))
        self.dados = None
        self.id = None
        self.inicio = 0.0                # when this list appeared
        self.marcas = {}                 # step -> when it turned done/erro (check animation)
        self.estados = []
        self.visivel = False
        self.largura = self.p(330)
        self.altura = 0
        self.mtime = 0
        self.fechando = None             # when OK was clicked: the fade-out starts then
        self.botao = None                # OK button area (x0, y0, x1, y1) while the list is over
        self.sobre = False
        self.com_clique = False
        self.tela.bind("<Button-1>", self.clique)
        self.tela.bind("<Motion>", self.mover)
        self.tela.bind("<Leave>", lambda _: setattr(self, "sobre", False))
        self.raiz.update_idletasks()
        hwnd = user32.GetParent(self.raiz.winfo_id()) or self.raiz.winfo_id()
        self.hwnd = hwnd
        sem_foco(hwnd)
        cantos_e_borda(hwnd)

    def p(self, n):
        return int(round(n * self.e))

    # ---- state -------------------------------------------------------------------------------
    def atualizar_dados(self, agora):
        try:
            mtime = ARQUIVO.stat().st_mtime
        except OSError:
            return False
        if mtime != self.mtime:
            novos = ler()
            if novos:                    # a failed read (file being swapped) is retried next tick
                self.mtime = mtime
                if novos["id"] != self.id:
                    self.id, self.inicio, self.marcas, self.estados = novos["id"], agora, {}, []
                    self.visivel = False
                    self.altura = 0
                    self.fechando = None
                    self.botao = None
                self.dados = novos
                for i, passo in enumerate(novos["passos"]):
                    antes = self.estados[i] if i < len(self.estados) else None
                    if passo["estado"] in ("feito", "erro") and antes != passo["estado"]:
                        self.marcas[i] = agora
                self.estados = [p["estado"] for p in novos["passos"]]
        elif not self.dados:
            return False
        if not self.dados:
            return False
        if not self.dados.get("fim") and time.time() - mtime > MAX_PARADA:
            return False
        return True

    # ---- drawing -----------------------------------------------------------------------------
    def encaixar(self, deslocamento=0):
        passos = len(self.dados["passos"])
        altura = self.p(58) + passos * self.p(30) + self.p(10)
        if self.dados.get("fim"):
            altura += self.p(46)                       # footer with the OK button
        esq, topo, dir_, base = area_util()
        x = dir_ - self.largura - self.p(16)
        y = base - altura - self.p(16) + deslocamento
        self.raiz.geometry(f"{self.largura}x{altura}+{x}+{y}")
        self.altura = altura

    def cortar(self, texto, fonte, limite):
        if fonte.measure(texto) <= limite:
            return texto
        while texto and fonte.measure(texto + "…") > limite:
            texto = texto[:-1]
        return texto.rstrip() + "…"

    def icone(self, cx, cy, estado, momento, agora):
        """Status icon, drawn anti-aliased at the screen's real resolution."""
        r = self.p(9)
        n = 2 * r + 6
        m, e = n / 2, self.e
        pint = Pintura(n, n, FUNDO)
        if estado == "feito":
            t = min(1.0, (agora - momento) / 0.32) if momento else 1.0
            pint.disco(m, m, r * (0.55 + 0.45 * (1 - (1 - t) ** 3)), VERDE)
            pontos = [(m - r * 0.42, m + r * 0.02), (m - r * 0.1, m + r * 0.36),
                      (m + r * 0.46, m - r * 0.3)]
            ate = max(0.0, (t - 0.25) / 0.75) * 1.4     # 0.5 = first stroke, 0.9 = second
            tracado = [pontos[0]]
            if ate > 0:
                a = min(1.0, ate / 0.5)
                tracado.append((pontos[0][0] + (pontos[1][0] - pontos[0][0]) * a,
                                pontos[0][1] + (pontos[1][1] - pontos[0][1]) * a))
                if ate > 0.5:
                    b = min(1.0, (ate - 0.5) / 0.9)
                    tracado.append((pontos[1][0] + (pontos[2][0] - pontos[1][0]) * b,
                                    pontos[1][1] + (pontos[2][1] - pontos[1][1]) * b))
            if len(tracado) > 1:
                pint.linha(tracado, 2.2 * e, FUNDO)
        elif estado == "erro":
            pint.disco(m, m, r, VERMELHO)
            d = r * 0.38
            pint.linha([(m - d, m - d), (m + d, m + d)], 2.2 * e, FUNDO)
            pint.linha([(m - d, m + d), (m + d, m - d)], 2.2 * e, FUNDO)
        elif estado == "andando":
            pint.anel(m, m, r - e, 2 * e, "#3a2a14")
            pint.arco(m, m, r - e, 2.4 * e, -(agora * 300) % 360, 110, LARANJA)
        else:
            pint.anel(m, m, r - e * 0.8, 1.6 * e, APAGADO)
        imagem = pint.imagem()
        self.imagens.append(imagem)
        self.tela.create_image(cx, cy, image=imagem)
    def desenhar(self, agora):
        c, w = self.tela, self.largura
        c.delete("all")
        self.imagens = []                # Tk drops an image nobody references
        passos = self.dados["passos"]
        feitos = sum(1 for p in passos if p["estado"] == "feito")
        fim = self.dados.get("fim")
        ok = self.dados.get("ok", True)
        pad = self.p(16)
        # header: orange dot, title, counter
        lado = self.p(12)
        ponto = Pintura(lado, lado, FUNDO)
        ponto.disco(lado / 2, lado / 2, self.p(5), LARANJA)
        self.imagens.append(ponto.imagem())
        c.create_image(pad - self.p(1), self.p(22) - lado // 2, image=self.imagens[-1], anchor="nw")
        titulo = self.cortar(self.dados.get("titulo", "Tarefa"), self.f_titulo, w - pad * 2 - self.p(80))
        c.create_text(pad + self.p(18), self.p(22), text=titulo, anchor="w", fill=TEXTO,
                      font=self.f_titulo)
        c.create_text(w - pad, self.p(22), text=f"{feitos}/{len(passos)}", anchor="e",
                      fill=SUAVE, font=self.f_pequeno)
        # progress bar
        andando = any(p["estado"] == "andando" for p in passos)
        parcial = feitos + (0.5 if andando else 0)
        frac = 1.0 if fim and ok else parcial / len(passos)
        cor = VERDE if fim and ok else (VERMELHO if fim else LARANJA)
        comprimento, altura_barra = w - pad * 2, self.p(4)
        barra = Pintura(comprimento, altura_barra, FUNDO)
        barra.capsula(0, comprimento, PAINEL)
        barra.capsula(0, comprimento * frac, cor)
        self.imagens.append(barra.imagem())
        c.create_image(pad, self.p(37), image=self.imagens[-1], anchor="nw")
        # rows
        for i, passo in enumerate(passos):
            cy = self.p(58) + i * self.p(30) + self.p(10)
            estado = passo["estado"]
            self.icone(pad + self.p(9), cy, estado, self.marcas.get(i), agora)
            cor_texto = {"andando": TEXTO, "erro": VERMELHO, "feito": SUAVE}.get(estado, APAGADO)
            texto = self.cortar(passo["texto"], self.f_texto, w - pad * 2 - self.p(32))
            c.create_text(pad + self.p(30), cy, text=texto, anchor="w", fill=cor_texto,
                          font=self.f_texto)
        if fim:
            self.rodape(agora, ok, pad)
        else:
            self.botao = None

    def rodape(self, agora, ok, pad):
        """"Concluído" and the OK button: the list stays until the owner confirms."""
        c, w = self.tela, self.largura
        topo = self.p(58) + len(self.dados["passos"]) * self.p(30) + self.p(10)
        c.create_line(pad, topo, w - pad, topo, fill=PAINEL)
        meio = topo + self.p(23)
        c.create_text(pad, meio, anchor="w", font=self.f_texto,
                      text="Concluído" if ok else "Algo deu errado",
                      fill=VERDE if ok else VERMELHO)
        bw, bh = self.p(70), self.p(28)
        x0, y0 = w - pad - bw, meio - bh // 2
        self.botao = (x0, y0, x0 + bw, y0 + bh)
        pint = Pintura(bw, bh, FUNDO)
        pint.capsula(0, bw, "#ffa84d" if self.sobre else LARANJA)
        self.imagens.append(pint.imagem())
        c.create_image(x0, y0, image=self.imagens[-1], anchor="nw")
        c.create_text(x0 + bw / 2, y0 + bh / 2, text="OK", fill=FUNDO, font=self.f_titulo)

    def clique(self, evento):
        if self.botao and self.fechando is None:
            x0, y0, x1, y1 = self.botao
            if x0 <= evento.x <= x1 and y0 <= evento.y <= y1:
                self.fechando = time.time()

    def mover(self, evento):
        dentro = bool(self.botao and self.botao[0] <= evento.x <= self.botao[2]
                      and self.botao[1] <= evento.y <= self.botao[3])
        if dentro != self.sobre:
            self.sobre = dentro
            self.tela.configure(cursor="hand2" if dentro else "")

    # ---- loop --------------------------------------------------------------------------------
    def passo(self):
        try:
            if not self.quadro():
                self.raiz.destroy()
                return
        except tk.TclError:                  # the window is gone
            return
        except Exception:
            registrar_erro()                 # never freeze: draw again on the next tick
        self.raiz.after(33, self.passo)

    def quadro(self):
        """One frame. False when the window must close."""
        agora = time.time()
        if not self.atualizar_dados(agora):
            return False
        fim = self.dados.get("fim")
        entrada = min(1.0, (agora - self.inicio) / ENTRA)
        alfa, deslocamento = ALFA * entrada, self.p(18) * (1 - entrada) ** 2
        if fim and not self.com_clique:          # list over: the OK button must get clicks
            clicavel(self.hwnd, True)
            self.com_clique = True
        elif not fim and self.com_clique:
            clicavel(self.hwnd, False)
            self.com_clique = False
        if self.fechando is not None:            # OK was clicked: fade out
            saida = (agora - self.fechando) / SOME
            if saida >= 1.0:
                self.mtime = 0                   # last look: a new list may have arrived
                novos = ler()
                if not novos or novos["id"] == self.id:
                    return False
                self.atualizar_dados(agora)
                saida = 0.0
            alfa *= 1 - saida
            deslocamento = self.p(10) * saida
        self.encaixar(int(deslocamento))
        self.desenhar(agora)
        self.raiz.attributes("-alpha", alfa)
        if not self.visivel:
            self.raiz.deiconify()
            sem_foco(self.hwnd)
            user32.SetWindowPos(self.hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # topmost, no focus
            self.visivel = True
        return True
    def rodar(self):
        self.raiz.after(10, self.passo)
        self.raiz.mainloop()


def uma_so_copia():
    mutex = kernel32.CreateMutexW(None, False, "Nyx.TaskOverlay")
    return mutex if kernel32.GetLastError() != 183 else None


if __name__ == "__main__":
    trava = uma_so_copia()
    if trava is None:
        sys.exit(0)
    Janela().rodar()
