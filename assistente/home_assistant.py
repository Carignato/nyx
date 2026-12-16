"""Home Assistant connector: voice control of the user's smart home through the HA REST API.

Home Assistant (HA) runs on its own (a mini PC, a VM, Docker...) and already speaks to the
devices. The Nyx only needs its address and a long-lived access token (HA profile page). Both
live in %LOCALAPPDATA%\\Nyx\\home_assistant.json; the token is encrypted with DPAPI
(secret_store.py), never printed and never passed to Claude.

The same file keeps the user's device list: each HA entity can get spoken names ("luz da sala"),
be enabled (only enabled ones can be used by the assistant) and be marked sensitive (locks,
alarms and gates ask for a spoken confirmation, see conversation.autorizar).

Safety:
- Only the services in SERVICES, only on enabled entities. Nothing else of HA is reachable
  (no restart, no shell_command, no scripts of HA itself unless the user enables a script).
- The entity id sent to HA always comes from the user's list, never from free text.
- The token travels in an HTTP header on the home network. Prefer an https address when HA has one.
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import concurrent.futures
import json
import logging
import os
import re
import socket
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

import secret_store

ARQUIVO = Path(os.environ.get("NYX_HOME_ASSISTANT")
               or Path(os.environ.get("LOCALAPPDATA", "")) / "Nyx" / "home_assistant.json")
PORTA = 8123
MAX_COMANDOS = 10
MAX_DADOS = 2000          # bytes of "data" per command (JSON)

# Services the assistant may call, by domain. The rest of HA stays out of reach.
SERVICES = {
    "light": {"turn_on", "turn_off", "toggle"},
    "switch": {"turn_on", "turn_off", "toggle"},
    "input_boolean": {"turn_on", "turn_off", "toggle"},
    "fan": {"turn_on", "turn_off", "toggle", "set_percentage", "oscillate"},
    "media_player": {"turn_on", "turn_off", "toggle", "volume_up", "volume_down", "volume_set",
                     "volume_mute", "media_play", "media_pause", "media_play_pause", "media_stop",
                     "media_next_track", "media_previous_track", "select_source", "play_media"},
    "remote": {"turn_on", "turn_off", "toggle", "send_command"},
    "cover": {"open_cover", "close_cover", "stop_cover", "toggle", "set_cover_position"},
    "climate": {"turn_on", "turn_off", "set_temperature", "set_hvac_mode", "set_fan_mode"},
    "lock": {"lock", "unlock", "open"},
    "alarm_control_panel": {"alarm_arm_home", "alarm_arm_away", "alarm_arm_night",
                            "alarm_disarm"},
    "siren": {"turn_on", "turn_off"},
    "vacuum": {"start", "pause", "stop", "return_to_base", "locate"},
    "scene": {"turn_on"},
    "script": {"turn_on"},
    "button": {"press"},
    "automation": {"trigger", "turn_on", "turn_off"},
    "valve": {"open_valve", "close_valve"},
}
# Domains that are always sensitive by default (the user may change each one in the panel).
SENSIVEL_POR_DOMINIO = {"lock", "alarm_control_panel", "siren", "valve"}
SENSIVEL_NOME = re.compile(r"(?i)port[aã]o|garagem|garage|fechadura|trava|alarme|cadeado|"
                           r"gate|door ?lock|sirene")
SENSIVEL_CLASSE = {"garage", "gate", "door"}
# Spoken form of a service, for the confirmation sentence.
FALA = {"turn_on": "ligar", "turn_off": "desligar", "toggle": "alternar", "lock": "trancar",
        "unlock": "destrancar", "open": "abrir", "open_cover": "abrir", "close_cover": "fechar",
        "stop_cover": "parar", "alarm_arm_home": "armar em casa",
        "alarm_arm_away": "armar fora de casa", "alarm_arm_night": "armar à noite",
        "alarm_disarm": "desarmar", "open_valve": "abrir", "close_valve": "fechar",
        "press": "acionar", "trigger": "acionar", "start": "iniciar", "stop": "parar",
        "return_to_base": "mandar de volta à base", "volume_up": "aumentar o volume de",
        "volume_down": "diminuir o volume de", "volume_mute": "silenciar"}


class ErroHA(Exception):
    """Message already in plain Portuguese, safe to show to the user."""


def simplificar(texto):
    texto = unicodedata.normalize("NFKD", str(texto).lower()).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texto).split())


# ---------- stored configuration ----------

def _ler():
    try:
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as erro:
        logging.warning("home_assistant.json ilegível: %r", erro)
        return {}


def _gravar(dados):
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    temporario = ARQUIVO.with_suffix(".tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    temporario.replace(ARQUIVO)


def normalizar_url(texto):
    """"192.168.1.5" -> "http://192.168.1.5:8123". Only http(s), no path, no user:password."""
    texto = (texto or "").strip()
    if not texto:
        raise ErroHA("Digite o endereço do Home Assistant, por exemplo http://192.168.1.50:8123.")
    if "://" not in texto:
        texto = "http://" + texto
    partes = urlsplit(texto)
    if partes.scheme not in ("http", "https") or not partes.hostname or partes.username:
        raise ErroHA("Endereço inválido. Use algo como http://192.168.1.50:8123.")
    try:
        porta = partes.port
    except ValueError:
        raise ErroHA("Porta inválida no endereço.")
    if porta is None and partes.scheme == "http":
        porta = PORTA
    host = f"[{partes.hostname}]" if ":" in partes.hostname else partes.hostname
    return f"{partes.scheme}://{host}" + (f":{porta}" if porta else "")


def configurado():
    dados = _ler()
    return bool(dados.get("url") and dados.get("token"))


def _credenciais():
    dados = _ler()
    if not dados.get("url") or not dados.get("token"):
        raise ErroHA("O Home Assistant não está conectado. Abra o painel da Nyx > Conectores > "
                     "Home Assistant.")
    try:
        return dados["url"], secret_store.unprotect(dados["token"]).decode("utf-8")
    except (ValueError, OSError):
        raise ErroHA("Não consegui abrir o token salvo (foi criado em outro PC ou usuário). "
                     "Conecte o Home Assistant de novo.")


def salvar_conexao(url, token):
    """Checks the address and token first; only a working pair is saved."""
    url = normalizar_url(url)
    token = (token or "").strip()
    if len(token) < 20 or " " in token:
        raise ErroHA("O token parece incompleto. Copie o token inteiro, sem espaços.")
    info = verificar(url, token)
    dados = _ler()
    dados["url"] = url
    dados["token"] = secret_store.protect(token.encode("utf-8"))
    dados.setdefault("devices", {})
    _gravar(dados)
    return info


def desconectar():
    """Forgets the address and the token; keeps the device names the user typed."""
    dados = _ler()
    dados.pop("url", None)
    dados.pop("token", None)
    _gravar(dados)


# ---------- HTTP ----------

def _pedir(url, token, caminho, corpo=None, tempo=8):
    pedido = urllib.request.Request(
        url + caminho, method="POST" if corpo is not None else "GET",
        data=json.dumps(corpo).encode("utf-8") if corpo is not None else None,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=tempo) as resposta:
            texto = resposta.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as erro:
        if erro.code == 401:
            raise ErroHA("O Home Assistant recusou o token. Crie outro token no seu perfil do "
                         "Home Assistant e conecte de novo.")
        if erro.code == 404:
            raise ErroHA("O Home Assistant não achou isso (404). Confira o endereço e se o "
                         "dispositivo ainda existe.")
        raise ErroHA(f"O Home Assistant respondeu com erro {erro.code}.")
    except (urllib.error.URLError, socket.timeout, OSError) as erro:
        raise ErroHA("Não consegui falar com o Home Assistant em " + url + ". Ele está ligado e "
                     "na mesma rede? (" + str(getattr(erro, "reason", erro))[:80] + ")")
    try:
        return json.loads(texto) if texto.strip() else None
    except ValueError:
        raise ErroHA("O endereço respondeu, mas não parece ser o Home Assistant.")


def verificar(url, token):
    resposta = _pedir(url, token, "/api/")
    if not isinstance(resposta, dict) or "message" not in resposta:
        raise ErroHA("O endereço respondeu, mas não parece ser o Home Assistant.")
    config = _pedir(url, token, "/api/config")
    config = config if isinstance(config, dict) else {}
    return {"versao": config.get("version", ""), "casa": config.get("location_name", ""),
            "url": url}


def _estados():
    url, token = _credenciais()
    estados = _pedir(url, token, "/api/states", tempo=15)
    if not isinstance(estados, list):
        raise ErroHA("Resposta inesperada do Home Assistant.")
    return {e["entity_id"]: e for e in estados
            if isinstance(e, dict) and isinstance(e.get("entity_id"), str)}


def _dominio(entidade):
    return entidade.split(".", 1)[0]


def _sensivel_padrao(entidade, estado):
    atributos = (estado or {}).get("attributes") or {}
    nome = atributos.get("friendly_name", entidade)
    return (_dominio(entidade) in SENSIVEL_POR_DOMINIO
            or atributos.get("device_class") in SENSIVEL_CLASSE
            or bool(SENSIVEL_NOME.search(f"{nome} {entidade}")))


# ---------- the user's device list ----------

def sincronizar():
    """Imports the HA entities that can be controlled. New ones start disabled, with the HA
    name as the spoken name; the user's choices on known ones are kept. Entities that vanished
    from HA are dropped only if they were never customized."""
    estados = _estados()
    dados = _ler()
    lista = dados.setdefault("devices", {})
    for entidade, estado in estados.items():
        if _dominio(entidade) not in SERVICES:
            continue
        if entidade not in lista:
            nome = ((estado.get("attributes") or {}).get("friendly_name") or entidade)
            lista[entidade] = {"names": [str(nome)], "enabled": False,
                               "sensitive": _sensivel_padrao(entidade, estado)}
    for entidade in [e for e, d in lista.items() if e not in estados and not d.get("enabled")]:
        del lista[entidade]
    _gravar(dados)
    return listar(estados)


def listar(estados=None):
    """Device list for the panel: saved settings plus the live state (when HA answers)."""
    lista = _ler().get("devices", {})
    if estados is None:
        try:
            estados = _estados()
        except ErroHA:
            estados = {}
    saida = []
    for entidade, item in lista.items():
        estado = estados.get(entidade) or {}
        atributos = estado.get("attributes") or {}
        saida.append({"entity_id": entidade, "domain": _dominio(entidade),
                      "names": list(item.get("names") or [entidade]),
                      "friendly_name": atributos.get("friendly_name", ""),
                      "enabled": bool(item.get("enabled")), "sensitive": bool(item.get("sensitive")),
                      "state": estado.get("state", "?"),
                      "services": sorted(SERVICES.get(_dominio(entidade), ()))})
    saida.sort(key=lambda d: (not d["enabled"], d["domain"], d["names"][0].lower()))
    return saida


def gravar_dispositivos(itens):
    """Saves the panel's table: [{entity_id, names, enabled, sensitive}]."""
    dados = _ler()
    lista = dados.setdefault("devices", {})
    for item in itens if isinstance(itens, list) else []:
        entidade = str(item.get("entity_id", ""))
        if entidade not in lista:
            continue
        nomes = item.get("names")
        if isinstance(nomes, str):
            nomes = nomes.split(",")
        nomes = [" ".join(str(n).split())[:60] for n in (nomes or [])]
        nomes = [n for n in nomes if n][:6] or lista[entidade].get("names") or [entidade]
        lista[entidade] = {"names": nomes, "enabled": bool(item.get("enabled")),
                           "sensitive": bool(item.get("sensitive"))}
    _gravar(dados)


