"""Offline checks of the conversation instructions (persona/*.md + voice_rules.md).

No network and no tokens: builds the system prompt and checks what the program depends on.

    assistente\\venv\\Scripts\\python.exe tests\\test_persona.py
"""
import os
import re
import sys
import tempfile
from pathlib import Path

PASTA = Path(__file__).resolve().parent.parent / "assistente"
sys.path.insert(0, str(PASTA))
os.environ.setdefault("NYX_PERMISSOES", str(Path(tempfile.gettempdir()) / "nyx-test-perm.json"))

import conversation as c  # noqa: E402
import english  # noqa: E402

erros = []


def confere(nome, ok):
    print("ok   " if ok else "FALHA", nome)
    if not ok:
        erros.append(nome)


regras = c.regras_da_conversa()
confere("todos os arquivos de persona existem",
        all((PASTA / "persona" / f"{n}.md").exists() for n in c.PERSONA))
confere("nenhum marcador {...} sobrando", not re.search(r"\{[A-Z_]+\}", regras))
confere("personalidade vem antes da execução",
        regras.index("## Quem você é") < regras.index("## Execução e ferramentas"))
confere("pergunta de anotar pedido continua igual",
        "Quer que eu anote o pedido?" in regras and "Want me to write down the request?" in regras)
confere("IGNORAR continua", "exatamente IGNORAR" in regras)
confere("sem o antigo 'Pronto.' fixo", 'responda exatamente "Pronto."' not in regras)
confere("sem o limite antigo de duas frases", "Nunca passe de duas frases" not in regras)
# The confirmations offered by speech_style.md must be cached, or they cost synthesis time.
estilo = (PASTA / "persona" / "speech_style.md").read_text(encoding="utf-8")
for frase in (*c.FEITO, *english.DONE):
    confere(f"confirmação citada nas regras: {frase}", f'"{frase}"' in estilo)
prontas = {c.normalizar(f) for f in (*c.FRASES_PRONTAS, *english.ready_phrases())}
for frase in (*c.FEITO, *c.UM_MOMENTO, *english.DONE, *english.ON_IT):
    confere(f"frase com áudio pronto: {frase}", c.normalizar(frase) in prontas)

# Model level: opinions and planning go to Sonnet and the discussion stays there.
for fala, esperado in [("Nyx, o que você acha de colocar Kubernetes no meu servidor?", "DISCUSSAO"),
                       ("estou pensando em trocar o banco por SQLite", "DISCUSSAO"),
                       ("vale a pena comprar um SSD novo?", "DISCUSSAO"),
                       ("vou reescrever a carinha em Electron", "DISCUSSAO"),
                       ("abre o bloco de notas", "RAPIDO"),
                       ("corrige o bug do script", "DIFICIL"),
                       ("me conta uma curiosidade", "NORMAL")]:
    confere(f"nível de '{fala}' = {esperado}", c.escolher_nivel(fala, "NORMAL") == esperado)
confere("discussão continua sem palavra-chave",
        c.escolher_nivel("mas aí o banco fica onde?", "DISCUSSAO") == "DISCUSSAO")
confere("ação curta sai da discussão", c.escolher_nivel("fecha o Chrome", "DISCUSSAO") == "RAPIDO")
confere("modelo da discussão", c.NIVEIS["DISCUSSAO"] == ("sonnet", "medium"))

# Varied phrases never repeat back to back.
conv = c.Conversa.__new__(c.Conversa)
conv.ultima_variada = None
seguidas = [conv.variar(c.FEITO) for _ in range(50)]
confere("variar não repete seguido", all(a != b for a, b in zip(seguidas, seguidas[1:])))
confere("variar usa mais de uma frase", len(set(seguidas)) > 1)

# The thread summary goes into the new session once.
conv.fio, conv.trechos = "Assunto: servidor doméstico.", c.deque(maxlen=40)
primeiro, segundo = conv.passar_fio(), conv.passar_fio()
confere("resumo entra uma vez", "servidor doméstico" in primeiro and segundo == "")
confere("resumo segue para o próximo resumo", "servidor doméstico" in conv.trechos[0])

# Her own instructions are protected like the rest of the program.
confere("persona protegida no terminal",
        c.motivo_confirmacao("mcp__ps__powershell",
                             {"command": f"Set-Content '{PASTA}\\persona\\personality.md' x"})
        == "programa")
confere("persona protegida no Write",
        c.motivo_confirmacao("Write", {"file_path": str(PASTA / "persona" / "personality.md"),
                                       "content": "x"}) == "programa")

print("TUDO OK" if not erros else f"{len(erros)} falha(s): {erros}")
sys.exit(1 if erros else 0)
