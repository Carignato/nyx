"""Moves files saved under the old Portuguese names to the English names.

Runs once per process, when imported: it is idempotent (a file already moved is skipped) and
never overwrites. Covers the user data folder (%LOCALAPPDATA%/Nyx), the files generated next to
the program, and the leftover program files of older versions.
"""
import logging
import os
from pathlib import Path

APP = Path(__file__).resolve().parent
DATA = Path(os.environ["LOCALAPPDATA"]) / "Nyx"

# (old, new) relative to the user data folder.
DATA_FILES = (
    ("senha.json", "password.json"),
    ("conectores.json", "connectors.json"),
    ("permissoes.json", "permissions.json"),
    ("pedidos_para_o_claude.md", "requests_for_claude.md"),
    ("sobre_mim.md", "about_me.md"),
    ("sobre_mim.md.bak", "about_me.md.bak"),
    ("carinha.ini", "face.ini"),
    ("estado.txt", "state.txt"),
    ("comando.txt", "command.txt"),
    ("perfil-chrome", "chrome-profile"),
    ("mensageiros", "messengers"),
    ("messengers/perfis", "messengers/profiles"),
)
# Generated next to the program.
APP_FILES = (
    ("resposta.mp3", "reply.mp3"),
    ("acordando.mp3", "waking.mp3"),
    ("frases", "phrases"),
    ("tempos.jsonl", "timings.jsonl"),
    ("conversa.log", "conversation.log"),
)
# Program files of older versions: removed once the new one exists.
OLD_PROGRAM = (
    ("celular.py", "phone.py"), ("conectores.py", "connectors.py"),
    ("conectores.cmd", "connectors.cmd"), ("conectores.exemplo.json", "connectors.example.json"),
    ("configurar.py", "configure.py"), ("configurar.cmd", "configure.cmd"),
    ("configurar-mensagens.cmd", "configure-messaging.cmd"),
    ("conhecer_regras.md", "interview_rules.md"), ("conversa.py", "conversation.py"),
    ("definir-senha.cmd", "set-password.cmd"), ("estado.py", "state.py"), ("fluxo.py", "flow.py"),
    ("mensagens.py", "messages.py"), ("modo_jogo.py", "game_mode.py"),
    ("navegador.py", "browser.py"), ("painel_api.py", "panel_api.py"), ("perfil.py", "profile.py"),
    ("permissoes.py", "permissions.py"), ("senha.py", "password.py"), ("tempos.py", "timings.py"),
    ("voz.py", "voice.py"), ("kokoro_voz.py", "kokoro_voice.py"), ("voz_regras.md", "voice_rules.md"),
)


def _move(pasta, antigo, novo):
    origem, destino = pasta / antigo, pasta / novo
    if origem.exists() and not destino.exists():
        try:
            origem.rename(destino)
        except OSError as erro:
            logging.warning("Could not move %s: %r", origem, erro)


def migrate():
    if DATA.is_dir():
        for antigo, novo in DATA_FILES:
            _move(DATA, antigo, novo)
        perfis = DATA / "messengers" / "profiles"
        if perfis.is_dir():                         # login markers: x.conectado -> x.connected
            for marca in perfis.glob("*.conectado"):
                _move(perfis, marca.name, marca.stem + ".connected")
    for antigo, novo in APP_FILES:
        _move(APP, antigo, novo)
    for antigo, novo in OLD_PROGRAM:
        if (APP / novo).exists() and (APP / antigo).is_file():
            try:
                (APP / antigo).unlink()
            except OSError:
                pass
    antiga = APP / "mensageiros"                    # old package folder: only caches are left
    if antiga.is_dir() and (APP / "messengers").is_dir():
        import shutil
        shutil.rmtree(antiga, ignore_errors=True)


try:
    migrate()
except Exception as erro:                           # never take the program down
    logging.warning("Legacy file migration failed: %r", erro)
