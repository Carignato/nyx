"""Chrome headless (Playwright) com um perfil persistente por serviço de mensagens.

Separado do perfil do navegador do Nyx (perfil-chrome): o WhatsApp, o Teams e o Facebook
rodam sem janela e não disputam abas com a ferramenta navegador.
O perfil (cookies, IndexedDB, sessão do WhatsApp) fica em %LOCALAPPDATA%\\Nyx\\mensageiros.
Ele É a credencial: quem copiar essa pasta entra nas contas.
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # o Playwright só é carregado quando um serviço é usado
    from playwright.async_api import BrowserContext, Page, Playwright

from .trava import TravaPerfil

log = logging.getLogger("mensageiros")

_PLATAFORMA_UA = {
    "win32": "Windows NT 10.0; Win64; x64",
    "darwin": "Macintosh; Intel Mac OS X 10_15_7",
}


def pasta_dados() -> Path:
    """Onde ficam os perfis. Pode ser trocada com a variável NYX_MENSAGEIROS."""
    if env := os.environ.get("NYX_MENSAGEIROS"):
        return Path(env)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "Nyx" / "mensageiros"
    return Path.home() / ".local" / "share" / "nyx" / "mensageiros"


def headless_padrao() -> bool:
    """NYX_MENSAGEIROS_JANELA=1 deixa a janela do navegador visível (útil para depurar)."""
    return os.environ.get("NYX_MENSAGEIROS_JANELA", "0") != "1"


def canal() -> str | None:
    """No Windows usa o Chrome instalado (o Nyx já exige), sem baixar outro navegador.
    NYX_MENSAGEIROS_CANAL troca: "chromium" usa o do Playwright (playwright install chromium)."""
    valor = os.environ.get("NYX_MENSAGEIROS_CANAL") or ("chrome" if sys.platform == "win32" else "chromium")
    return None if valor == "chromium" else valor


class Navegador:
    def __init__(self) -> None:
        self._pw: Playwright | None = None
        self._ctx: dict[str, BrowserContext] = {}
        self._headless: dict[str, bool] = {}
        self._ua: str | None = None
        self._travas: dict[str, TravaPerfil] = {}
        self._lock = asyncio.Lock()

    async def _iniciar(self) -> None:
        if self._pw is None:
            from playwright.async_api import async_playwright
            self._pw = await async_playwright().start()
        if self._ua is None:
            # O Chromium headless se anuncia como "HeadlessChrome", e o WhatsApp Web
            # não mostra o QR code nesse caso (visto em teste em 2026-12-02).
            # Montamos um user-agent de Chrome normal com a mesma versão principal.
            b = await self._pw.chromium.launch(headless=True, channel=canal())
            major = b.version.split(".")[0]
            await b.close()
            plat = _PLATAFORMA_UA.get(sys.platform, "X11; Linux x86_64")
            self._ua = (
                f"Mozilla/5.0 ({plat}) AppleWebKit/537.36 (KHTML, like Gecko) "
                f"Chrome/{major}.0.0.0 Safari/537.36"
            )

    async def contexto(self, servico: str, headless: bool | None = None) -> BrowserContext:
        headless = headless_padrao() if headless is None else headless
        async with self._lock:
            await self._iniciar()
            ctx = self._ctx.get(servico)
            if ctx is not None and self._headless.get(servico) == headless:
                return ctx
            if ctx is not None:
                await self._fechar_um(servico)
            perfil = pasta_dados() / "perfis" / servico
            perfil.mkdir(parents=True, exist_ok=True)
            assert self._pw is not None
            if servico not in self._travas:
                trava = TravaPerfil(pasta_dados() / "perfis" / f"{servico}.lock", servico)
                trava.adquirir()  # PerfilEmUso se outro processo estiver com a sessão
                self._travas[servico] = trava
            try:
                ctx = await self._pw.chromium.launch_persistent_context(
                    str(perfil),
                    headless=headless,
                    channel=canal(),
                    user_agent=self._ua,
                    locale="pt-BR",
                    viewport={"width": 1366, "height": 900},
                    args=["--disable-blink-features=AutomationControlled"],
                )
            except Exception:
                self._soltar_trava(servico)
                raise
            # Se o usuário fechar a janela na mão, esquecemos o contexto e soltamos a trava.
            ctx.on("close", lambda *_: self._ao_fechar(servico, ctx))
            self._ctx[servico] = ctx
            self._headless[servico] = headless
            log.info("perfil %s aberto (headless=%s) em %s", servico, headless, perfil)
            return ctx

    async def pagina(self, servico: str, url: str, dominio: str, headless: bool | None = None) -> Page:
        ctx = await self.contexto(servico, headless)
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        if dominio not in page.url:
            await page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        return page

    def _ao_fechar(self, servico: str, ctx: BrowserContext) -> None:
        if self._ctx.get(servico) is ctx:
            self._ctx.pop(servico, None)
            self._soltar_trava(servico)

    def _soltar_trava(self, servico: str) -> None:
        trava = self._travas.pop(servico, None)
        if trava is not None:
            trava.soltar()

    async def _fechar_um(self, servico: str) -> None:
        ctx = self._ctx.pop(servico, None)
        if ctx is not None:
            try:
                await ctx.close()
            except Exception:  # já fechado
                pass
        self._soltar_trava(servico)

    async def fechar(self, servico: str | None = None) -> None:
        async with self._lock:
            for s in [servico] if servico else list(self._ctx):
                await self._fechar_um(s)
            if servico is None and self._pw is not None:
                await self._pw.stop()
                self._pw = None
