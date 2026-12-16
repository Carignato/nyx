"""Model/effort switch as a structured MCP tool: the LLM understands the intent in natural
language (voice or chat, any order, compound sentences) and calls this with validated values.

Pure helpers here have no SDK dependency, so tests run without network.
"""
import re
import unicodedata

MODELS = {"haiku": "Haiku", "sonnet": "Sonnet", "opus": "Opus"}
EFFORTS = {"low": "baixo", "medium": "médio", "high": "alto", "xhigh": "extra alto",
           "max": "máximo"}
# Spoken/typed synonyms, accent-free. Order matters: "extra alto" before "alto".
EFFORT_WORDS = (
    ("xhigh", r"x ?high|extra alt[oa]|muito alt[oa]|altissim[oa]"),
    ("max", r"max|maxim[oa]|maximum|total"),
    ("high", r"high|alt[oa]|forte|profund[oa]"),
    ("medium", r"medium|medi[oa]|mediano|medianos?|intermediari[oa]|moderad[oa]|normal"),
    ("low", r"low|baix[oa]|minim[oa]|leve|rapid[oa]"),
)
MODEL_WORDS = (
    ("haiku", r"[hr]{0,2}a[iy] ?[ouiy]? ?[ck]u|[hr]?ai ?k[oa]i?|haico|high ?[ck]u|hi ?ku|"
              r"reiku|heiku|haiku"),
    ("sonnet", r"sonn?ett?[eio]?|so ?net[ei]?|sonit[ei]?|sonato|solet[eio]?"),
    ("opus", r"h?opu[sz]|opos|opis|o pus|oppus"),
)
AUTO_WORDS = r"auto|automatic[oa]|padrao|default|original|volta\w* ao normal"

SCHEMA = {
    "type": "object",
    "properties": {
        "model": {"type": "string",
                  "enum": ["haiku", "sonnet", "opus", "auto", "current"],
                  "description": "Modelo pedido. auto = volta à escolha automática; "
                                 "current = só consultar. Omita se o usuário não falou de modelo."},
        "effort": {"type": "string",
                   "enum": ["low", "medium", "high", "xhigh", "max", "auto", "current"],
                   "description": "Esforço de raciocínio: low=baixo, medium=médio/mediano, "
                                  "high=alto, xhigh=extra alto, max=máximo. Omita se não falou."},
    },
}
DESCRIPTION = (
    "Troca o modelo (Haiku, Sonnet, Opus) e/ou o esforço de raciocínio, ou diz qual está em uso. "
    "Use quando o usuário pedir qualquer mudança de modelo ou de esforço, em qualquer ordem, "
    "junto ou separado, mesmo dentro de uma frase com outros pedidos. Passe só o que ele pediu. "
    "Se for ambíguo (ex.: 'mais forte'), pergunte antes de chamar.")


def plain(text):
    text = unicodedata.normalize("NFKD", str(text).lower()).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def normalize_model(value):
    """Canonical model name, "auto"/"current", or None if the value is not valid."""
    word = plain(value)
    if not word:
        return None
    if word in MODELS or word in ("current",):
        return word
    if re.fullmatch(AUTO_WORDS, word):
        return "auto"
    for name, pattern in MODEL_WORDS:
        if re.search(rf"\b({pattern})\b", word):
            return name
    return None


def normalize_effort(value):
    """Canonical effort, "auto"/"current", or None if the value is not valid."""
    word = plain(value)
    word = re.sub(r"\besforco\b", "", word).strip()
    if not word:
        return None
    if word in EFFORTS or word == "current":
        return word
    if re.fullmatch(AUTO_WORDS, word):
        return "auto"
    for level, pattern in EFFORT_WORDS:
        if re.fullmatch(rf"({pattern})", word) or re.search(rf"\b({pattern})\b", word):
            return level
    return None


def apply_request(model, effort):
    """Validates both values. Returns (model, effort, error); a missing one stays None."""
    new_model = new_effort = None
    if model not in (None, ""):
        new_model = normalize_model(model)
        if new_model is None:
            return None, None, f"Modelo inválido: {model!r}. Use haiku, sonnet, opus ou auto."
    if effort not in (None, ""):
        new_effort = normalize_effort(effort)
        if new_effort is None:
            return None, None, (f"Esforço inválido: {effort!r}. Use baixo, médio, alto, "
                                "extra alto, máximo ou automático.")
    if new_model is None and new_effort is None:
        return None, None, "Nada para mudar: diga o modelo e/ou o esforço."
    return new_model, new_effort, None


def servidor(conversa):
    """MCP server with the `ajuste` tool bound to a Conversa."""
    from claude_agent_sdk import create_sdk_mcp_server, tool

    @tool("ajuste", DESCRIPTION, SCHEMA)
    async def ajuste(argumentos):
        model, effort, error = apply_request(argumentos.get("model"), argumentos.get("effort"))
        if error:
            return {"content": [{"type": "text", "text": error}], "is_error": True}
        text = await conversa.definir_ajuste(model, effort)
        return {"content": [{"type": "text", "text": text}]}

    return create_sdk_mcp_server("ajuste", tools=[ajuste])
