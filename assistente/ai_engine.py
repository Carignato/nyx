"""Which AI answers: Claude (default) or NVIDIA Nemotron, with the user's own NVIDIA key.

The choice lives in %LOCALAPPDATA%\\Nyx\\ai_engine.json; the key is encrypted by Windows (DPAPI).
The Claude Agent SDK stays the agent in both cases, so tools, permissions and the spoken
confirmation do not change: with NVIDIA, claude.exe talks to a translator on this PC
(nvidia_proxy.py). No SDK import here, so the Painel and the installer can use it.

    python ai_engine.py --install     (installer: JSON on stdin, never on the command line)
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import json
import logging
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

import secret_store

FILE = Path(os.environ.get("NYX_AI_ENGINE")
            or Path(os.environ.get("LOCALAPPDATA", ".")) / "Nyx" / "ai_engine.json")
ENGINES = ("claude", "nvidia")
DEFAULT_MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
BASE_URL = "https://integrate.api.nvidia.com/v1"
MODEL_PATTERN = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._:-]+")


class EngineError(Exception):
    """The message is shown to the user."""


def load():
    """{"engine", "model", "key"}; the key stays encrypted. A missing or broken file is Claude."""
    try:
        data = json.loads(FILE.read_text(encoding="utf-8-sig"))
        engine, model, key = data.get("engine"), data.get("model"), data.get("key")
    except FileNotFoundError:
        engine = model = key = None
    except (OSError, ValueError, AttributeError) as error:
        logging.warning("Unreadable AI engine file, using Claude: %r", error)
        engine = model = key = None
    return {"engine": engine if engine in ENGINES else "claude",
            "model": model if isinstance(model, str) and MODEL_PATTERN.fullmatch(model)
            else DEFAULT_MODEL,
            "key": key if isinstance(key, str) else ""}


def is_nvidia():
    return load()["engine"] == "nvidia"


def api_key():
    """The decrypted NVIDIA key, or "" when there is none or this account cannot open it."""
    stored = load()["key"]
    if not stored:
        return ""
    try:
        return secret_store.unprotect(stored).decode()
    except (OSError, ValueError) as error:
        logging.warning("Could not open the NVIDIA key: %s", type(error).__name__)
        return ""


def clean_key(key):
    key = str(key or "").strip()
    if key and not re.fullmatch(r"[\x21-\x7e]{20,200}", key):
        raise EngineError("A chave da NVIDIA parece incompleta: copie de novo, sem espaços. / "
                          "The NVIDIA key looks incomplete: copy it again, without spaces.")
    return key


def clean_model(model):
    model = str(model or "").strip() or DEFAULT_MODEL
    if not MODEL_PATTERN.fullmatch(model):
        raise EngineError("ID de modelo inválido (exemplo: nvidia/nemotron-3.5-super-vl-120b-a12b). / "
                          "Invalid model ID.")
    return model


def save(engine, model=None, key="", forget_key=False):
    """An empty key keeps the stored one. NVIDIA can only be chosen with a key."""
    if engine not in ENGINES:
        raise EngineError("Motor desconhecido. / Unknown engine.")
    current = load()
    key = clean_key(key)
    stored = secret_store.protect(key.encode()) if key else "" if forget_key else current["key"]
    if engine == "nvidia" and not stored:
        raise EngineError("Informe a sua chave da NVIDIA (build.nvidia.com). / "
                          "Enter your NVIDIA API key (build.nvidia.com).")
    data = {"engine": engine, "model": clean_model(model or current["model"]), "key": stored}
    FILE.parent.mkdir(parents=True, exist_ok=True)
    partial = FILE.with_name(FILE.name + ".partial")
    partial.write_text(json.dumps(data), encoding="utf-8")
    os.replace(partial, FILE)
    return data


def error_text(status, english=False):
    """One sentence for a failed request to NVIDIA. status 0 = no connection."""
    if status == 429:
        pt, en = ("A NVIDIA limitou os pedidos. Espere cerca de um minuto e fale de novo.",
                  "NVIDIA is limiting requests. Wait about a minute and ask again.")
    elif status in (401, 403):
        pt, en = ("A NVIDIA recusou a chave. Confira a chave no Painel do Nyx.",
                  "NVIDIA refused the key. Check it in the Nyx Panel.")
    elif status == 404:
        pt, en = ("A sua conta da NVIDIA não tem acesso a esse modelo. Veja o modelo no Painel "
                  "do Nyx.", "Your NVIDIA account has no access to this model. Check the model "
                  "in the Nyx Panel.")
    elif status == 0:
        pt, en = ("Não consegui falar com a NVIDIA. Confira a internet.",
                  "I could not reach NVIDIA. Check the internet connection.")
    else:
        pt, en = (f"A NVIDIA retornou um erro {status}. Veja o log.",
                  f"NVIDIA returned error {status}. See the log.")
    return en if english else pt


def check(key="", model="", english=False, base_url=BASE_URL):
    """One tiny real request: (worked, sentence). An empty key uses the stored one."""
    key = clean_key(key) or api_key()
    model = clean_model(model or load()["model"])
    if not key:
        return False, ("No NVIDIA key yet." if english else "Ainda sem chave da NVIDIA.")
    body = {"model": model, "max_tokens": 1,
            "messages": [{"role": "user", "content": "ok"}],
            "chat_template_kwargs": {"enable_thinking": False}}
    request = urllib.request.Request(
        base_url + "/chat/completions", json.dumps(body).encode(),
        {"Content-Type": "application/json", "Authorization": "Bearer " + key})
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            answer.read()
    except urllib.error.HTTPError as error:
        return False, error_text(error.code, english)
    except (OSError, ValueError):
        return False, error_text(0, english)
    return True, (f"{model} answered." if english else f"{model} respondeu.")


def sdk_env():
    """Extra environment for ClaudeAgentOptions: empty with Claude."""
    settings = load()
    if settings["engine"] != "nvidia":
        return {}
    import nvidia_proxy
    address, token = nvidia_proxy.start()
    model = settings["model"]
    no_proxy = ",".join(filter(None, (os.environ.get("NO_PROXY"), "127.0.0.1", "localhost")))
    return {
        "ANTHROPIC_BASE_URL": address,
        "ANTHROPIC_AUTH_TOKEN": token,        # only opens the local translator
        "ANTHROPIC_API_KEY": "",
        "CLAUDE_CODE_OAUTH_TOKEN": "",
        "CLAUDE_CODE_USE_BEDROCK": "",
        "CLAUDE_CODE_USE_VERTEX": "",
        "ANTHROPIC_MODEL": model,
        "ANTHROPIC_DEFAULT_HAIKU_MODEL": model,
        "ANTHROPIC_DEFAULT_SONNET_MODEL": model,
        "ANTHROPIC_DEFAULT_OPUS_MODEL": model,
        "ANTHROPIC_SMALL_FAST_MODEL": model,
        "CLAUDE_CODE_SUBAGENT_MODEL": model,
        "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS": "1",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "CLAUDE_CODE_MAX_RETRIES": "1",       # by voice, a long silent retry is worse than an error
        "NO_PROXY": no_proxy,
    }


def install():
    """Installer step: {"engine", "model", "key"} on stdin. Exit code 1 and a reason on failure."""
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig") or "{}")
        save(data.get("engine"), data.get("model"), data.get("key"))
    except (EngineError, OSError, ValueError) as error:
        print(error)
        return 1
    print("AI engine saved.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["--install"]:
        sys.exit(install())
    sys.exit(__doc__)
