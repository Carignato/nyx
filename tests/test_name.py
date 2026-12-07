"""Checks the configured form of address and that the name is always Nyx. Does not use the network or touch your
configuration."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ASSISTENTE = Path(__file__).resolve().parent.parent / "assistente"

# Runs in a new process for each configuration, because the modules read it on import.
CONFERIR = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
import config, conversation as c, nyx as o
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
            env={**os.environ, "NYX_CONFIG": str(arquivo), "PYTHONDONTWRITEBYTECODE": "1"})
        return json.loads(saida.stdout.decode().strip().splitlines()[-1])


# Even if the file asks for another name, the assistant is still Nyx.
for dados, despede in ((None, "Até mais senhor."),
                       ({"nome": "Sofia", "tratamento": "chefe", "variacoes": ["sofia"],
                         "chamados": ["sofia"]}, "Até mais chefe."),
                       ({"nome": "Jarbas", "tratamento": ""}, "Até mais.")):
    r = conferir(dados)
    nome = "Nyx"
    for chave in ("chamado", "despedida", "parar", "parar_vosk", "modo_jogo", "prontas"):
        assert r[chave], (nome, chave, r)
    assert not r["chamado_outro"]
    assert r["fala"] == "Sou assistente.", r["fala"]
    assert r["despede"] == despede and nome in r["identidade"], r
    print("ok", nome, "|", r["saudacao"], "|", r["despede"])

sys.path.insert(0, str(ASSISTENTE))
import configure  # noqa: E402

assert configure.validar_tratamento('a"; x') and not configure.validar_tratamento("")
print("tudo certo")
