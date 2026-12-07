"""Common base of the messengers: login state, interactive login, snapshot and send limit."""
from __future__ import annotations

import asyncio
import time
import unicodedata

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # Playwright is only loaded when a service is used
    from playwright.async_api import Page

from .errors import ErroConector, PerfilEmUso  # noqa: F401  (re-exported)
from .browser import Navegador, pasta_dados


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().casefold().strip()


def escolher(alvo: str, opcoes: list[str], tipo: str = "conversa") -> str:
    """Picks the option by name: exact (no accent/case) > single partial match > error listing candidates."""
    unicas = list(dict.fromkeys(o for o in opcoes if o))
    a = _norm(alvo)
    exatos = [o for o in unicas if _norm(o) == a]
    if exatos:
        return exatos[0]
    parciais = [o for o in unicas if a in _norm(o)]
    if len(parciais) == 1:
        return parciais[0]
    if not parciais:
        raise ErroConector(f"Nenhuma {tipo} encontrada para '{alvo}'.")
    raise ErroConector(f"Mais de uma {tipo} para '{alvo}': {parciais[:10]}. Seja mais específico.")


class Conector:
    nome = ""
    url = ""
    dominio = ""
    intervalo_envio = 4.0  # minimum seconds between sends, so it does not look like a robot

    def __init__(self, nav: Navegador) -> None:
        self.nav = nav
        self.lock = asyncio.Lock()
        self._ultimo_envio = 0.0

    # --- to implement in each service ---------------------------------------------
    async def estado(self, page: Page) -> str:
        """Returns 'logado', 'deslogado', 'carregando' or another service-specific state."""
        raise NotImplementedError

    # --- comum ---------------------------------------------------------------------
    @property
    def marca(self):
        """File that says "this service was connected". Only a successful login creates it."""
        return pasta_dados() / "profiles" / f"{self.nome}.connected"

    def _registrar(self, est: str) -> None:
        if est == "logado":
            self.marca.parent.mkdir(parents=True, exist_ok=True)
            self.marca.touch()
        elif est == "deslogado":
            self.marca.unlink(missing_ok=True)

    async def _pagina(self, headless: bool | None = None) -> Page:
        return await self.nav.pagina(self.nome, self.url, self.dominio, headless)

    async def _aguardar_estado(self, page: Page, timeout: float = 45) -> str:
        fim = time.monotonic() + timeout
        est = "carregando"
        while time.monotonic() < fim:
            est = await self.estado(page)
            if est != "carregando":
                return est
            await page.wait_for_timeout(1000)
        return est

    async def _exigir_login(self) -> Page:
        page = await self._pagina()
        est = await self._aguardar_estado(page)
        self._registrar(est)
        if est != "logado":
            raise ErroConector(
                f"O {self.nome} não está conectado neste computador (estado: {est}). "
                "Conecte pelo Painel do Nyx (menu Iniciar > Conectar mensagens)."
            )
        return page

    async def _esperar_intervalo_envio(self) -> None:
        falta = self.intervalo_envio - (time.monotonic() - self._ultimo_envio)
        if falta > 0:
            await asyncio.sleep(falta)
        self._ultimo_envio = time.monotonic()

    async def status(self) -> dict:
        async with self.lock:
            page = await self._pagina()
            est = await self._aguardar_estado(page)
            self._registrar(est)
            return {"servico": self.nome, "estado": est, "url": page.url}

    async def login_interativo(self, timeout: float = 300) -> dict:
        """Opens a visible window for the user to log in (QR code, password, 2FA) and waits."""
        async with self.lock:
            page = await self._pagina(headless=False)
            await page.bring_to_front()
            est = await self._aguardar_estado(page, timeout=20)
            if est != "logado":
                fim = time.monotonic() + timeout
                while time.monotonic() < fim:
                    if page.is_closed():
                        raise ErroConector("A janela foi fechada antes de terminar o login.")
                    est = await self.estado(page)
                    if est == "logado":
                        break
                    await page.wait_for_timeout(2000)
            if est == "logado":
                await page.wait_for_timeout(5000)  # lets the site save the session in the profile
            self._registrar(est)
            await self.nav.fechar(self.nome)  # the next call reopens in headless
            return {"servico": self.nome, "estado": est}

    async def snapshot(self, max_chars: int = 12000) -> str:
        """Accessibility tree of the current page (text). Used to read the screen and adjust selectors."""
        async with self.lock:
            page = await self._pagina()
            txt = await page.locator("body").aria_snapshot()
            return f"url: {page.url}\n{txt[:max_chars]}"

    async def screenshot(self) -> bytes:
        async with self.lock:
            page = await self._pagina()
            return await page.screenshot(type="png")

    async def _digitar_e_enviar(self, page: Page, caixa_sel: str, texto: str) -> None:
        caixa = page.locator(caixa_sel).last
        await caixa.wait_for(state="visible", timeout=15_000)
        await caixa.click()
        for i, linha in enumerate(texto.split("\n")):
            if i:
                await page.keyboard.press("Shift+Enter")  # line break without sending
            if linha:
                await page.keyboard.insert_text(linha)
        await page.keyboard.press("Enter")