def achar(alvo):
    """Enabled entities that match a spoken name or an entity id. 0, 1 or several."""
    lista = {e: d for e, d in _ler().get("devices", {}).items() if d.get("enabled")}
    alvo = str(alvo or "").strip()
    if alvo in lista:
        return [alvo]
    pedido = simplificar(alvo)
    if not pedido:
        return []
    exato = [e for e, d in lista.items() if pedido in (simplificar(n) for n in d["names"])]
    if exato:
        return exato
    palavras = set(pedido.split())
    return [e for e, d in lista.items()
            if any(palavras <= set(simplificar(n).split()) for n in d["names"])]


def _nome(entidade):
    return (_ler().get("devices", {}).get(entidade, {}).get("names") or [entidade])[0]


def _comandos(dados):
    comandos = dados.get("commands")
    if not isinstance(comandos, list) and dados.get("target"):
        comandos = [{"target": dados.get("target"), "service": dados.get("service"),
                     "data": dados.get("data")}]
    return [c for c in comandos if isinstance(c, dict)][:MAX_COMANDOS] \
        if isinstance(comandos, list) else []


# ---------- what the assistant calls ----------

def motivo(dados):
    """"casa" when a command touches a sensitive entity; None otherwise (reading is free)."""
    if dados.get("action") != "run":
        return None
    lista = _ler().get("devices", {})
    for comando in _comandos(dados):
        for entidade in achar(comando.get("target")):
            if lista.get(entidade, {}).get("sensitive"):
                return "casa"
    return None


