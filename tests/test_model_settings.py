"""Model/effort switch: local parser variations, tool validation and Conversa.definir_ajuste.
No network and no Claude session."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

PASTA = Path(tempfile.mkdtemp(prefix="nyx-ms-"))
os.environ.update(NYX_ESTADO=str(PASTA / "state.txt"), NYX_PERMISSOES=str(PASTA / "perm.json"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))
sys.stdout.reconfigure(encoding="utf-8")

import conversation as c  # noqa: E402
import model_settings as ms  # noqa: E402

falhas = 0


def confere(nome, obtido, esperado):
    global falhas
    ok = obtido == esperado
    falhas += not ok
    print(("ok   " if ok else "FALHA"), nome, "" if ok else f"-> {obtido!r} (esperado {esperado!r})")


# Local fast path: (text, model, effort) the program resolves without Claude.
class Falsa(c.Conversa):
    def __init__(self):
        self.modelo_fixo = self.esforco_fixo = None
        self.aplicado = c.NIVEIS["NORMAL"]
        self.cliente = None


def local(texto):
    f = Falsa()
    r = f.comando_de_ajuste(texto)
    return r, f.modelo_fixo, f.esforco_fixo


for texto, resp, m, e in [
    ("muda para o sonnet 5.5, esforço medio", "Modelo Sonnet. Esforço médio.", "sonnet", "medium"),
    ("mudar para sonnet esforço médio", "Modelo Sonnet. Esforço médio.", "sonnet", "medium"),
    ("troca pra opus com esforço alto", None, None, None),   # "com" ok, but see below
    ("esforço mediano e modelo sonnet", "Modelo Sonnet. Esforço médio.", "sonnet", "medium"),
    ("muda o esforço para medio", "Esforço médio.", None, "medium"),
    ("esforço intermediário", "Esforço médio.", None, "medium"),
    ("modelo opus", "Modelo Opus.", "opus", None),
    ("usa o sonete esforço baixo", "Modelo Sonnet. Esforço baixo.", "sonnet", "low"),
]:
    r, mm, ee = local(texto)
    if texto.startswith("troca pra opus"):
        confere(texto + " (alguma resposta)", r is not None and mm == "opus" and ee == "high", True)
    else:
        confere(texto, (r, mm, ee), (resp, m, e))

# Compound with another task must NOT be swallowed locally: goes to Claude and its tool.
confere("composto vai ao Claude", local("muda pro sonnet esforço médio e abre o stremio")[0], None)

# Tool validation.
confere("validate ok", ms.apply_request("sonnet", "medium"), ("sonnet", "medium", None))
confere("validate sinonimo", ms.apply_request("Sonnet 5.5", "Médio")[:2], ("sonnet", "medium"))
confere("validate alto/opus", ms.apply_request("Opus", "esforço alto")[:2], ("opus", "high"))
confere("validate extra alto", ms.apply_request(None, "extra alto")[:2], (None, "xhigh"))
confere("validate mediano", ms.apply_request(None, "mediano")[:2], (None, "medium"))
confere("validate auto", ms.apply_request("automático", "auto")[:2], ("auto", "auto"))
confere("validate invalido modelo", ms.apply_request("gpt", None)[2] is not None, True)
confere("validate invalido esforco", ms.apply_request(None, "turbo")[2] is not None, True)
confere("validate vazio", ms.apply_request(None, None)[2] is not None, True)
confere("validate transcricao haiku", ms.normalize_model("raiku"), "haiku")


async def tool_flow():
    f = Falsa()
    chamadas = []

    async def aplicar(cliente, m, e):
        chamadas.append((m, e))
        f.aplicado = (m, e)
    f.aplicar = aplicar
    f.cliente = object()
    t = await f.definir_ajuste("sonnet", "medium")
    confere("tool texto", t.startswith("Modelo Sonnet, Esforço médio."), True)
    confere("tool aplicou", chamadas, [("sonnet", "medium")])
    t = await f.definir_ajuste("current", None)
    confere("tool consulta", t, "Modelo Sonnet, esforço médio.")
    await f.definir_ajuste("auto", "auto")
    confere("tool auto limpa", (f.modelo_fixo, f.esforco_fixo), (None, None))

asyncio.run(tool_flow())
print("falhas:", falhas)
sys.exit(1 if falhas else 0)
