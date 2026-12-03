"""WhatsApp Web.

ATENÇÃO: os seletores da parte logada (#pane-side, #main, data-pre-plain-text...) foram
escritos sem uma conta logada (o login só acontece no PC pessoal). Se algo falhar, use a
tool conector_snapshot("whatsapp") e ajuste as constantes abaixo.
"""
from __future__ import annotations

import re

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # o Playwright só é carregado quando um serviço é usado
    from playwright.async_api import Page

from .base import Conector, ErroConector, escolher

SEL_LOGADO = "#pane-side"
SEL_DESLOGADO = "canvas, [data-ref]"
TXT_DESLOGADO = re.compile(
    r"Scan to log in|Escaneie|Use WhatsApp on your computer|Log in with phone number|"
    r"Entrar com (o )?n[úu]mero|Conectar com (o )?n[úu]mero",
    re.I,
)
# Em 2026-12 a busca é um <input data-tab="3" role="textbox"> (antes era contenteditable).
SEL_BUSCA = "#side input[data-tab='3'], #side input[role='textbox'], #side [contenteditable='true']"
SEL_TITULOS = "#pane-side span[title]"
# Avisos informativos ("What's new on WhatsApp Web"...) que bloqueiam cliques. Só clicamos em
# botões neutros; qualquer outro diálogo fica como está e a tool falha com timeout.
BOTOES_AVISO = re.compile(r"^(Continue|Continuar|OK|Entendi|Got it|Close|Fechar)$", re.I)
SEL_CONVERSA_ABERTA = "#main footer"
SEL_CAIXA_TEXTO = "#main footer [contenteditable='true']"

_JS_LISTAR = """(lim) => {
  let rows = [...document.querySelectorAll('#pane-side [role="listitem"]')];
  if (!rows.length) rows = [...document.querySelectorAll('#pane-side [role="row"]')];
  return rows.slice(0, lim).map(r => {
    const t = r.querySelector('span[title]');
    return {nome: t ? t.getAttribute('title') : null,
            linhas: r.innerText.split('\\n').map(s => s.trim()).filter(Boolean)};
  });
}"""

# Em 2026-12 não existe mais .message-in/.message-out nem data-id "true_/false_".
# "de_mim" é decidido pela posição: mensagens enviadas ficam alinhadas à direita do #main.
# Emojis são <img alt="✅">, então o texto é montado percorrendo os nós (innerText os perde).
_JS_HELPERS = """
const _texto = (el) => {
  el = el.querySelector('span.selectable-text') || el;  // sem isso o horário vem grudado no texto
  let out = '';
  const anda = (n) => {
    if (n.nodeType === 3) { out += n.nodeValue; return; }
    if (n.nodeType !== 1) return;
    if (n.tagName === 'IMG') { out += n.alt || ''; return; }
    if (n.tagName === 'BR') { out += '\\n'; return; }
    n.childNodes.forEach(anda);
  };
  anda(el);
  return out.replace(/\\n{3,}/g, '\\n\\n').trim();
};
const _deMim = (msg) => {
  const main = document.querySelector('#main').getBoundingClientRect();
  const r = msg.getBoundingClientRect();
  const caixa = msg.querySelector('[data-pre-plain-text]') || msg;
  const b = caixa.getBoundingClientRect();
  if (msg.querySelector('[data-icon="tail-out"]')) return true;
  if (msg.querySelector('[data-icon="tail-in"]')) return false;
  return (b.left + b.width / 2) > (main.left + main.width / 2);
};
"""

_JS_LER = "(lim) => {" + _JS_HELPERS + """
  return [...document.querySelectorAll('#main [data-pre-plain-text]')].slice(-lim).map(d => ({
    meta: d.getAttribute('data-pre-plain-text').trim(),   // "[hora, data] Nome:"
    de_mim: _deMim(d.closest('[data-testid="msg-container"]') || d),
    texto: _texto(d),
  }));
}"""

