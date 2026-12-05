"""Checks the messages (WhatsApp, Teams, Facebook). Spends no tokens and sends nothing.

Without a login, tests the rules. With WhatsApp connected and NYX_TESTE_CONTATO set, it also
reads the latest messages of that conversation (read only). Do not be in a conversation with Nyx.
"""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

ASSISTENTE = Path(__file__).resolve().parent.parent / "assistente"
sys.path.insert(0, str(ASSISTENTE))
REAL = os.environ.get("NYX_MENSAGEIROS")          # real folder, only for the live test
os.environ["NYX_MENSAGEIROS"] = tempfile.mkdtemp()

from mensageiros import ErroConector, PerfilEmUso, pasta_dados  # noqa: E402
from mensageiros.base import escolher  # noqa: E402
from mensageiros.trava import TravaPerfil  # noqa: E402
import mensagens  # noqa: E402


async def principal():
    # Contact choice: exact, single partial, ambiguous, nonexistent.
    assert escolher("joao", ["João Silva", "Maria"]) == "João Silva"
    assert escolher("maria", ["Maria", "Maria Clara"]) == "Maria"
    for alvo in ("mar", "xyz"):
        try:
            escolher(alvo, ["Maria", "Maria Clara", "Marcos"])
            raise AssertionError(alvo)
        except ErroConector:
            pass

    # Tool names and confirmation phrase.
    assert mensagens.servico_da_ferramenta("mcp__mensagens__whatsapp") == "whatsapp"
    assert mensagens.servico_da_ferramenta("mcp__outro__whatsapp") is None
    frase = mensagens.descrever_envio("mcp__mensagens__whatsapp",
                                      {"contato": "Ana", "texto": "oi " * 200})
    assert frase.startswith("mandar no WhatsApp para Ana: oi") and len(frase) < 260, frase

    # Only connected services are added (mark written by the login).
    m = mensagens.Mensagens()
    assert m.conectados() == [] and m.servidor() is None
    perfis = pasta_dados() / "perfis"
    perfis.mkdir(parents=True)
    (perfis / "teams").mkdir()                       # login that did not finish: does not count
    (perfis / "whatsapp.conectado").touch()
    assert m.conectados() == ["whatsapp"]
    assert [f.name for f in m.ferramentas()] == ["whatsapp"]
    assert m.servidor()["name"] == "mensagens"

    # Two sessions on the same profile: the second is refused.
    a = TravaPerfil(perfis / "whatsapp.lock", "whatsapp")
    a.adquirir()
    try:
        TravaPerfil(perfis / "whatsapp.lock", "whatsapp").adquirir()
        raise AssertionError("trava dupla")
    except PerfilEmUso:
        pass
    a.soltar()
    TravaPerfil(perfis / "whatsapp.lock", "whatsapp").adquirir()
    print("regras dos mensageiros certas")

    # Sending without confirmation must never sound like success (Claude would say "enviei").
    class Falso:
        def __init__(self, confirmado):
            self.confirmado = confirmado

        async def enviar(self, contato, texto):
            return {"enviado_para": contato, "confirmado": self.confirmado}

    m = mensagens.Mensagens()
    m._garantir = lambda: None
    m.mensageiros = {"whatsapp": Falso(True)}
    assert (await m.executar("whatsapp", "enviar", "Ana", "oi")).startswith("Enviado para Ana")
    m.mensageiros = {"whatsapp": Falso(False)}
    try:
        await m.executar("whatsapp", "enviar", "Ana", "oi")
        raise AssertionError("envio sem confirmação foi tratado como sucesso")
    except ErroConector as erro:
        assert "NÃO CONFIRMEI" in str(erro) and "Não diga que enviou" in str(erro)
    print("envio sem confirmação vira erro")

    if sys.platform == "win32":
        import conversa as c
        assert c.atividade_de("mcp__mensagens__whatsapp", {"acao": "ler"}) == "lendo as mensagens"
        conversa = c.Conversa(None, None, None, c.Interruptor())
        ditas = []
        conversa.voz = type("Voz", (), {"falar": lambda s, t: ditas.append(t),
                                        "terminar": lambda s: asyncio.sleep(0)})()
        conversa.ouvir_confirmacao = lambda: asyncio.sleep(0, "não")
        ler = await conversa.autorizar({"tool_name": "mcp__mensagens__whatsapp",
                                        "tool_input": {"acao": "ler", "contato": "Ana"}}, None, None)
        assert ler["hookSpecificOutput"]["permissionDecision"] == "allow", ler
        enviar = await conversa.autorizar(
            {"tool_name": "mcp__mensagens__whatsapp",
             "tool_input": {"acao": "enviar", "contato": "Ana", "texto": "chego às 8"}}, None, None)
        assert enviar["hookSpecificOutput"]["permissionDecision"] == "deny", enviar
        assert "Ana" in ditas[0] and "chego às 8" in ditas[0], ditas
        print("confirmação por voz certa |", ditas[0])
        conversa.terminal.fechar()

    contato = os.environ.get("NYX_TESTE_CONTATO")
    if not (REAL and contato):
        print("Sem NYX_MENSAGEIROS e NYX_TESTE_CONTATO: não testei o WhatsApp de verdade.")
        return
    os.environ["NYX_MENSAGEIROS"] = REAL
    real = mensagens.Mensagens()
    try:
        await real.aquecer()
        texto = await real.executar("whatsapp", "ler", contato=contato, limite=3)
        assert texto.startswith("Conversa: "), texto
        print("WhatsApp lido:", texto.splitlines()[0])
        ferramenta = real.ferramentas()[0]
        r = await ferramenta.handler({"acao": "conversas", "limite": 3})
        assert not r.get("is_error"), r
        print("ferramenta conversas:", len(r["content"][0]["text"].splitlines()), "linhas")
    finally:
        await real.fechar()
    print("tudo certo")


asyncio.run(principal())
