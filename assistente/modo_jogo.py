"""Modo jogo: liga o Bluetooth se preciso e fecha o que atrapalha antes de jogar.

Não mexe no volume nem abre a Steam.

Primeiro pede para cada janela fechar (o programa pode perguntar se quer salvar e ficar
aberto). Depois encerra à força só os programas de SEGUNDO_PLANO que já não têm janela.
Rode com --simular para só ver o que seria fechado.
"""
import csv
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

# Nomes em minúsculas, sem ".exe".
NUNCA_FECHAR = {
    # Windows
    "explorer", "dwm", "textinputhost", "tabtip", "shellexperiencehost",
    "startmenuexperiencehost", "searchhost", "lockapp", "audiodg",
    # o próprio assistente e sessões de terminal com trabalho em andamento
    "python", "pythonw", "claude", "windowsterminal", "powershell", "pwsh", "cmd", "conhost",
    # o que o jogo usa
    "steam", "steamwebhelper", "gameoverlayui", "ds4windows", "nvidia overlay", "nvcontainer",
    "speed",
}
SEGUNDO_PLANO = {
    "chrome", "msedge", "discord", "bittorrent", "utorrent", "epicgameslauncher",
    "epicwebhelper", "eadesktop", "ealauncher", "riotclientservices", "riotclientux",
    "phoneexperiencehost", "crossdeviceservice", "onedrive", "ms-teams", "teams", "spotify",
}
LANCADORES = {"epicgameslauncher", "epicwebhelper", "eadesktop", "ealauncher",
              "riotclientservices", "riotclientux"}
