"""Opens Claude Code with the nyx-agent in a visible terminal, when asked by voice.

It is an ordinary interactive session in the normal permission mode: the user approves things
with the keyboard, in that window. Nyx has no channel into it and approves nothing there.
The transcribed speech goes as one argument to claude.exe, never through a shell.
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import config

AGENT = "nyx-agent"
# {"repo_path": "..."}: where the Nyx source code is on this computer.
SETTINGS = Path(os.environ.get("NYX_AGENT_FILE")
                or Path(os.environ.get("LOCALAPPDATA", ".")) / "Nyx" / "agent_session.json")
PREFIX = "Pedido que fiz por voz à Nyx (transcrição, pode ter erros): "

# How Whisper tends to write the name.
_NAMES = "|".join(sorted({*(re.escape(n) for n in config.NOMES), "nyx", "nix", "niks", "nyks",
                          "nics", "niques?", "nick", "onyx", "onix", "lix", "mix"}))
_VERBS = (r"(?:acion\w*|cham\w*|abr[aei]\w*|inici\w*|ativ[aeo]\w*|lig(?:a|ue|ar)|"
          r"ped[ei]\w*|peça|mand[ae]\w*)")
REQUEST = re.compile(rf"(?i)\b{_VERBS}\b(?:[\s,]+\w+){{0,3}}?[\s,]+"
                     rf"(?:agente[\s,]+(?:d[aoe][\s,]+)?(?:{_NAMES})|(?:{_NAMES})[\s-]agent)\b")
_LINK = re.compile(r"(?i)^(?:(?:e|por favor|agora|aí|pra mim|para mim)\b[\s,.]*)*"
                   r"(?:(?:(?:peça|pede|diga|diz|manda|mande|fala|fale)\s+(?:para|pra|a)?\s*"
                   r"(?:ele|ela)?|para|pra|que)\b[\s,:]*)?")
# "passa isso para o agente / para o Claude". Whisper often writes "agente" as "a gente", which
# also means "us", so that spelling only counts with the name, "direto" or "ele".
HAND_OVER = re.compile(
    rf"(?i)\b(?:(?:re)?pass\w*|envi\w*|deleg\w*|mand[ae]\w*)\b(?:[\s,]+\w+){{0,3}}?[\s,]+"
    rf"(?:(?:para|pra|pro|ao)[\s,]+(?:o[\s,]+)?(?:agente(?:[\s,]+(?:d[aoe][\s,]+)?(?:{_NAMES}))?|"
    rf"claude(?:[\s,]+code)?)\b|(?:para|pra)[\s,]+a[\s,]+gente(?=[\s,]+(?:{_NAMES}|diret\w*|"
    rf"(?:para|pra)[\s,]+ele)\b)(?:[\s,]+(?:{_NAMES})\b)?)")
# A task that only points back at the conversation.
_VAGUE = re.compile(r"(?i)^(?:$|(?:isso|isto|esse|essa|direto|diretamente|agora|ele|já|como)\b)")


def with_context(task, earlier):
    """Adds the previous sentences when the task alone says nothing ("passa isso para o agente")."""
    if not _VAGUE.match(task) or not earlier:
        return task
    return "o que eu estava pedindo antes: " + " / ".join(earlier)


def requested_task(text):
    """None when the sentence does not call the agent; otherwise the task said with it ("" if none)."""
    found = REQUEST.search(text) or HAND_OVER.search(text)
    if not found:
        return None
    # A leading "Não," corrects the previous answer; it does not deny this request.
    before = re.sub(r"^\s*(?:não|nao)\s*[,.!]", "", text[:found.start()].lower())
    if re.search(r"\b(não|nao|como|o que|por que|porque)\b", before):
        return None
    rest = text[found.end():].strip(" \t\r\n,.:;!?-")
    return _LINK.sub("", rest).strip(" ,.:;!?-")


def repository():
    """The configured source folder; without a setting, the folder Nyx is installed in. Or None."""
    candidates = []
    try:
        candidates.append(Path(json.loads(SETTINGS.read_text(encoding="utf-8-sig"))["repo_path"]))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    candidates.append(Path(__file__).resolve().parent.parent)     # the install folder
    return next((p for p in candidates if (p / "assistente" / "nyx.py").is_file()), None)


def claude_exe():
    """Path of claude.exe. A .cmd shim is never run: cmd.exe would interpret the speech."""
    found = shutil.which("claude")
    candidates = []
    if found:
        candidates = [Path(found), Path(found).parent / "node_modules" / "@anthropic-ai"
                      / "claude-code" / "bin" / "claude.exe"]
    candidates.append(Path.home() / ".local" / "bin" / "claude.exe")
    return next((c for c in candidates if c.suffix.lower() == ".exe" and c.is_file()), None)


def problem():
    """The sentence explaining why it cannot be opened, or None when it can."""
    repo = repository()
    if repo is None:
        return ("Não achei a pasta do projeto da Nyx. Informe o caminho no arquivo "
                "agent session, na pasta AppData, Local, Nyx.")
    if not any((base / ".claude" / "agents" / f"{AGENT}.md").is_file()
               for base in (repo, Path.home())):
        return "Não achei o agente da Nyx nessa pasta."
    if claude_exe() is None:
        return "Não achei o Claude Code instalado neste computador."
    return None


def command(task):
    line = [str(claude_exe()), "--agent", AGENT, "--permission-mode", "manual"]
    return line + [PREFIX + task] if task else line


def open_session(task):
    """Starts the session in a new console window and returns the sentence to be spoken."""
    reason = problem()
    if reason:
        return reason
    # Without what a parent Claude Code or this program may have put in the environment.
    environment = {key: value for key, value in os.environ.items()
                   if not key.upper().startswith(("CLAUDECODE", "CLAUDE_CODE_", "CLAUDE_AGENT_"))
                   and key != "NYX_PID"}
    try:
        subprocess.Popen(command(task), cwd=repository(), env=environment,
                         creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    except OSError:
        return "Não consegui abrir o Claude Code."
    return "Abri o agente. Continue na janela."
