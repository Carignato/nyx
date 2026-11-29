"""Controle pronto do Chrome, para o Claude não escrever um script a cada comando.

Usa um perfil separado em %LOCALAPPDATA%\\OlaClaude. A porta de controle só aceita
conexões deste computador. O Playwright só é carregado quando o navegador é usado.
"""
import asyncio
import os
import re
import subprocess
import textwrap
from pathlib import Path

PORTA = 9333
PERFIL = Path(os.environ["LOCALAPPDATA"]) / "OlaClaude" / "perfil-chrome"

DESCRICAO = """Controla o Chrome do usuário (perfil do assistente). Ações:
abrir: alvo = endereço; nova_aba = true só se o usuário pedir outra aba.
clicar: alvo = texto visível do botão ou link, ou um seletor CSS começando com "css=".
escrever: texto no campo alvo (opcional; sem alvo usa o campo em foco); enter = true envia.
tecla: alvo = tecla (no YouTube, "k" pausa e continua, "f" tela cheia).
ver: mostra endereço, título, itens clicáveis e o texto da aba atual.
abas: lista as abas. trocar: alvo = número da aba. fechar: alvo = número (vazio = atual).
Pesquisa no YouTube: abrir https://www.youtube.com/results?search_query=termos
Primeiro vídeo da lista: clicar css=ytd-video-renderer #video-title >> nth=0
script: Playwright completo, quando as ações acima não bastam. texto = corpo de uma
função async em Python, já com pagina, contexto, chrome, asyncio e re; use await e
return para devolver um resultado curto. alvo = o que o script faz, em português."""

ESQUEMA = {
    "type": "object",
    "properties": {
        "acao": {"type": "string", "enum": ["abrir", "clicar", "escrever", "tecla", "ver",
                                            "abas", "trocar", "fechar", "script"]},
        "alvo": {"type": "string"}, "texto": {"type": "string"},
        "enter": {"type": "boolean"}, "nova_aba": {"type": "boolean"},
    },
    "required": ["acao"],
}


def achar_chrome():
    for base in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        caminho = Path(os.environ.get(base, "")) / "Google/Chrome/Application/chrome.exe"
        if caminho.is_file():
            return caminho
    raise RuntimeError("Chrome não encontrado")


