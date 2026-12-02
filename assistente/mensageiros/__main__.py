"""Linha de comando para login e testes, sem passar pelo MCP.

    python -m mensageiros login whatsapp      # abre a janela para escanear o QR / logar
    python -m mensageiros login todos         # os três em sequência
    python -m mensageiros status              # estado de todos
    python -m mensageiros conversas teams     # lista conversas (teste rápido)
    python -m mensageiros sair todos          # apaga a sessão salva neste computador

O login é feito por você, na janela do navegador: senha, QR e 2FA nunca passam pelo terminal
nem pelo Claude. Este comando só imprime o estado final ("logado"/"deslogado").
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import shutil
import sys

from . import SERVICOS, ErroConector, Navegador, criar_mensageiros, pasta_dados


AVISO_SAIR = (
    "Sessão local apagada. Para revogar também do lado do serviço: WhatsApp no celular > "
    "Dispositivos conectados > desconectar; Facebook > Configurações > Onde você fez login; "
    "Microsoft > account.microsoft.com > Segurança > sair de todos os dispositivos (opcional)."
)


def _alvos(servico: str | None) -> list[str]:
    return list(SERVICOS) if servico in (None, "todos") else [servico]


async def _main(args: argparse.Namespace) -> int:
    nav = Navegador()
    con = criar_mensageiros(nav)
    try:
        if args.cmd == "login":
            r = []
            for s in _alvos(args.servico):
                print(f"Abrindo {s}. Faça o login na janela (até {args.timeout}s)...", file=sys.stderr)
                r.append(await con[s].login_interativo(timeout=args.timeout))
        elif args.cmd == "sair":
            r = []
            for s in _alvos(args.servico):
                await nav.fechar(s)
                perfil = pasta_dados() / "perfis" / s
                existia = perfil.exists()
                shutil.rmtree(perfil, ignore_errors=True)
                r.append({"servico": s, "sessao_local_apagada": existia})
            print(AVISO_SAIR, file=sys.stderr)
        elif args.cmd == "status":
            r = [await con[s].status() for s in ([args.servico] if args.servico else SERVICOS)]
        else:
            r = await con[args.servico].listar_conversas(args.limite)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        print(f"(perfis em {pasta_dados() / 'perfis'})", file=sys.stderr)
        return 0
    except ErroConector as e:
        print(f"ERRO: {e}", file=sys.stderr)
        return 1
    finally:
        await nav.fechar()


def main() -> int:
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser(prog="python -m mensageiros")
    sub = p.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("login", help="abre janela visível para logar")
    l.add_argument("servico", choices=(*SERVICOS, "todos"))
    l.add_argument("--timeout", type=int, default=300)
    s = sub.add_parser("status", help="mostra se cada sessão está ativa")
    s.add_argument("servico", nargs="?", choices=SERVICOS)
    c = sub.add_parser("conversas", help="lista conversas")
    c.add_argument("servico", choices=SERVICOS)
    c.add_argument("--limite", type=int, default=20)
    x = sub.add_parser("sair", help="apaga a sessão (perfil do navegador) salva neste computador")
    x.add_argument("servico", choices=(*SERVICOS, "todos"))
    return asyncio.run(_main(p.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
