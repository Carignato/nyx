"""Controls Steam through steam:// links and the list of games installed on disk.

Does not click the interface or use the account: only reads Steam's files and opens the links.
"""
import difflib
import os
import re
import unicodedata
import winreg
from pathlib import Path
from urllib.parse import quote_plus

# Packages that Steam installs by itself and are not games.
IGNORADOS = re.compile(r"(?i)redistributable|steam linux runtime|^proton|steamworks")
PAGINAS = {"biblioteca": "steam://open/games", "loja": "steam://store",
           "downloads": "steam://open/downloads", "amigos": "steam://open/friends",
           "configuracoes": "steam://open/settings", "inicio": "steam://open/main"}

DESCRICAO = """Controla a Steam. Ações:
listar: jogos instalados.
abrir: inicia o jogo (alvo = nome ou número).
detalhes: mostra o jogo na biblioteca. loja: página do jogo ou busca na loja.
instalar: abre a janela de instalação (alvo = número do jogo). desinstalar: alvo = jogo.
pagina: alvo = biblioteca, loja, downloads, amigos, configuracoes ou inicio.
fechar: encerra a Steam. Não use o terminal nem o navegador para a Steam."""

ESQUEMA = {
    "type": "object",
    "properties": {
        "acao": {"type": "string", "enum": ["listar", "abrir", "detalhes", "loja", "instalar",
                                            "desinstalar", "pagina", "fechar"]},
        "alvo": {"type": "string"},
    },
    "required": ["acao"],
}


def simplificar(texto):
    texto = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", texto))


def pasta_steam():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as chave:
        return Path(winreg.QueryValueEx(chave, "SteamPath")[0])


def campo(texto, nome):
    achado = re.search(rf'"{nome}"\s+"([^"]*)"', texto)
    return achado.group(1) if achado else ""


def jogos_instalados(raiz=None):
    """{name: number} of everything installed, across all libraries."""
    raiz = raiz or pasta_steam()
    pastas = {raiz}
    indice = raiz / "steamapps" / "libraryfolders.vdf"
    if indice.is_file():
        texto = indice.read_text(encoding="utf-8", errors="replace")
        pastas |= {Path(p.replace("\\\\", "\\"))
                   for p in re.findall(r'"path"\s+"([^"]+)"', texto)}
    jogos = {}
    for pasta in pastas:
        for manifesto in (pasta / "steamapps").glob("appmanifest_*.acf"):
            texto = manifesto.read_text(encoding="utf-8", errors="replace")
            nome, numero = campo(texto, "name"), campo(texto, "appid")
            if nome and numero and not IGNORADOS.search(nome):
                jogos[nome] = numero
    return jogos


def achar(alvo, jogos):
    """Returns the games that match the spoken name (a single one when there is certainty)."""
    if alvo.isdigit() and alvo in jogos.values():
        return [(n, i) for n, i in jogos.items() if i == alvo]
    pedido = simplificar(alvo)
    if not pedido:
        return []
    nomes = {simplificar(n): n for n in jogos}
    if pedido in nomes:
        escolhidos = [pedido]
    else:
        escolhidos = [s for s in nomes if f" {pedido} " in f" {s} "]
        # With no identical passage, accepts similar names (transcription errors).
        escolhidos = escolhidos or difflib.get_close_matches(pedido, nomes, n=3, cutoff=0.6)
    return [(nomes[s], jogos[nomes[s]]) for s in escolhidos]


def executar(acao, alvo="", abrir=os.startfile, jogos=None):
    if acao == "pagina":
        link = PAGINAS.get(simplificar(alvo))
        if not link:
            return f"Páginas: {', '.join(PAGINAS)}"
        abrir(link)
        return "Feito."
    if acao == "fechar":
        abrir("steam://exit")
        return "Feito."
    jogos = jogos_instalados() if jogos is None else jogos
    if acao == "listar":
        return f"{len(jogos)} instalados: " + "; ".join(sorted(jogos))
    if acao == "instalar":
        if not alvo.isdigit():
            return "Para instalar informe o número do jogo na loja."
        abrir(f"steam://install/{alvo}")
        return "Janela de instalação aberta; o usuário confirma nela."
    achados = achar(alvo, jogos)
    if acao == "loja" and len(achados) != 1:
        abrir(f"steam://openurl/https://store.steampowered.com/search/?term={quote_plus(alvo)}")
        return "Feito."
    if not achados:
        return f"Não instalado. Instalados: {'; '.join(sorted(jogos))}"
    if len(achados) > 1:
        return "Vários combinam, pergunte qual: " + "; ".join(n for n, _ in achados)
    nome, numero = achados[0]
    abrir({"abrir": f"steam://rungameid/{numero}",
           "detalhes": f"steam://nav/games/details/{numero}",
           "loja": f"steam://store/{numero}",
           "desinstalar": f"steam://uninstall/{numero}"}[acao])
    return f"Feito: {nome}."


def servidor():
    from claude_agent_sdk import create_sdk_mcp_server, tool

    @tool("steam", DESCRICAO, ESQUEMA)
    async def steam(argumentos):
        try:
            saida = executar(argumentos["acao"], str(argumentos.get("alvo", "")))
            return {"content": [{"type": "text", "text": saida}]}
        except Exception as erro:
            return {"content": [{"type": "text", "text": f"Falhou: {erro}"}], "is_error": True}

    return create_sdk_mcp_server("steam", tools=[steam])