class Navegador:
    def __init__(self, porta=PORTA, perfil=PERFIL, extras=()):
        self.porta, self.perfil, self.extras = porta, perfil, list(extras)
        self.motor = self.chrome = self.atual = self.tarefa = None

    async def _conectar(self):
        if self.chrome and self.chrome.is_connected():
            return
        from playwright.async_api import async_playwright
        self.motor = self.motor or await async_playwright().start()
        endereco = f"http://127.0.0.1:{self.porta}"
        try:
            self.chrome = await self.motor.chromium.connect_over_cdp(endereco, timeout=1500)
            return
        except Exception:
            pass
        # Abre solto: o Chrome continua aberto depois que a conversa termina.
        subprocess.Popen([str(achar_chrome()), f"--remote-debugging-port={self.porta}",
                          f"--user-data-dir={self.perfil}", "--no-first-run",
                          "--no-default-browser-check", *self.extras, "about:blank"],
                         creationflags=subprocess.DETACHED_PROCESS)
        for _ in range(40):
            await asyncio.sleep(0.25)
            try:
                self.chrome = await self.motor.chromium.connect_over_cdp(endereco, timeout=1500)
                return
            except Exception as erro:
                ultimo = erro
        raise RuntimeError(f"Não consegui controlar o Chrome: {ultimo}")

    async def _pagina(self):
        await self._conectar()
        contexto = self.chrome.contexts[0]
        if not contexto.pages:
            return await contexto.new_page()
        visiveis = []
        for pagina in contexto.pages:
            try:
                if await pagina.evaluate("document.visibilityState") == "visible":
                    visiveis.append(pagina)
            except Exception:
                pass
        if self.atual in visiveis:
            return self.atual
        return (visiveis or contexto.pages)[-1]

    async def executar(self, acao, alvo="", texto="", enter=False, nova_aba=False):
        pagina = await self._pagina()
        abas = self.chrome.contexts[0].pages
        if acao == "abrir":
            if nova_aba:
                pagina = await self.chrome.contexts[0].new_page()
            if "://" not in alvo and not alvo.startswith("about:"):
                alvo = "https://" + alvo
            await pagina.goto(alvo, wait_until="commit", timeout=15000)
        elif acao == "clicar":
            if alvo.startswith("css="):
                item = pagina.locator(alvo).first
            else:
                item = (pagina.get_by_role("button", name=alvo)
                        .or_(pagina.get_by_role("link", name=alvo))
                        .or_(pagina.get_by_text(alvo))).filter(visible=True).first
            await item.click(timeout=7000)
        elif acao == "escrever":
            if alvo:
                campo = (pagina.locator(alvo) if alvo.startswith("css=")
                         else pagina.get_by_placeholder(alvo).or_(pagina.get_by_label(alvo)))
                await campo.first.fill(texto, timeout=4000)
            else:
                await pagina.keyboard.type(texto)
            if enter:
                await pagina.keyboard.press("Enter")
        elif acao == "tecla":
            await pagina.keyboard.press(alvo)
        elif acao == "ver":
            await pagina.wait_for_load_state("domcontentloaded", timeout=10000)
            itens = await pagina.evaluate("""() => [...new Set([...document.querySelectorAll(
                'a,button,input,[role=button]')].filter(e => e.getClientRects().length)
                .map(e => (e.innerText || e.getAttribute('aria-label') || e.placeholder || '')
                .trim().slice(0, 80)).filter(Boolean))].slice(0, 50)""")
            corpo = await pagina.inner_text("body", timeout=4000)
            return (f"{pagina.url}\n{await pagina.title()}\nClicáveis: {itens}\n"
                    f"Texto: {corpo[:1500]}")
        elif acao == "script":
            ambiente = {"asyncio": asyncio, "re": re}
            exec("async def roteiro(pagina, contexto, chrome):\n"
                 + textwrap.indent(texto, "    "), ambiente)
            self.atual = pagina
            saida = await asyncio.wait_for(
                ambiente["roteiro"](pagina, self.chrome.contexts[0], self.chrome), 60)
            return "Feito." if saida is None else str(saida)[:3000]
        elif acao == "abas":
            return "\n".join([f"{n}: {await p.title()} {p.url}" for n, p in enumerate(abas, 1)])
        elif acao in ("trocar", "fechar"):
            if alvo:
                pagina = abas[int(alvo) - 1]
            if acao == "fechar":
                await pagina.close()
                self.atual = None
                return "Aba fechada."
            await pagina.bring_to_front()
        self.atual = pagina
        return f"Feito. Aba atual: {await pagina.title()}"

    def parar(self):
        """Abandona a ação em andamento (ordem de parar do usuário)."""
        if self.tarefa:
            self.tarefa.cancel()

    def servidor(self):
        """Ferramenta 'navegador' para o Claude, rodando dentro deste processo."""
        from claude_agent_sdk import create_sdk_mcp_server, tool

        @tool("navegador", DESCRICAO, ESQUEMA)
        async def navegador(argumentos):
            self.tarefa = asyncio.ensure_future(self.executar(**argumentos))
            try:
                await asyncio.wait([self.tarefa])
                if self.tarefa.cancelled():
                    return {"content": [{"type": "text", "text": "O usuário mandou parar."}],
                            "is_error": True}
                saida = self.tarefa.result()
                return {"content": [{"type": "text", "text": saida}]}
            except Exception as erro:
                return {"content": [{"type": "text", "text": f"Falhou: {erro}"[:600]}],
                        "is_error": True}

        return create_sdk_mcp_server("nav", tools=[navegador])
