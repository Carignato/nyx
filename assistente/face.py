"""Brings the on-screen face (Nyx-Face.exe) back when the user lost it."""
import logging
import os
import subprocess
from pathlib import Path

EXE = Path(__file__).resolve().parent.parent / "Nyx-Face.exe"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def close_running():
    """Closes the face of this installation only (by full path). True if one was open."""
    script = ("$p = @(Get-Process Nyx-Face -ErrorAction SilentlyContinue | "
              "Where-Object { $_.Path -eq $env:NYX_FACE }); "
              "if ($p) { $p | Stop-Process -Force; $p | Wait-Process -Timeout 5; 'open' }")
    done = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True,
                          text=True, timeout=20, creationflags=HIDDEN,
                          env={**os.environ, "NYX_FACE": str(EXE)})
    return "open" in done.stdout


def show():
    """Opens the face; if it was already open but out of sight, brings it to the main screen.

    Returns the sentence to be spoken.
    """
    if not EXE.exists():
        return "Não achei a carinha nesta instalação."
    try:
        was_open = close_running()
        command = [str(EXE)]
        parent = os.environ.get("NYX_PID", "")          # set by nyx.py: the face closes with it
        if parent.isdigit():
            command += ["--pai", parent]
        if was_open:
            command += ["--pos", "-1,-1"]              # off screen: Face.cs uses the default corner
        logging.info("Carinha: %s", "reiniciada a pedido" if was_open else "aberta a pedido")
        subprocess.Popen(command, cwd=EXE.parent, creationflags=HIDDEN)
    except (OSError, subprocess.SubprocessError):
        return "Não consegui abrir a carinha."
    return SHOWN


SHOWN = "Voltei pra tela."           # spoken; cached with the other ready-made phrases