def descrever(dados):
    """Spoken form of what will be done, for the confirmation request."""
    partes = []
    for comando in _comandos(dados):
        achados = achar(comando.get("target"))
        nome = _nome(achados[0]) if len(achados) == 1 else str(comando.get("target"))
        verbo = FALA.get(str(comando.get("service")), str(comando.get("service")))
        partes.append(f"{verbo} {nome}")
    return " e ".join(partes) or "mexer na casa"


def _estado_curto(estado):
    if not estado:
        return "?"
    resumo = estado.get("state", "?")
    atributos = estado.get("attributes") or {}
    for chave, rotulo in (("brightness", "brilho"), ("volume_level", "volume"),
                          ("current_position", "posição"), ("temperature", "alvo"),
                          ("current_temperature", "agora"), ("source", "fonte")):
        if atributos.get(chave) is not None:
            resumo += f", {rotulo} {atributos[chave]}"
    return resumo


def _dados_validos(dados):
    if dados is None:
        return {}
    if not isinstance(dados, dict) or len(json.dumps(dados)) > MAX_DADOS:
        raise ErroHA("Os dados do comando são inválidos ou grandes demais.")
    if any(k in ("entity_id", "area_id", "device_id") for k in dados):
        raise ErroHA("Não envie entity_id em data: use o campo target.")
    return dados


