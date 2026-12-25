"""Bridge between the Nyx screens (Nyx-Panel.exe) and the Python code.

Each call prints ONE line of JSON in UTF-8 and exits:
    {"ok": true, ...}  or  {"erro": "text to show the user"}
Secrets (spoken password, Gmail app password) arrive through standard input, never through the
command line, and are neither printed nor written to any log.
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import legacy_names  # noqa: F401  (moves files saved under the old Portuguese names)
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
import connectors  # noqa: E402
import gmail  # noqa: E402
import home_assistant  # noqa: E402
import password  # noqa: E402
from messengers import ErroConector, Navegador, criar_mensageiros, pasta_dados  # noqa: E402
from messengers.lock import TravaPerfil  # noqa: E402

MENSAGEM_TESTE = "Mensagem de teste do Nyx ✅"
APP_PASSWORDS_URL = "https://myaccount.google.com/apppasswords"


def marca(servico):
    return pasta_dados() / "profiles" / f"{servico}.connected"


async def _com(servico, acao):
    nav = Navegador()
    try:
        return await acao(criar_mensageiros(nav)[servico])
    finally:
        await nav.fechar()        # releases the session for the assistant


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
    if isinstance(erro, home_assistant.ErroHA):
        return texto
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
    if not marca(servico).exists():   # never connected: does not even open the browser
        return {"estado": "deslogado"}
    return {"estado": (await _com(servico, lambda m: m.status()))["estado"]}


async def cmd_conectar(servico):
    return {"estado": (await _com(servico, lambda m: m.login_interativo(timeout=300)))["estado"]}


async def cmd_testar(servico, contato):
    if servico == "gmail":
        def enviar():
            destino = contato or gmail.load_credentials()[0]     # empty: sends to yourself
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
    trava = TravaPerfil(pasta_dados() / "profiles" / f"{servico}.lock", servico)
    trava.adquirir()                  # refuses if a conversation is using it
    perfil = pasta_dados() / "profiles" / servico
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
    return {"configurada": password.configurada()}


def cmd_senha_definir(dados):
    if password.configurada() and not password.confere(str(dados.get("atual", ""))):
        raise ErroConector("Senha atual incorreta.")
    nova = str(dados.get("nova", ""))
    if len(password.simplificar(nova)) < 8:
        raise ErroConector("Curta demais: use pelo menos 8 letras. Nada foi alterado.")
    if password.simplificar(str(dados.get("repita", ""))) != password.simplificar(nova):
        raise ErroConector("As duas não são iguais. Nada foi alterado.")
    password.gravar(nova)
    return {}


def cmd_senha_testar():
    """Listens once and says what it understood. Nothing is saved or sent."""
    import conversation
    mic, transcritor = conversation.Microfone(), conversation.Transcritor()
    transcritor.pronto.wait()
    # The panel shows "FALE AGORA" when it reads this line; the beep also warns by sound.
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
    return {"ouvido": ouvido, "confere": password.confere(ouvido)}


# --- conectores extras ----------------------------------------------------------------
def _ler_conectores():
    try:
        dados = json.loads(connectors.ARQUIVO.read_text(encoding="utf-8-sig"))
        return dados if isinstance(dados, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        raise ErroConector("O arquivo de conectores está com erro. Corrija-o em 'Abrir o arquivo'.")


def _gravar_conectores(dados):
    connectors.ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    connectors.ARQUIVO.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_conectores_listar():
    servidores, confirmar, problemas = connectors.carregar()
    itens = [{"nome": n, "confirmar": n in confirmar,
              "alvo": s.get("url") or " ".join([s.get("command", ""), *map(str, s.get("args", []))])}
             for n, s in servidores.items()]
    return {"itens": itens, "problemas": problemas, "arquivo": str(connectors.ARQUIVO)}


def cmd_conectores_adicionar(dados):
    nome, tipo = str(dados.get("nome", "")).strip(), dados.get("tipo")
    valor, confirmar = str(dados.get("valor", "")).strip(), bool(dados.get("confirmar"))
    if not re.fullmatch(r"[A-Za-z0-9-]{1,32}", nome) or nome in connectors.RESERVADOS:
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


# --- form of address (the name is fixed) -------------------------------------------------------------
def cmd_config_ler():
    atual = config.carregar()
    return {"nome": atual["nome"], "tratamento": atual["tratamento"]}


def cmd_config_gravar(dados):
    import configure
    tratamento = str(dados.get("tratamento", "")).strip()
    tratamento = "" if tratamento == "-" else tratamento
    problema = configure.validar_tratamento(tratamento)     # the name does not change: it is always Nyx
    if problema:
        raise ErroConector(problema)
    configure.gravar(tratamento)
    aviso = ""
    try:
        asyncio.run(configure.gerar_saudacao(tratamento))
    except Exception as erro:       # voice files missing and no network: the form of address was saved
        aviso = f"Salvo, mas não consegui gerar a saudação falada ({erro.__class__.__name__})."
    return {"aviso": aviso}


# --- AI engine: Claude (default) or NVIDIA ------------------------------------------------------
def cmd_engine_status():
    import ai_engine
    atual = ai_engine.load()
    return {"engine": atual["engine"], "model": atual["model"], "has_key": bool(ai_engine.api_key()),
            "default_model": ai_engine.DEFAULT_MODEL}


def cmd_engine_save(dados):                   # the key only arrives through stdin
    import ai_engine
    try:
        ai_engine.save(dados.get("engine"), dados.get("model"), dados.get("key"),
                       dados.get("forget_key") is True)
    except ai_engine.EngineError as erro:
        raise ErroConector(str(erro))
    return cmd_engine_status()


def cmd_engine_test(dados):
    import ai_engine
    try:
        funcionou, frase = ai_engine.check(dados.get("key"), dados.get("model"),
                                           dados.get("language") == "en")
    except ai_engine.EngineError as erro:
        raise ErroConector(str(erro))
    return {"worked": funcionou, "message": frase}


# --- Android phone --------------------------------------------------------------------------
def cmd_phone_status():
    import phone
    return asyncio.run(phone.link())


def cmd_phone_connect(address):
    import phone
    return asyncio.run(phone.link(address))


def cmd_phone_pair(data):                 # the pairing code arrives through stdin
    import phone
    return asyncio.run(phone.pair(str(data.get("address", "")), str(data.get("code", ""))))


def cmd_phone_qr():
    import phone
    # The "@" line reaches the window while this command still waits for the phone.
    return asyncio.run(phone.pair_by_qr(lambda rows: print("@" + ",".join(rows), flush=True)))


# --- Home Assistant ----------------------------------------------------------------------------
def cmd_ha_status():
    """Connected? Never fails when HA is off: the panel shows the saved list anyway."""
    if not home_assistant.configurado():
        return {"conectado": False, "url": "", "dispositivos": 0, "liberados": 0}
    lista = home_assistant.listar({})
    r = {"conectado": True, "url": home_assistant._ler().get("url", ""),
         "dispositivos": len(lista), "liberados": sum(d["enabled"] for d in lista)}
    try:
        url, token = home_assistant._credenciais()
        r.update(home_assistant.verificar(url, token), online=True)
    except home_assistant.ErroHA as erro:
        r.update(online=False, aviso=str(erro))
    return r


def cmd_ha_salvar(dados):
    return {"info": home_assistant.salvar_conexao(dados.get("url"), dados.get("token"))}


def cmd_ha_procurar():
    return {"achados": home_assistant.procurar()}


def cmd_ha_sincronizar():
    return {"dispositivos": home_assistant.sincronizar()}


def cmd_ha_dispositivos():
    return {"dispositivos": home_assistant.listar()}


def cmd_ha_gravar(dados):
    home_assistant.gravar_dispositivos(dados.get("dispositivos"))
    return {"dispositivos": home_assistant.listar()}


def cmd_ha_chamar(entidade, servico):
    """Panel button: the user is clicking, so no spoken confirmation; the C# window asks first
    for sensitive devices."""
    if entidade not in home_assistant._ler().get("devices", {}):
        raise home_assistant.ErroHA("Dispositivo desconhecido. Sincronize de novo.")
    return {"estado": home_assistant.executar_um(entidade, servico)}


def cmd_ha_desconectar():
    home_assistant.desconectar()
    return {}


# --- permissions ------------------------------------------------------------------------------
def cmd_permissoes_ler():
    import permissions
    return permissions.listar()


def cmd_permissoes_gravar(dados):
    import permissions
    permissions.gravar(dados.get("regras"))
    return permissions.listar()


def cmd_permissoes_proprias(dados):
    import permissions
    permissions.gravar_proprias(dados.get("proprias"))
    return permissions.listar()


# --- other entry point: talk from a browser (call_server.py) ---------------------------------------------
def cmd_call_status():
    import call_server
    return call_server.setup_status()


def cmd_call_start():
    import call_server
    return call_server.turn_on()


def cmd_call_stop():
    import call_server
    call_server.turn_off()
    return {}


def cmd_call_link():                      # holds the pairing key: only the QR window asks for it
    import call_server
    found = call_server.pairing()
    if not found:
        raise ErroConector("Nenhuma entrada aberta. Clique em Ligar primeiro.")
    return found


def cmd_call_revoke():
    import call_server
    problem = call_server.revoke()
    if problem:
        raise ErroConector(problem)
    return {}


def cmd_stremio_status(brief=False):
    """Status of Stremio (no secrets). "brief" is kept for older panels."""
    import stremio
    return stremio.situacao()


def _stremio_instalado():
    import stremio
    if not stremio.RUNTIME.is_file():
        raise ErroConector("O Stremio não está instalado. Clique em Instalar o Stremio.")
    return stremio.pasta(criar=True)


def cmd_stremio_open():
    import stremio
    return {"message": stremio.abrir_stremio(_stremio_instalado())}


# ---------- devices to cast to (devices.py, hub in call_server.py) ----------

def _devices_answer(dados):
    import call_server
    import devices
    hub = call_server.server_status()
    celulares = ((call_server.cast_request("receivers") or {}).get("online") or []) if hub else []
    online = devices.check_online(dados, celulares)
    devices.save(dados)
    return {"devices": devices.listing(dados, online), "hub": hub is not None,
            "hub_lan": bool(hub and hub.get("lan")),
            "protected": bool(hub) and call_server.media_firewall_ready()}


def cmd_devices_list():
    import devices
    return _devices_answer(devices.load())


def cmd_devices_scan():
    import devices
    import stremio
    dados = devices.load()
    try:
        ip = stremio.ip_da_rede_local()
    except Exception:
        ip = None
    achados = devices.search(ip)
    devices.merge(dados, achados)
    resposta = _devices_answer(dados)
    resposta["found"] = len(achados)
    import cast
    resposta["chromecast_search"] = cast.tem_chromecast()
    return resposta


def cmd_devices_rename(entrada):
    import devices
    dados = devices.load()
    try:
        devices.rename(dados, str(entrada.get("id", "")), str(entrada.get("name", "")))
    except (KeyError, ValueError) as erro:
        raise ErroConector(str(erro).strip("'\""))
    devices.save(dados)
    return {}


def cmd_devices_remove(device_id):
    import call_server
    import devices
    dados = devices.load()
    if not devices.remove(dados, device_id):
        raise ErroConector("Esse aparelho já não estava na lista.")
    devices.save(dados)
    call_server.cast_request("drop", {"id": device_id})     # closes its page, if open
    return {}


def cmd_devices_pair():
    """Pairing a phone: the QR code (it holds the hub's key, so only this window asks for
    it), the short address to type and a 6-digit code valid for 10 minutes."""
    import call_server
    import segno
    status = call_server.server_status()
    if not status or not status.get("lan"):
        ligado = call_server.turn_on()
        if not ligado["on"]:
            raise ErroConector(ligado["problem"] or "O ponto de entrada não ligou.")
        status = call_server.server_status()
    if not status or not status.get("lan"):
        raise ErroConector("O ponto de entrada ligou, mas a rede de casa não abriu. "
                           "Confira em Criar outro ponto de entrada.")
    base = f"https://{status['lan'][0]}:{call_server.LAN_PORT}/watch"
    codigo = call_server.cast_request("pair-code", {}) or {}
    if not codigo.get("code") and call_server.restart_server():   # a hub from an older version
        codigo = call_server.cast_request("pair-code", {}) or {}
        status = call_server.server_status() or status
    if not codigo.get("code"):
        raise ErroConector("Não consegui criar o código. Desligue e ligue o ponto de entrada.")
    link = f"{base}#{call_server.load_token()}"
    return {"short": base, "code": codigo["code"], "minutes": call_server.cast_hub_code_minutes(),
            "qr": ["".join("1" if ponto else "0" for ponto in linha)
                   for linha in segno.make(link, error="l").matrix],
            "fingerprint": call_server.fingerprint()[:29]}


def cmd_stremio_install(etapa, arquivo=""):
    """download: fetches and checks the official installer; run: starts it (the panel asks
    the user first)."""
    import stremio_setup
    try:
        if etapa == "download":
            return stremio_setup.baixar_instalador()
        if etapa == "run":
            return stremio_setup.rodar_instalador(arquivo)
    except OSError as erro:
        raise ErroConector(f"Não consegui baixar o Stremio: {erro}")
    except RuntimeError as erro:
        raise ErroConector(str(erro))
    raise ErroConector("Etapa desconhecida.")


def cmd_stremio_account():
    """Signed in or not and the installed addon ids. Never the e-mail, the key or links."""
    import stremio_setup
    try:
        return stremio_setup.conta()
    except Exception as erro:             # Stremio closing or busy: just "unknown"
        return {"open": True, "logged": None, "addons": [], "problem": type(erro).__name__}


def cmd_stremio_login():
    import stremio_setup
    _stremio_instalado()
    try:
        return stremio_setup.entrar()
    except RuntimeError as erro:
        raise ErroConector(str(erro))


def cmd_stremio_addons():
    import stremio_setup
    return {"addons": stremio_setup.recomendados()}


COM_ENTRADA = ("gmail-salvar", "senha-definir", "conectores-adicionar", "config-gravar",
               "permissoes-gravar", "permissoes-proprias", "phone-pair", "devices-rename",
               "ha-salvar", "ha-gravar", "engine-save", "engine-test")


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
        elif comando == "phone-status":
            r = cmd_phone_status()
        elif comando == "phone-connect":
            r = cmd_phone_connect(" ".join(argumentos[1:]))
        elif comando == "phone-pair":
            r = cmd_phone_pair(entrada)
        elif comando == "phone-qr":
            r = cmd_phone_qr()
        elif comando == "call-status":
            r = cmd_call_status()
        elif comando == "call-start":
            r = cmd_call_start()
        elif comando == "call-stop":
            r = cmd_call_stop()
        elif comando == "call-link":
            r = cmd_call_link()
        elif comando == "call-revoke":
            r = cmd_call_revoke()
        elif comando == "stremio-status":
            r = cmd_stremio_status(argumentos[1:] == ["brief"])
        elif comando == "stremio-open":
            r = cmd_stremio_open()
        elif comando in ("devices-list", "stremio-phone"):   # old name, older panels
            r = cmd_devices_list()
        elif comando == "devices-scan":
            r = cmd_devices_scan()
        elif comando == "devices-rename":
            r = cmd_devices_rename(entrada)
        elif comando == "devices-remove":
            r = cmd_devices_remove(argumentos[1])
        elif comando == "devices-pair":
            r = cmd_devices_pair()
        elif comando == "stremio-install":
            r = cmd_stremio_install(*argumentos[1:3])
        elif comando == "stremio-account":
            r = cmd_stremio_account()
        elif comando == "stremio-login":
            r = cmd_stremio_login()
        elif comando == "stremio-addons":
            r = cmd_stremio_addons()
        elif comando == "ha-status":
            r = cmd_ha_status()
        elif comando == "ha-salvar":
            r = cmd_ha_salvar(entrada)
        elif comando == "ha-procurar":
            r = cmd_ha_procurar()
        elif comando == "ha-sincronizar":
            r = cmd_ha_sincronizar()
        elif comando == "ha-dispositivos":
            r = cmd_ha_dispositivos()
        elif comando == "ha-gravar":
            r = cmd_ha_gravar(entrada)
        elif comando == "ha-chamar":
            r = cmd_ha_chamar(argumentos[1], argumentos[2])
        elif comando == "ha-desconectar":
            r = cmd_ha_desconectar()
        elif comando == "engine-status":
            r = cmd_engine_status()
        elif comando == "engine-save":
            r = cmd_engine_save(entrada)
        elif comando == "engine-test":
            r = cmd_engine_test(entrada)
        elif comando == "permissoes-ler":
            r = cmd_permissoes_ler()
        elif comando == "permissoes-proprias":
            r = cmd_permissoes_proprias(entrada)
        elif comando == "permissoes-gravar":
            r = cmd_permissoes_gravar(entrada)
        else:
            raise ErroConector(f"Comando desconhecido: {comando}")
        saida = {"ok": True, **r}
    except Exception as erro:
        if not isinstance(erro, (ErroConector, gmail.GmailError, home_assistant.ErroHA)):
            logging.exception("Falha em %s", comando)
        saida = {"erro": mensagem_amigavel(erro)}
    sys.stdout.buffer.write((json.dumps(saida, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