PASTAS_DE_JOGO = ("\\steamapps\\common\\", "\\epic games\\", "\\riot games\\", "\\ea games\\")
NOMES_FALADOS = {"chrome": "Chrome", "msedge": "Edge", "notepad": "Bloco de Notas",
                 "discord": "Discord", "bittorrent": "BitTorrent",
                 "applicationframehost": "um aplicativo do Windows"}

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Rádio do Windows (WinRT), pelo PowerShell 5.1. Sem aspas duplas: vai direto em -Command.
SCRIPT_BLUETOOTH = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$converter = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Esperar($operacao, $tipo) {
    $tarefa = $converter.MakeGenericMethod($tipo).Invoke($null, @($operacao))
    if (-not $tarefa.Wait(10000)) { throw 'sem resposta' }
    $tarefa.Result
}
$null = [Windows.Devices.Radios.Radio,Windows.System.Devices,ContentType=WindowsRuntime]
$acesso = [Windows.Devices.Radios.RadioAccessStatus]
$null = Esperar ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) $acesso
$radios = Esperar ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
$bluetooth = @($radios | Where-Object { $_.Kind -eq 'Bluetooth' })
if (-not $bluetooth) { 'ausente' }
elseif (-not ($bluetooth | Where-Object { $_.State -ne 'On' })) { 'ligado' }
elseif ($env:SO_VER) { 'desligado' }
else {
    $respostas = $bluetooth | ForEach-Object { Esperar ($_.SetStateAsync('On')) $acesso }
    if ($respostas | Where-Object { $_ -ne 'Allowed' }) { 'falhou' } else { 'liguei' }
}
"""


def bluetooth(so_ver=False):
    """Liga o Bluetooth se estiver desligado. Devolve ligado, liguei, desligado, ausente ou falhou."""
    try:
        saida = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", SCRIPT_BLUETOOTH],
            capture_output=True, text=True, errors="replace", timeout=20,
            env={**os.environ, "SO_VER": "1" if so_ver else ""},
            creationflags=subprocess.CREATE_NO_WINDOW).stdout.split()
    except (OSError, subprocess.TimeoutExpired):
        return "falhou"
    return saida[-1] if saida else "falhou"


def caminho_de(pid):
    processo = kernel32.OpenProcess(0x1000, False, pid)     # consulta limitada
    if not processo:
        return ""
    try:
        buffer, tamanho = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        ok = kernel32.QueryFullProcessImageNameW(processo, 0, buffer, ctypes.byref(tamanho))
        return buffer.value.lower() if ok else ""
    finally:
        kernel32.CloseHandle(processo)


def processos():
    """{pid: nome} dos processos em execução."""
    saida = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True,
                           text=True, errors="replace",
                           creationflags=subprocess.CREATE_NO_WINDOW).stdout
    return {int(linha[1]): linha[0].lower().removesuffix(".exe")
            for linha in csv.reader(saida.splitlines()) if len(linha) > 1}


def tela_cheia(janela):
    class Monitor(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("tela", wintypes.RECT),
                    ("util", wintypes.RECT), ("flags", wintypes.DWORD)]

    area, monitor = wintypes.RECT(), Monitor(cbSize=ctypes.sizeof(Monitor))
    user32.GetWindowRect(janela, ctypes.byref(area))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(janela, 2), ctypes.byref(monitor))
    t = monitor.tela
    return (area.left <= t.left and area.top <= t.top
            and area.right >= t.right and area.bottom >= t.bottom)


def janelas():
    """[(janela, pid, em_tela_cheia)] das janelas que o usuário vê."""
    achadas = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cada(janela, _):
        escondida = wintypes.DWORD()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(
            wintypes.HWND(janela), 14, ctypes.byref(escondida), 4)
        if (user32.IsWindowVisible(janela) and user32.GetWindowTextLengthW(janela)
                and not user32.GetWindow(janela, 4)             # sem dona
                and not user32.GetWindowLongW(janela, -20) & 0x80    # não é ferramenta
                and not escondida.value):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(janela, ctypes.byref(pid))
            achadas.append((janela, pid.value, tela_cheia(janela)))
        return True

    user32.EnumWindows(cada, 0)
    return achadas


def jogo_aberto(nome, pid):
    caminho = caminho_de(pid)
    return (nome not in LANCADORES and "\\launcher\\" not in caminho
            and "\\riot client\\" not in caminho
            and any(pasta in caminho for pasta in PASTAS_DE_JOGO))


def plano():
    """O que fazer: janelas a fechar e processos de segundo plano a encerrar."""
    lista = processos()
    jogando = any(jogo_aberto(n, p) for p, n in lista.items() if n not in NUNCA_FECHAR)
    protegidos = NUNCA_FECHAR | (LANCADORES if jogando else set())
    pedir = []
    for janela, pid, cheia in janelas():
        nome = lista.get(pid)
        if (not nome or pid == os.getpid() or nome in protegidos
                or jogo_aberto(nome, pid)
                or (cheia and nome not in SEGUNDO_PLANO)):      # provável jogo
            continue
        pedir.append((janela, pid, nome))
    encerrar = {p: n for p, n in lista.items() if n in SEGUNDO_PLANO - protegidos}
    return pedir, encerrar


def ativar(simular=False):
    """Executa o modo jogo e devolve a frase para falar."""
    pedir, encerrar = plano()
    alvos = {n for _, _, n in pedir} | set(encerrar.values())
    if simular:
        return ("Fecharia janelas de: " + ", ".join(sorted({n for _, _, n in pedir}) or ["nada"])
                + ". Encerraria em segundo plano: "
                + ", ".join(sorted(set(encerrar.values())) or ["nada"])
                + f". Bluetooth: {bluetooth(so_ver=True)}.")
    radio = {"liguei": " Liguei o Bluetooth.",
             "falhou": " Não consegui ligar o Bluetooth."}.get(bluetooth(), "")
    for janela, _, _ in pedir:
        user32.PostMessageW(janela, 0x0010, 0, 0)               # WM_CLOSE
    time.sleep(4)
    abertos = {pid for _, pid, _ in janelas()}
    _, restantes = plano()
    for pid in restantes:
        if pid not in abertos:                  # quem ainda tem janela pode estar salvando
            subprocess.run(["taskkill", "/f", "/pid", str(pid)], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
    time.sleep(1)
    vivos = processos()
    com_janela = {vivos[p] for _, p, _ in janelas() if p in vivos}
    ficaram = alvos & com_janela
    fechados = alvos - set(vivos.values())
    if not alvos:
        return "Modo jogo ativado. Não havia nada para fechar." + radio
    quantos = "1 programa" if len(fechados) == 1 else f"{len(fechados)} programas"
    frase = f"Modo jogo ativado. Fechei {quantos}."
    if ficaram:
        nomes = ", ".join(sorted(NOMES_FALADOS.get(n, n) for n in ficaram))
        frase += f" Continuam abertos: {nomes}."
    return frase + radio


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(ativar(simular="--simular" in sys.argv))