def executar_um(entidade, servico, dados=None):
    """Calls one service on one enabled entity. Returns the new state, spoken-ready."""
    dominio = _dominio(entidade)
    if servico not in SERVICES.get(dominio, ()):
        raise ErroHA(f"Serviço não permitido: {dominio}.{servico}. Permitidos: "
                     + ", ".join(sorted(SERVICES.get(dominio, ()))))
    url, token = _credenciais()
    corpo = dict(_dados_validos(dados), entity_id=entidade)
    _pedir(url, token, f"/api/services/{dominio}/{servico}", corpo)
    try:
        return _estado_curto(_pedir(url, token, f"/api/states/{entidade}"))
    except ErroHA:
        return "feito"


def executar(dados):
    """Entry point of the MCP tool. `dados` is what the model sent."""
    acao = dados.get("action")
    if acao == "list":
        itens = [d for d in listar() if d["enabled"]]
        if not itens:
            return ("Nenhum dispositivo liberado. Peça para o dono abrir o painel da Nyx > "
                    "Conectores > Home Assistant e marcar os que a Nyx pode usar.")
        return "\n".join(f'{d["names"][0]} ({d["entity_id"]}): {d["state"]}'
                         + (" [sensível]" if d["sensitive"] else "")
                         + f' | serviços: {", ".join(d["services"])}' for d in itens)
    if acao == "state":
        achados = []
        for entidade in achar(dados.get("target")):
            achados.append(entidade)
        if not achados:
            return f"Não achei {dados.get('target')!r}. Use action=list para ver os nomes."
        estados = _estados()
        return "\n".join(f"{_nome(e)}: {_estado_curto(estados.get(e))}" for e in achados[:10])
    if acao != "run":
        raise ErroHA("action deve ser list, state ou run.")
    comandos = _comandos(dados)
    if not comandos:
        raise ErroHA("Faltou commands (lista de {target, service, data}).")
    saidas = []
    for comando in comandos:
        alvo = comando.get("target")
        achados = achar(alvo)
        if not achados:
            saidas.append(f"{alvo}: não achei esse dispositivo liberado (use action=list).")
        elif len(achados) > 1:
            saidas.append(f"{alvo}: vários combinam, pergunte qual: "
                          + "; ".join(_nome(e) for e in achados[:6]))
        else:
            try:
                novo = executar_um(achados[0], str(comando.get("service")), comando.get("data"))
                saidas.append(f"{_nome(achados[0])}: {comando.get('service')} feito, agora {novo}")
            except ErroHA as erro:
                saidas.append(f"{_nome(achados[0])}: {erro}")
    return "\n".join(saidas)


