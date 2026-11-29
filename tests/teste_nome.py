"""Confere o nome e o tratamento configurados. Não usa a rede nem mexe na sua configuração."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ASSISTENTE = Path(__file__).resolve().parent.parent / "assistente"

# Roda num processo novo para cada configuração, porque os módulos a leem ao importar.
CONFERIR = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
import config, conversa as c, ola_claude as o
nome = config.CHAMADOS[0]
simples = config.sem_acento(config.NOME)
print(json.dumps({
    "chamado": bool(o.GATILHO.search(f"olá {nome}")),
    "chamado_outro": bool(o.GATILHO.search("olá carlos")),
    "despedida": f"tchau {simples}" in c.DESPEDIDAS,
    "parar": c.e_ordem_de_parar(f"pare {simples}"),
    "parar_vosk": bool(c.PARAR.search(f"pare {nome}")),
    "modo_jogo": c.pede_modo_jogo(f"{simples} ativa o modo jogo"),
    "fala": c.limpar_para_voz(f"Sou {config.NOME}."),
    "identidade": config.identidade(),
    "despede": c.DESPEDIDA,
    "saudacao": config.saudacao(),
    "prontas": all(c.Voz._pronta(None, f) for f in c.FRASES_PRONTAS),
}))
'''


def conferir(dados):
    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "config.json"
        if dados:
            arquivo.write_text(json.dumps(dados), encoding="utf-8")
        saida = subprocess.run(
            [sys.executable, "-c", CONFERIR, str(ASSISTENTE)], check=True, capture_output=True,
            env={**os.environ, "OLA_CONFIG": str(arquivo), "PYTHONDONTWRITEBYTECODE": "1"})
        return json.loads(saida.stdout.decode().strip().splitlines()[-1])


for dados, despede in ((None, "Até mais senhor."),
                       ({"nome": "Sofia", "tratamento": "chefe", "variacoes": []},
                        "Até mais chefe."),
                       ({"nome": "Jarbas", "tratamento": "", "variacoes": []}, "Até mais.")):
    r = conferir(dados)
    nome = (dados or {"nome": "Claude"})["nome"]
    for chave in ("chamado", "despedida", "parar", "parar_vosk", "modo_jogo", "prontas"):
        assert r[chave], (nome, chave, r)
    assert not r["chamado_outro"]
    assert r["fala"] == "Sou assistente.", r["fala"]
    assert r["despede"] == despede and nome in r["identidade"], r
    print("ok", nome, "|", r["saudacao"], "|", r["despede"])

sys.path.insert(0, str(ASSISTENTE))
import configurar  # noqa: E402

assert configurar.validar_nome("Pare") and configurar.validar_nome("R2")
assert not configurar.validar_nome("Sexta Feira")
assert configurar.validar_tratamento('a"; x') and not configurar.validar_tratamento("")
print("tudo certo")