_JS_ULTIMA_MINHA = "() => {" + _JS_HELPERS + """
  const minhas = [...document.querySelectorAll('#main [data-pre-plain-text]')]
    .filter(d => _deMim(d.closest('[data-testid="msg-container"]') || d));
  return minhas.length ? _texto(minhas[minhas.length - 1]) : '';
}"""


_JS_NORM = """const _n = (s) => (s || '').normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase().trim();"""

# Nome da conversa aberta = 1ª linha do cabeçalho do #main.
_JS_TITULO_ABERTO = """() => { const h = document.querySelector('#main header');
  return h ? h.innerText.split('\\n')[0].trim() : null; }"""

# Espera o resultado da busca conter o nome exato (caminho rápido).
_JS_BUSCA_TEM_EXATO = "(alvo) => {" + _JS_NORM + """
  return [...document.querySelectorAll('#pane-side span[title]')].some(e => _n(e.getAttribute('title')) === _n(alvo)); }"""

_JS_CABECALHO_E = "(alvo) => {" + _JS_NORM + """
  const h = document.querySelector('#main header');
  return !!h && _n(h.innerText.split('\\n')[0]) === _n(alvo); }"""

# Marca a última mensagem minha antes de enviar, para não confundir com uma igual já existente.
_JS_MARCAR_ULTIMA_MINHA = "() => {" + _JS_HELPERS + """
  document.querySelectorAll('[data-conector-visto]').forEach(e => e.removeAttribute('data-conector-visto'));
  const minhas = [...document.querySelectorAll('#main [data-pre-plain-text]')]
    .filter(d => _deMim(d.closest('[data-testid="msg-container"]') || d));
  if (minhas.length) minhas[minhas.length - 1].setAttribute('data-conector-visto', '1');
}"""

# Devolve null enquanto a mensagem nova não aparece; depois, o rótulo do relógio/tique dela
# ("pending", "sent", "delivered", "read"... ou em português) para saber se saiu do computador.
_JS_NOVA_MINHA_COM = "(trecho) => {" + _JS_HELPERS + """
  const minhas = [...document.querySelectorAll('#main [data-pre-plain-text]')]
    .filter(d => _deMim(d.closest('[data-testid="msg-container"]') || d));
  const u = minhas[minhas.length - 1];
  if (!u || u.hasAttribute('data-conector-visto') || !_texto(u).includes(trecho)) return null;
  const c = u.closest('[data-testid="msg-container"]') || u.parentElement || u;
  const rotulos = [...c.querySelectorAll('[aria-label]')]
    .map(e => e.getAttribute('aria-label').trim().toLowerCase())
    .filter(r => /^(pending|sent|delivered|read|played|pendente|enviad|entregue|lid)/.test(r));
  return {estado: rotulos[0] || ''};
}"""

PENDENTE = re.compile(r"^(pending|pendente)")
SEL_BOTAO_ENVIAR = ("#main footer button[aria-label='Send'], #main footer button[aria-label='Enviar'], "
                    "#main footer [data-icon='send'], #main footer [data-icon='wds-ic-send-filled']")