DESCRICAO = (
    "Controla a casa inteligente (Home Assistant). action=list mostra os dispositivos liberados "
    "e os serviços; action=state lê o estado de um (target); action=run executa commands, uma "
    "lista de {target, service, data}: target é o nome falado ou entity_id, service é o serviço "
    "do HA (turn_on, turn_off, toggle, volume_up, volume_set, media_pause, open_cover, lock...) "
    "e data são parâmetros opcionais (ex.: {\"brightness_pct\": 40}, {\"volume_level\": 0.3}). "
    "Pedidos compostos viram vários commands na mesma chamada. Só funciona com dispositivos "
    "liberados pelo dono no painel."
)
ESQUEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["list", "state", "run"]},
        "target": {"type": "string"},
        "commands": {"type": "array", "items": {
            "type": "object",
            "properties": {"target": {"type": "string"}, "service": {"type": "string"},
                           "data": {"type": "object"}},
            "required": ["target", "service"]}},
    },
    "required": ["action"],
}


def descricao_com_nomes():
    """Tool description plus the spoken names, so the model can act without listing first."""
    nomes = [d["names"][0] for d in listar({}) if d["enabled"]][:60]
    return DESCRICAO + (" Dispositivos liberados: " + "; ".join(nomes) + "." if nomes else "")


def servidor():
    from claude_agent_sdk import create_sdk_mcp_server, tool

    @tool("home", descricao_com_nomes(), ESQUEMA)
    async def home(argumentos):
        import asyncio
        try:
            saida = await asyncio.to_thread(executar, argumentos)
            return {"content": [{"type": "text", "text": saida}]}
        except ErroHA as erro:
            return {"content": [{"type": "text", "text": f"Falhou: {erro}"}], "is_error": True}
        except Exception as erro:
            logging.exception("home_assistant")
            return {"content": [{"type": "text", "text": f"Falhou: {erro}"}], "is_error": True}

    return create_sdk_mcp_server("home", tools=[home])


# ---------- finding HA on the network ----------

def _eh_ha(host, porta=PORTA):
    """True when host:port answers like Home Assistant (anonymous GET, nothing changes)."""
    try:
        with urllib.request.urlopen(f"http://{host}:{porta}/manifest.json", timeout=1.5) as r:
            return "Home Assistant" in r.read(4000).decode("utf-8", "replace")
    except (urllib.error.URLError, socket.timeout, OSError, ValueError):
        return False


def _prefixo_local():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))            # no packet is sent: only picks the interface
        ip = s.getsockname()[0]
        s.close()
        return ip.rsplit(".", 1)[0]
    except OSError:
        return None


def procurar():
    """Looks for HA on the home network: well-known names, then port 8123 on the local /24."""
    achados = []
    candidatos = ["homeassistant.local", "homeassistant"]
    prefixo = _prefixo_local()

    def testa(host):
        try:
            with socket.create_connection((host, PORTA), timeout=0.6):
                pass
        except OSError:
            return None
        return host if _eh_ha(host) else None

    if prefixo:
        candidatos += [f"{prefixo}.{i}" for i in range(1, 255)]
    with concurrent.futures.ThreadPoolExecutor(64) as pool:
        for host in pool.map(testa, candidatos):
            if host:
                achados.append(f"http://{host}:{PORTA}")
    return achados
