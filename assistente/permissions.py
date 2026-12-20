"""What the assistant may do alone, what it must ask first and what it must never do.

The user edits this in the Painel (Permissões). Stored in %LOCALAPPDATA%/Nyx/permissions.json:
    {"regras": {"excluir": "confirmar", ...}, "proprias": [{"acao": "...", "fazer": "direto"}]}
Missing or unreadable file: the defaults below, which match the old fixed behavior.
"""
import json
import logging
import os
from pathlib import Path

ARQUIVO = Path(os.environ.get("NYX_PERMISSOES")
               or Path(os.environ["LOCALAPPDATA"]) / "Nyx" / "permissions.json")
# Requests for features the assistant lacks, written by it for the user to hand to Claude Code.
PEDIDOS = ARQUIVO.with_name("requests_for_claude.md")
LIBERAR, CONFIRMAR, BLOQUEAR = "liberar", "confirmar", "bloquear"
# (id used by conversation.py, title, description, default, choices allowed)
ITENS = (
    ("excluir", "Excluir ou desinstalar",
     "Apagar arquivos, pastas, programas, jogos ou dados.",
     CONFIRMAR, (LIBERAR, CONFIRMAR, BLOQUEAR)),
    ("mensagem", "Enviar mensagens",
     "WhatsApp, Teams e Facebook em seu nome. Ler é sempre livre.",
     CONFIRMAR, (LIBERAR, CONFIRMAR, BLOQUEAR)),
    ("email", "Enviar e-mails",
     "Mandar ou responder e-mails. Ler e procurar é sempre livre.",
     CONFIRMAR, (LIBERAR, CONFIRMAR, BLOQUEAR)),
    ("celular", "Ações sensíveis no celular",
     "Enviar, pagar ou instalar algo no Android.",
     CONFIRMAR, (LIBERAR, CONFIRMAR, BLOQUEAR)),
    ("casa", "Casa inteligente sensível",
     "Fechaduras, alarmes, portões e o que você marcou como sensível no Home Assistant.",
     CONFIRMAR, (LIBERAR, CONFIRMAR, BLOQUEAR)),
    ("conector", "Conectores extras marcados",
     "Conectores que você marcou com \"pedir confirmação\".",
     CONFIRMAR, (LIBERAR, CONFIRMAR, BLOQUEAR)),
    ("programa", "Mexer no programa da Nyx",
     "Editar os arquivos da própria Nyx (código, regras). Quando você pede, ela edita; "
     "em \"confirmar\" ela espera o seu \"confirmo\" antes de gravar.",
     CONFIRMAR, (LIBERAR, CONFIRMAR, BLOQUEAR)),
    ("tela", "Mexer na sua tela",
     "Digitar, clicar, abrir janelas ou trazer janelas para a frente enquanto você usa o PC. "
     "Por padrão a Nyx trabalha por baixo dos panos e avisa antes se só der pela tela.",
     CONFIRMAR, (LIBERAR, CONFIRMAR, BLOQUEAR)),
)
# Shown in the table but not editable: these never change.
FIXOS = (
    ("Arquivos com senha ou sessão", "Bloqueado", "Nunca lê nem altera, por segurança."),
    ("Todo o resto", "Liberado", "Abrir programas, pesquisar, navegar, jogos."),
)
# What the assistant does for a row of the user's own table: fixed choices, no free text.
FAZERES = {
    "confirmar": ("Pedir confirmação antes",
                  "pergunte em uma frase se pode fazer e só faça depois que ele disser que sim"),
    "direto": ("Fazer direto", "faça sem perguntar"),
    "avisar": ("Fazer e avisar", "faça e avise em uma frase curta"),
    "bloquear": ("Não fazer (bloqueado)", "não faça; diga em uma frase que está bloqueado"),
}
MAX_ACAO = 120
MAX_PROPRIAS = 30


def _ler():
    try:
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as erro:
        logging.warning("Permissões ilegíveis, usando as padrão: %r", erro)
        return {}


def regras():
    salvas = _ler().get("regras")
    salvas = salvas if isinstance(salvas, dict) else {}
    saida = {}
    for id_, _, _, padrao, aceitas in ITENS:
        valor = salvas.get(id_)
        saida[id_] = valor if valor in aceitas else padrao
    return saida


def proprias():
    """The user's own rows: [{"acao": text, "fazer": one of FAZERES}]. Free text is only the action."""
    lista = _ler().get("proprias")
    saida = []
    for item in lista if isinstance(lista, list) else []:
        if not isinstance(item, dict):
            continue
        acao = " ".join(str(item.get("acao", "")).split())[:MAX_ACAO]
        if acao and item.get("fazer") in FAZERES:
            saida.append({"acao": acao, "fazer": item["fazer"]})
    return saida[:MAX_PROPRIAS]


def decisao(motivo):
    """liberar / confirmar / bloquear for a reason found by motivo_confirmacao."""
    return regras().get(motivo, CONFIRMAR)


def para_a_conversa():
    """Block added to the assistant's instructions with the user's own rules."""
    linhas = []
    nomes = {LIBERAR: "pode fazer sem perguntar", BLOQUEAR: "nunca faça, diga que está bloqueado"}
    for id_, titulo, _, padrao, _ in ITENS:
        valor = regras()[id_]
        if valor != padrao and valor in nomes:
            linhas.append(f"- {titulo}: {nomes[valor]}.")
    regras_dele = proprias()
    if not linhas and not regras_dele:
        return ""
    partes = ["", "Regras do dono, valem acima das outras:", *linhas]
    for r in regras_dele:
        partes.append(f'- Quando ele pedir "{r["acao"]}": {FAZERES[r["fazer"]][1]}.')
    return chr(10).join(partes) + chr(10)


def listar():
    atuais = regras()
    return {"itens": [{"id": i, "titulo": t, "descricao": d, "valor": atuais[i],
                       "opcoes": list(a)} for i, t, d, _, a in ITENS],
            "fixos": [{"titulo": t, "valor": v, "descricao": d} for t, v, d in FIXOS],
            "proprias": proprias(),
            "fazeres": [{"id": k, "nome": v[0]} for k, v in FAZERES.items()],
            "arquivo": str(ARQUIVO)}


def _salvar(dados):
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    temporario = ARQUIVO.with_suffix(".tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    temporario.replace(ARQUIVO)


def gravar(regras_novas):
    validas = {}
    for id_, _, _, padrao, aceitas in ITENS:
        valor = (regras_novas or {}).get(id_, padrao)
        validas[id_] = valor if valor in aceitas else padrao
    _salvar({"regras": validas, "proprias": proprias()})


def gravar_proprias(lista):
    novas = []
    for item in lista if isinstance(lista, list) else []:
        if isinstance(item, dict):
            novas.append({"acao": item.get("acao", ""), "fazer": item.get("fazer")})
    _salvar({"regras": regras(), "proprias": novas})
    return proprias()