class WhatsApp(Conector):
    nome = "whatsapp"
    url = "https://web.whatsapp.com/"
    dominio = "web.whatsapp.com"

    async def estado(self, page: Page) -> str:
        if await page.locator(SEL_LOGADO).count():
            return "logado"
        if await page.locator(SEL_DESLOGADO).count() or await page.get_by_text(TXT_DESLOGADO).count():
            return "deslogado"
        return "carregando"

    async def _fechar_avisos(self, page: Page) -> None:
        for _ in range(3):
            dialogo = page.locator("[role='dialog']")
            if not await dialogo.count():
                return
            botao = dialogo.first.get_by_role("button", name=BOTOES_AVISO)
            if not await botao.count():
                return
            await botao.first.click()
            await page.wait_for_timeout(800)

    async def _abrir(self, page: Page, nome: str) -> str:
        await self._fechar_avisos(page)
        # Conversa já aberta com esse nome exato: não precisa buscar de novo.
        aberto = await page.evaluate(_JS_TITULO_ABERTO)
        if aberto and await page.evaluate(_JS_CABECALHO_E, nome):
            return aberto
        busca = page.locator(SEL_BUSCA).first
        await busca.click()
        await busca.fill("")  # fill funciona tanto em <input> quanto em contenteditable
        await busca.fill(nome)
        try:  # sai assim que o nome exato aparecer; senão dá um tempo para a busca filtrar
            await page.wait_for_function(_JS_BUSCA_TEM_EXATO, arg=nome, timeout=2500, polling=100)
        except Exception:
            pass
        titulos = await page.eval_on_selector_all(SEL_TITULOS, "els => els.map(e => e.getAttribute('title'))")
        escolhido = escolher(nome, titulos)
        await page.locator(SEL_TITULOS).nth(titulos.index(escolhido)).click()
        await page.wait_for_function(_JS_CABECALHO_E, arg=escolhido, timeout=15_000, polling=100)
        try:  # mensagens renderizadas (conversa vazia não tem nenhuma)
            await page.locator("#main [data-pre-plain-text]").first.wait_for(timeout=3000)
        except Exception:
            pass
        return escolhido

    async def _esperar_mensagens_estaveis(self, page: Page, maximo: float = 3.0) -> None:
        """Logo depois de abrir, o WhatsApp desenha as mensagens aos poucos: espera a contagem parar."""
        anterior, iguais = -1, 0
        for _ in range(int(maximo / 0.25)):
            atual = await page.locator("#main [data-pre-plain-text]").count()
            iguais = iguais + 1 if atual == anterior else 0
            if iguais >= 2 and atual > 0:
                return
            anterior = atual
            await page.wait_for_timeout(250)

    async def listar_conversas(self, limite: int = 20) -> list[dict]:
        async with self.lock:
            page = await self._exigir_login()
            await self._fechar_avisos(page)
            return await page.evaluate(_JS_LISTAR, limite)

    async def ler_conversa(self, nome: str, limite: int = 20) -> dict:
        async with self.lock:
            page = await self._exigir_login()
            escolhido = await self._abrir(page, nome)
            await self._esperar_mensagens_estaveis(page)
            msgs = await page.evaluate(_JS_LER, limite)
            return {"conversa": escolhido, "mensagens": msgs,
                    "obs": "mensagens só de mídia (foto/áudio sem legenda) não aparecem"}

    async def _confirmar_envio(self, page: Page, trecho: str) -> bool:
        """True só se a mensagem apareceu na conversa e saiu do relógio de "pendente"."""
        clicou = False
        for passo in range(70):          # até ~21 s
            estado = await page.evaluate(_JS_NOVA_MINHA_COM, trecho)
            if estado is not None and not PENDENTE.match(estado["estado"]):
                return True
            if estado is None and passo >= 10 and not clicou:
                clicou = True            # o Enter não enviou: tenta o botão de enviar
                botao = page.locator(SEL_BOTAO_ENVIAR)
                if await botao.count():
                    await botao.last.click()
            await page.wait_for_timeout(300)
        return False

    async def enviar(self, nome: str, texto: str) -> dict:
        if not texto.strip():
            raise ErroConector("Texto vazio.")
        async with self.lock:
            await self._esperar_intervalo_envio()
            page = await self._exigir_login()
            escolhido = await self._abrir(page, nome)
            await page.evaluate(_JS_MARCAR_ULTIMA_MINHA)
            if not await page.locator(SEL_CAIXA_TEXTO).count():
                raise ErroConector(
                    f"Não dá para escrever em '{escolhido}': a conversa não tem caixa de texto "
                    "(grupo só para administradores ou contato bloqueado). Nada foi enviado.")
            await self._digitar_e_enviar(page, SEL_CAIXA_TEXTO, texto)
            trecho = texto.strip().split("\n")[-1][:40]
            return {"enviado_para": escolhido, "confirmado": await self._confirmar_envio(page, trecho)}
