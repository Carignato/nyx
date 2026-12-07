"""Tests the password with a temporary file and a fake microphone. Spends no tokens."""
import asyncio
import io
import logging
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))

import conversation as c  # noqa: E402
import password  # noqa: E402

FALSA = "abacaxi de teste"
registro = io.StringIO()
logging.basicConfig(stream=registro, level=logging.INFO)
c.winsound.Beep = lambda *a: None


def conversa_falsa(falas_do_usuario):
    ditas = []
    fila = list(falas_do_usuario)
    voz = type("Voz", (), {"falar": lambda s, t: ditas.append(t),
                           "terminar": lambda s: asyncio.sleep(0)})()
    mic = type("Mic", (), {"gravar": lambda s, espera: fila.pop(0) if fila else None})()
    ouvido = type("T", (), {"texto": lambda s, pcm: pcm,
                           "pronto": type("Ready", (), {"wait": lambda s: True})()})()
    return c.Conversa(voz, mic, ouvido, None), ditas


async def principal():
    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "password.json"
        originais = password.configurada, password.confere
        assert not password.configurada(arquivo)
        password.gravar(FALSA, arquivo)
        assert password.confere("Abacaxi, de TESTE.", arquivo)
        assert not password.confere("abacaxi", arquivo)
        assert "abacaxi" not in arquivo.read_text()
        password.configurada = lambda: True
        password.confere = lambda t: originais[1](t, arquivo)
        for nome, falas, esperado in (("certa", [FALSA], True),
                                      ("na terceira", ["x", "y", FALSA], True),
                                      ("três erros", ["x", "y", "z", FALSA], False),
                                      ("silêncio", [], False)):
            conversa, ditas = conversa_falsa(falas)
            veio = await conversa.pedir_senha()
            print(nome, "->", veio, ditas)
            assert veio is esperado
        password.confere = originais[1]
        arquivo.write_text("quebrado")
        assert not password.confere(FALSA, arquivo)
        password.configurada = lambda: False
        assert await conversa_falsa([])[0].pedir_senha()
        password.configurada, password.confere = originais
    assert "abacaxi" not in registro.getvalue()
    assert c.motivo_confirmacao("mcp__ps__powershell",
                                {"command": "Set-Content password.py x"}) == "programa"
    conversa = c.Conversa(None, None, None, c.Interruptor())
    resposta = await conversa.autorizar(
        {"tool_name": "Read", "tool_input": {"file_path": str(password.ARQUIVO)}}, None, None)
    assert resposta["hookSpecificOutput"]["permissionDecision"] == "deny"
    print("tudo certo | senha cadastrada hoje:", originais[0]())


asyncio.run(principal())
