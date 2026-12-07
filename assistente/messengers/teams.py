"""Microsoft Teams (web, v2).

WARNING: the selectors for the logged-in part (data-tid=...) were written without a logged-in account.
If something fails, use conector_snapshot("teams") and adjust the constants below.
Opening a chat by e-mail uses the official deep link /l/chat/0/0?users=<email>, the most stable path.
"""
from __future__ import annotations

import re
from urllib.parse import quote

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # Playwright is only loaded when a service is used
    from playwright.async_api import Page

from .base import Conector, ErroConector, escolher

HOSTS_LOGIN = ("login.microsoftonline.com", "login.live.com", "login.microsoft.com")
CHAT_APP_ID = "86fcd49b-61a2-4701-b771-54728cd291fb"  # id do app "Chat" na barra lateral
SEL_LOGADO = "[data-tid*='app-bar'], [data-tid='chat-pane-list'], [role='tree']"
SEL_BOTAO_CHAT = (
    f"[data-tid='app-bar-{CHAT_APP_ID}'], button[aria-label^='Chat'], button[aria-label^='Bate-papo']"
)
SEL_ITENS_CHAT = "[role='tree'] [role='treeitem']"
SEL_CAIXA_TEXTO = "[data-tid='ckeditor'][contenteditable='true'], div[role='textbox'][contenteditable='true']"
TXT_USAR_WEB = re.compile(r"web app|aplicativo web|app web|navegador", re.I)

_JS_ITENS = """(sel) => [...document.querySelectorAll(sel)]
  .map(e => e.innerText.split('\\n').map(s => s.trim()).filter(Boolean))"""

_JS_LER = """(lim) => {
  let its = [...document.querySelectorAll('[data-tid="chat-pane-item"]')];
  if (!its.length) its = [...document.querySelectorAll('[data-tid="chat-pane-message"]')];
  return its.slice(-lim).map(e => {
    const a = e.querySelector('[data-tid="message-author-name"]');
    const t = e.querySelector('time');
    const c = e.querySelector('[data-tid="chat-pane-message"]') || e;
    return {autor: a ? a.innerText.trim() : null,
            quando: t ? (t.getAttribute('datetime') || t.innerText) : null,
            texto: c.innerText.trim()};
  }).filter(m => m.texto);
}"""


class Teams(Conector):
    nome = "teams"
    url = "https://teams.microsoft.com/v2/"
    dominio = "teams.microsoft.com"

    async def estado(self, page: Page) -> str:
        if any(h in page.url for h in HOSTS_LOGIN):
            return "deslogado"
        if "teams.microsoft.com" in page.url and await page.locator(SEL_LOGADO).count():
            return "logado"
        return "carregando"

    async def _ir_para_chat(self, page: Page) -> None:
        botao = page.locator(SEL_BOTAO_CHAT).first
        if await botao.count():
            await botao.click()
            await page.wait_for_timeout(1500)
        await page.locator(SEL_ITENS_CHAT).first.wait_for(timeout=20_000)

    async def _abrir(self, page: Page, alvo: str) -> str:
        if "@" in alvo:
            await page.goto(f"https://teams.microsoft.com/l/chat/0/0?users={quote(alvo)}",
                            wait_until="domcontentloaded")
            usar_web = page.get_by_text(TXT_USAR_WEB).first
            try:
                await usar_web.wait_for(timeout=6000)
                await usar_web.click()
            except Exception:
                pass  # no intermediate screen
            await page.locator(SEL_CAIXA_TEXTO).last.wait_for(timeout=30_000)
            return alvo
        await self._ir_para_chat(page)
        itens = await page.evaluate(_JS_ITENS, SEL_ITENS_CHAT)
        nomes = [l[0] if l else "" for l in itens]
        escolhido = escolher(alvo, nomes)
        await page.locator(SEL_ITENS_CHAT).nth(nomes.index(escolhido)).click()
        await page.locator(SEL_CAIXA_TEXTO).last.wait_for(timeout=20_000)
        await page.wait_for_timeout(1500)
        return escolhido

    async def listar_conversas(self, limite: int = 20) -> list[dict]:
        async with self.lock:
            page = await self._exigir_login()
            await self._ir_para_chat(page)
            itens = await page.evaluate(_JS_ITENS, SEL_ITENS_CHAT)
            return [{"nome": l[0], "linhas": l} for l in itens if l][:limite]

    async def ler_conversa(self, nome_ou_email: str, limite: int = 20) -> dict:
        async with self.lock:
            page = await self._exigir_login()
            escolhido = await self._abrir(page, nome_ou_email)
            return {"conversa": escolhido, "mensagens": await page.evaluate(_JS_LER, limite)}

    async def enviar(self, nome_ou_email: str, texto: str) -> dict:
        if not texto.strip():
            raise ErroConector("Texto vazio.")
        async with self.lock:
            await self._esperar_intervalo_envio()
            page = await self._exigir_login()
            escolhido = await self._abrir(page, nome_ou_email)
            await self._digitar_e_enviar(page, SEL_CAIXA_TEXTO, texto)
            await page.wait_for_timeout(2500)
            ultimas = await page.evaluate(_JS_LER, 3)
            trecho = texto.strip().split("\n")[-1][:40]
            return {"enviado_para": escolhido, "confirmado": any(trecho in m["texto"] for m in ultimas)}
