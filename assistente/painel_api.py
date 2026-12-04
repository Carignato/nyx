"""Ponte entre as telas do Nyx (Nyx-Painel.exe) e o código em Python.

Cada chamada imprime UMA linha de JSON em UTF-8 e termina:
    {"ok": true, ...}  ou  {"erro": "texto para mostrar ao usuário"}
Segredos (senha falada, senha de app do Gmail) chegam pela entrada padrão, nunca pela linha de
comando, e não são impressos nem gravados em log.
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import asyncio
import json
import logging
import re
import shlex
import shutil
import sys
from pathlib import Path

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA))

import config  # noqa: E402
import conectores  # noqa: E402
import gmail  # noqa: E402
import senha  # noqa: E402
from mensageiros import ErroConector, Navegador, criar_mensageiros, pasta_dados  # noqa: E402
from mensageiros.trava import TravaPerfil  # noqa: E402

MENSAGEM_TESTE = "Mensagem de teste do Nyx ✅"
APP_PASSWORDS_URL = "https://myaccount.google.com/apppasswords"


def marca(servico):
    return pasta_dados() / "perfis" / f"{servico}.conectado"


async def _com(servico, acao):
    nav = Navegador()
    try:
        return await acao(criar_mensageiros(nav)[servico])
    finally:
        await nav.fechar()        # solta a sessão para o assistente


def _estado_gmail():
    if not gmail.is_configured():
        return "deslogado"
    try:
        gmail.check_login(*gmail.load_credentials())
        return "logado"
    except gmail.GmailError:
        return "recusado"


def mensagem_amigavel(erro):
    texto = str(erro)
    baixo = texto.lower()
    if isinstance(erro, (gmail.GmailError, ErroConector)):
        if "não está conectado" in baixo:
            return "Este serviço ainda não está conectado. Clique em Conectar primeiro."
        return texto
    if "closed" in baixo or "fechad" in baixo:
        return "A janela foi fechada antes de terminar."
    if "chrome" in baixo and ("not found" in baixo or "executable" in baixo or "distribution" in baixo):
        return "Não encontrei o Google Chrome. Instale o Chrome e tente de novo."
    return f"Algo deu errado: {texto[:400]}"


# --- mensagens ------------------------------------------------------------------------
async def cmd_status(servico):
    if servico == "gmail":
        return {"estado": await asyncio.to_thread(_estado_gmail)}
    if not marca(servico).exists():   # nunca conectado: nem abre o navegador
        return {"estado": "deslogado"}
    return {"estado": (await _com(servico, lambda m: m.status()))["estado"]}


async def cmd_conectar(servico):
    return {"estado": (await _com(servico, lambda m: m.login_interativo(timeout=300)))["estado"]}


async def cmd_testar(servico, contato):
    if servico == "gmail":
        def enviar():
            destino = contato or gmail.load_credentials()[0]     # vazio: manda para você mesmo
            gmail.Gmail().run_action("send", to=destino, subject="Teste do Nyx", text=MENSAGEM_TESTE)
            return {"confirmado": True, "enviado_para": destino}
        return await asyncio.to_thread(enviar)
    if not contato:
        raise ErroConector("Digite o nome do contato ou grupo.")
    return await _com(servico, lambda m: m.enviar(contato, MENSAGEM_TESTE))


def cmd_desconectar(servico):
    if servico == "gmail":
        gmail.delete_credentials()
        return {"aviso": 'A senha de app foi apagada deste PC. Para revogá-la de vez, apague a '
                         f'senha "Nyx" em {APP_PASSWORDS_URL}'}
    trava = TravaPerfil(pasta_dados() / "perfis" / f"{servico}.lock", servico)
    trava.adquirir()                  # recusa se uma conversa estiver usando
    perfil = pasta_dados() / "perfis" / servico
    try:
        marca(servico).unlink(missing_ok=True)
        shutil.rmtree(perfil, ignore_errors=True)
    finally:
        trava.soltar()
    if perfil.exists():
        raise ErroConector("Não consegui apagar tudo: termine a conversa com o Nyx e tente de novo.")
    if servico == "whatsapp":
        return {"aviso": "Para terminar, no celular: WhatsApp > Dispositivos conectados > "
                         "toque neste computador > Desconectar."}
    return {"aviso": "Desconectado deste computador."}


def cmd_gmail_salvar(dados):
    endereco, senha_app = str(dados.get("endereco", "")).strip(), str(dados.get("senha", ""))
    if not endereco or not senha_app.strip():
        raise ErroConector("Preencha o e-mail e a senha de app.")
    gmail.save_credentials(endereco, senha_app)
    return {}


# --- senha falada ---------------------------------------------------------------------
def cmd_senha_estado():
    return {"configurada": senha.configurada()}


def cmd_senha_definir(dados):
    if senha.configurada() and not senha.confere(str(dados.get("atual", ""))):
        raise ErroConector("Senha atual incorreta.")
    nova = str(dados.get("nova", ""))
    if len(senha.simplificar(nova)) < 8:
        raise ErroConector("Curta demais: use pelo menos 8 letras. Nada foi alterado.")
    if senha.simplificar(str(dados.get("repita", ""))) != senha.simplificar(nova):
        raise ErroConector("As duas não são iguais. Nada foi alterado.")
    senha.gravar(nova)
    return {}


def cmd_senha_testar():
    """Escuta uma vez e diz o que entendeu. Nada é gravado nem enviado."""
    import conversa
    mic, transcritor = conversa.Microfone(), conversa.Transcritor()
    transcritor.pronto.wait()
    # O painel mostra "FALE AGORA" ao ler esta linha; o bipe avisa também por som.
    print("@gravando", flush=True)
    try:
        import winsound
        winsound.Beep(880, 180)
    except Exception:
        pass
    pcm = mic.gravar(8)
    if pcm is None:
        return {"ouvido": "", "confere": False}
    ouvido = transcritor.texto(pcm)
    return {"ouvido": ouvido, "confere": senha.confere(ouvido)}


# --- conectores extras ----------------------------------------------------------------
def _ler_conectores():
    try:
        dados = json.loads(conectores.ARQUIVO.read_text(encoding="utf-8-sig"))
        return dados if isinstance(dados, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        raise ErroConector("O arquivo de conectores está com erro. Corrija-o em 'Abrir o arquivo'.")


def _gravar_conectores(dados):
    conectores.ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    conectores.ARQUIVO.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_conectores_listar():
    servidores, confirmar, problemas = conectores.carregar()
    itens = [{"nome": n, "confirmar": n in confirmar,
              "alvo": s.get("url") or " ".join([s.get("command", ""), *map(str, s.get("args", []))])}
             for n, s in servidores.items()]
    return {"itens": itens, "problemas": problemas, "arquivo": str(conectores.ARQUIVO)}


def cmd_conectores_adicionar(dados):
    nome, tipo = str(dados.get("nome", "")).strip(), dados.get("tipo")
    valor, confirmar = str(dados.get("valor", "")).strip(), bool(dados.get("confirmar"))
    if not re.fullmatch(r"[A-Za-z0-9-]{1,32}", nome) or nome in conectores.RESERVADOS:
        raise ErroConector("Nome inválido ou já usado. Use letras, números e hífen (até 32).")
    if not valor:
        raise ErroConector("Preencha o comando ou o endereço do conector.")
    if tipo == "endereco":
        if not re.match(r"https?://", valor):
            raise ErroConector("O endereço deve começar com http:// ou https://.")
        item = {"type": "http", "url": valor}
    else:
        partes = [p.strip('"') for p in shlex.split(valor, posix=False)]
        if partes[0].lower() in ("npx", "npm", "uvx"):      # no Windows, via cmd
            partes = ["cmd", "/c", *partes]
        item = {"command": partes[0], "args": partes[1:]}
    if confirmar:
        item["confirmar"] = True
    todos = _ler_conectores()
    todos.setdefault("mcpServers", {})[nome] = item
    _gravar_conectores(todos)
    return cmd_conectores_listar()


def cmd_conectores_remover(nome):
    todos = _ler_conectores()
    todos.get("mcpServers", {}).pop(nome, None)
    _gravar_conectores(todos)
    return cmd_conectores_listar()


# --- nome e tratamento ----------------------------------------------------------------
def cmd_config_ler():
    atual = config.carregar()
    import kokoro_voz
    return {"nome": atual["nome"], "tratamento": atual["tratamento"],
            "variacoes": ", ".join(atual["variacoes"]), "voz": config.VOZ_MOTOR,
            "kokoro_baixada": kokoro_voz.disponivel()}


def cmd_config_gravar(dados):
    import configurar
    atual = config.carregar()
    nome = str(dados.get("nome", "")).strip() or atual["nome"]
    tratamento = str(dados.get("tratamento", "")).strip()
    tratamento = "" if tratamento == "-" else tratamento
    variacoes = configurar.separar(str(dados.get("variacoes", ""))) or configurar.variacoes_de(nome, atual)
    conhece = configurar.vocabulario()
    problema = configurar.validar_nome(nome) or configurar.validar_tratamento(tratamento)
    if not problema and not any(configurar.conhecida(f, conhece) for f in [nome, *variacoes]):
        problema = (f'O reconhecimento do chamado não conhece "{nome}". Em "Como soa", escreva '
                    "como ele soa em português, com palavras comuns separadas por vírgula.")
    if problema:
        raise ErroConector(problema)
    chamados = [f.lower() for f in [nome, *variacoes] if configurar.conhecida(f, conhece)]
    if conhece is None and nome.lower() == config.PADRAO["nome"].lower():
        chamados = config.PADRAO["chamados"]
    voz = str(dados.get("voz", "")).strip().lower() or None
    if voz is not None and voz not in config.MOTORES_VOZ:
        raise ErroConector("Voz desconhecida. Use kokoro, microsoft ou mista.")
    aviso = ""
    if voz in ("kokoro", "mista"):
        import kokoro_voz
        try:
            kokoro_voz.baixar()     # cerca de 350 MB, só na primeira vez
        except Exception as erro:
            raise ErroConector("Não consegui baixar a voz local Kokoro "
                               f"({erro.__class__.__name__}). Veja a internet e tente de novo. "
                               "Nada foi alterado.")
    configurar.gravar(nome, tratamento, variacoes, chamados, voz=voz)
    try:
        asyncio.run(configurar.gerar_saudacao(tratamento, voz))
    except Exception as erro:       # sem rede: o nome já foi salvo
        aviso = f"Salvo, mas não consegui gerar a saudação falada ({erro.__class__.__name__})."
    return {"aviso": aviso}


COM_ENTRADA = ("gmail-salvar", "senha-definir", "conectores-adicionar", "config-gravar")


def main():
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    argumentos = sys.argv[1:]
    comando = argumentos[0] if argumentos else ""
    try:
        entrada = json.loads(sys.stdin.read() or "{}") if comando in COM_ENTRADA else {}
        if comando == "status":
            r = asyncio.run(cmd_status(argumentos[1]))
        elif comando == "conectar":
            r = asyncio.run(cmd_conectar(argumentos[1]))
        elif comando == "testar":
            r = asyncio.run(cmd_testar(argumentos[1], " ".join(argumentos[2:]).strip()))
        elif comando == "desconectar":
            r = cmd_desconectar(argumentos[1])
        elif comando == "gmail-salvar":
            r = cmd_gmail_salvar(entrada)
        elif comando == "senha-estado":
            r = cmd_senha_estado()
        elif comando == "senha-definir":
            r = cmd_senha_definir(entrada)
        elif comando == "senha-testar":
            r = cmd_senha_testar()
        elif comando == "conectores-listar":
            r = cmd_conectores_listar()
        elif comando == "conectores-adicionar":
            r = cmd_conectores_adicionar(entrada)
        elif comando == "conectores-remover":
            r = cmd_conectores_remover(argumentos[1])
        elif comando == "config-ler":
            r = cmd_config_ler()
        elif comando == "config-gravar":
            r = cmd_config_gravar(entrada)
        else:
            raise ErroConector(f"Comando desconhecido: {comando}")
        saida = {"ok": True, **r}
    except Exception as erro:
        if not isinstance(erro, (ErroConector, gmail.GmailError)):
            logging.exception("Falha em %s", comando)
        saida = {"erro": mensagem_amigavel(erro)}
    sys.stdout.buffer.write((json.dumps(saida, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
