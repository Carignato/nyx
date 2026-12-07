"""Facebook Messenger (www.facebook.com/messages).

WARNING: the selectors for the logged-in part were written without a logged-in account.
If something fails, use conector_snapshot("facebook") and adjust the constants below.
End-to-end encrypted conversations may ask for the Messenger PIN on the profile's first
access: do that during the interactive login.
"""
from __future__ import annotations

import re

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # Playwright is only loaded when a service is used
    from playwright.async_api import Page

from .base import Conector, ErroConector, escolher

SEL_DESLOGADO = "input[name='email'], input[name='pass']"
SEL_LINKS_CONVERSA = "a[href*='/messages/'][href*='/t/']"
SEL_CAIXA_TEXTO = "[role='main'] div[role='textbox'][contenteditable='true']"
SEL_PIN = "input[autocomplete='one-time-code'], input[inputmode='numeric']"
TXT_PIN = re.compile(r"\bPIN\b", re.I)

_JS_LISTAR = """([sel, lim]) => {
  const vistos = new Set(), out = [];
  for (const a of document.querySelectorAll(sel)) {
    const h = a.getAttribute('href');
    if (vistos.has(h)) continue;
    vistos.add(h);
    const l = a.innerText.split('\\n').map(s => s.trim()).filter(Boolean);
    if (!l.length) continue;
    out.push({nome: l[0], linhas: l, link: h});
    if (out.length >= lim) break;
  }
  return out;
}"""

_JS_LER = """(lim) => [...document.querySelectorAll('[role="main"] [role="row"]')]
  .map(r => r.innerText.trim()).filter(Boolean).slice(-lim)"""


class Facebook(Conector):
    nome = "facebook"
    url = "https://www.facebook.com/messages/t/"
    dominio = "facebook.com"

    async def estado(self, page: Page) -> str:
        if "/login" in page.url or "/checkpoint" in page.url or await page.locator(SEL_DESLOGADO).count():
            return "deslogado"
        if await page.locator(SEL_PIN).count() and await page.get_by_text(TXT_PIN).count():
            return "precisa_pin"
        if await page.locator(SEL_LINKS_CONVERSA).count() or await page.locator(SEL_CAIXA_TEXTO).count():
            return "logado"
        return "carregando"

    async def _abrir(self, page: Page, nome: str) -> str:
        if "/messages/" not in page.url:
            await page.goto(self.url, wait_until="domcontentloaded")
        await page.locator(SEL_LINKS_CONVERSA).first.wait_for(timeout=20_000)
        conversas = await page.evaluate(_JS_LISTAR, [SEL_LINKS_CONVERSA, 200])
        escolhido = escolher(nome, [c["nome"] for c in conversas])
        link = next(c["link"] for c in conversas if c["nome"] == escolhido)
        if link.startswith("/"):
            link = "https://www.facebook.com" + link
        await page.goto(link, wait_until="domcontentloaded")
        await page.locator(SEL_CAIXA_TEXTO).last.wait_for(timeout=20_000)
        await page.wait_for_timeout(1500)
        return escolhido

    async def listar_conversas(self, limite: int = 20) -> list[dict]:
        async with self.lock:
            page = await self._exigir_login()
            await page.locator(SEL_LINKS_CONVERSA).first.wait_for(timeout=20_000)
            return await page.evaluate(_JS_LISTAR, [SEL_LINKS_CONVERSA, limite])

    async def ler_conversa(self, nome: str, limite: int = 20) -> dict:
        async with self.lock:
            page = await self._exigir_login()
            escolhido = await self._abrir(page, nome)
            return {"conversa": escolhido, "mensagens": await page.evaluate(_JS_LER, limite),
                    "obs": "o Messenger não marca na página quem enviou cada linha de forma estável"}

    async def enviar(self, nome: str, texto: str) -> dict:
        if not texto.strip():
            raise ErroConector("Texto vazio.")
        async with self.lock:
            await self._esperar_intervalo_envio()
            page = await self._exigir_login()
            escolhido = await self._abrir(page, nome)
            await self._digitar_e_enviar(page, SEL_CAIXA_TEXTO, texto)
            await page.wait_for_timeout(2500)
            ultimas = await page.evaluate(_JS_LER, 3)
            trecho = texto.strip().split("\n")[-1][:40]
            return {"enviado_para": escolhido, "confirmado": any(trecho in m for m in ultimas)}
