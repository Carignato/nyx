"""Home Assistant connector against a fake HA server on localhost. No real network, no tokens."""
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ASSISTENTE = Path(__file__).resolve().parent.parent / "assistente"
PASTA = Path(tempfile.mkdtemp())
os.environ["NYX_HOME_ASSISTANT"] = str(PASTA / "home_assistant.json")
os.environ["NYX_PERMISSOES"] = str(PASTA / "permissions.json")
sys.path.insert(0, str(ASSISTENTE))

import home_assistant as ha  # noqa: E402
import permissions  # noqa: E402

TOKEN = "t" * 40
STATES = {
    "media_player.tv_samsung": {"state": "off", "attributes": {"friendly_name": "Samsung CU8000 50"}},
    "light.sala": {"state": "on", "attributes": {"friendly_name": "Luz da Sala", "brightness": 200}},
    "light.quarto": {"state": "off", "attributes": {"friendly_name": "Luz do Quarto"}},
    "lock.porta": {"state": "locked", "attributes": {"friendly_name": "Porta da Frente"}},
    "cover.garagem": {"state": "closed", "attributes": {"friendly_name": "Portão da Garagem"}},
    "sensor.temp": {"state": "21", "attributes": {"friendly_name": "Temperatura"}},
}
CHAMADAS = []


class Falso(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _ok(self):
        if self.headers.get("Authorization") != "Bearer " + TOKEN:
            self.send_response(401)
            self.end_headers()
            return False
        return True

    def _json(self, dado):
        corpo = json.dumps(dado).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        if self.path == "/manifest.json":
            return self._json({"name": "Home Assistant"})
        if not self._ok():
            return
        if self.path == "/api/":
            return self._json({"message": "API running."})
        if self.path == "/api/config":
            return self._json({"version": "2026.12.0", "location_name": "Casa"})
        if self.path == "/api/states":
            return self._json([dict(v, entity_id=k) for k, v in STATES.items()])
        if self.path.startswith("/api/states/"):
            k = self.path[len("/api/states/"):]
            return self._json(dict(STATES[k], entity_id=k)) if k in STATES else self.send_error(404)
        self.send_error(404)

    def do_POST(self):
        if not self._ok():
            return
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        dominio, servico = self.path.split("/")[3:5]
        CHAMADAS.append((dominio, servico, corpo))
        entidade = corpo["entity_id"]
        if servico in ("turn_on", "unlock"):
            STATES[entidade]["state"] = "on" if servico == "turn_on" else "unlocked"
        if servico == "turn_off":
            STATES[entidade]["state"] = "off"
        self._json([])


servidor = HTTPServer(("127.0.0.1", 0), Falso)
threading.Thread(target=servidor.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{servidor.server_port}"


def falha(funcao, trecho):
    try:
        funcao()
    except ha.ErroHA as erro:
        assert trecho in str(erro), str(erro)
        return
    raise AssertionError("deveria falhar: " + trecho)


# address and token
assert ha.normalizar_url("192.168.1.5") == "http://192.168.1.5:8123"
assert ha.normalizar_url("https://ha.exemplo.com/") == "https://ha.exemplo.com"
falha(lambda: ha.normalizar_url("ftp://x"), "inválido")
falha(lambda: ha.normalizar_url(""), "Digite")
assert not ha.configurado()
falha(lambda: ha.salvar_conexao(URL, "curto"), "incompleto")
falha(lambda: ha.salvar_conexao(URL, "x" * 40), "recusou o token")
info = ha.salvar_conexao(URL, TOKEN)
assert info["versao"] == "2026.12.0" and ha.configurado()
assert TOKEN not in ha.ARQUIVO.read_text(encoding="utf-8"), "token em texto puro no arquivo"
assert ha.procurar.__doc__ and ha._eh_ha("127.0.0.1", servidor.server_port)

# sync: only controllable domains, new ones disabled, sensitive by default for lock and gate
lista = {d["entity_id"]: d for d in ha.sincronizar()}
assert "sensor.temp" not in lista and len(lista) == 5, list(lista)
assert not any(d["enabled"] for d in lista.values())
assert lista["lock.porta"]["sensitive"] and lista["cover.garagem"]["sensitive"]
assert not lista["light.sala"]["sensitive"]
assert "turn_on" in lista["media_player.tv_samsung"]["services"]
assert "Nenhum dispositivo liberado" in ha.executar({"action": "list"})
assert ha.achar("luz da sala") == []                      # disabled: invisible to the model

# user choices
ha.gravar_dispositivos([
    {"entity_id": "media_player.tv_samsung", "names": "TV, televisão, tv da sala", "enabled": True,
     "sensitive": False},
    {"entity_id": "light.sala", "names": ["luz da sala"], "enabled": True, "sensitive": False},
    {"entity_id": "light.quarto", "names": ["luz do quarto"], "enabled": True, "sensitive": False},
    {"entity_id": "lock.porta", "names": ["porta da frente"], "enabled": True, "sensitive": True},
    {"entity_id": "inventada.x", "names": ["x"], "enabled": True, "sensitive": False},
])
assert "inventada.x" not in ha._ler()["devices"]
ha.sincronizar()                                           # keeps the choices
assert ha.achar("TV") == ["media_player.tv_samsung"] and ha.achar("televisão") == ["media_player.tv_samsung"]
assert ha.achar("Luz da Sala") == ["light.sala"] and ha.achar("light.quarto") == ["light.quarto"]
assert sorted(ha.achar("luz")) == ["light.quarto", "light.sala"]     # ambiguous: asks which
assert ha.achar("portao da garagem") == []                           # not enabled
assert "Samsung" not in ha.descricao_com_nomes() and "TV" in ha.descricao_com_nomes()

# reading and running
assert "luz da sala: on, brilho 200" in ha.executar({"action": "state", "target": "luz da sala"})
saida = ha.executar({"action": "run", "commands": [
    {"target": "TV", "service": "turn_on"},
    {"target": "luz da sala", "service": "turn_off"},
    {"target": "luz", "service": "turn_on"},
    {"target": "geladeira", "service": "turn_on"},
    {"target": "TV", "service": "volume_set", "data": {"volume_level": 0.3}},
    {"target": "TV", "service": "reboot"},
]})
assert CHAMADAS[0] == ("media_player", "turn_on", {"entity_id": "media_player.tv_samsung"}), CHAMADAS
assert CHAMADAS[1][:2] == ("light", "turn_off")
assert CHAMADAS[2] == ("media_player", "volume_set",
                       {"volume_level": 0.3, "entity_id": "media_player.tv_samsung"})
assert len(CHAMADAS) == 3, "ambiguous, unknown and forbidden calls must not reach HA"
assert "vários combinam" in saida and "não achei" in saida and "não permitido" in saida, saida
assert "TV: turn_on feito, agora on" in saida
falha(lambda: ha.executar_um("light.sala", "turn_on", {"entity_id": "lock.porta"}), "target")
falha(lambda: ha.executar_um("light.sala", "homeassistant", {}), "não permitido")
falha(lambda: ha.executar({"action": "run"}), "Faltou")

# sensitive: confirmation reason, spoken sentence, user's table in the Painel
pedido = {"action": "run", "commands": [{"target": "luz da sala", "service": "turn_off"},
                                         {"target": "porta da frente", "service": "unlock"}]}
assert ha.motivo(pedido) == "casa"
assert ha.motivo({"action": "run", "commands": [{"target": "luz da sala", "service": "turn_on"}]}) is None
assert ha.motivo({"action": "state", "target": "porta da frente"}) is None
assert ha.descrever(pedido) == "desligar luz da sala e destrancar porta da frente"
assert permissions.decisao("casa") == permissions.CONFIRMAR
permissions.gravar({"casa": "bloquear"})
assert permissions.decisao("casa") == permissions.BLOQUEAR

# simple form: one target
assert ha.motivo({"action": "run", "target": "porta da frente", "service": "unlock"}) == "casa"

# HA off / wrong token
servidor.shutdown()
servidor.server_close()
falha(lambda: ha.executar({"action": "state", "target": "TV"}), "Não consegui falar")
assert ha.listar()[0]["state"] == "?"                       # the panel still shows the saved list
ha.desconectar()
assert not ha.configurado() and ha._ler()["devices"]
falha(lambda: ha.executar({"action": "state", "target": "TV"}), "não está conectado")

# panel bridge
import panel_api  # noqa: E402
assert panel_api.cmd_ha_status()["conectado"] is False
assert panel_api.cmd_ha_dispositivos() == {"dispositivos": ha.listar()}

# voice integration
import conversation as c  # noqa: E402
assert c.atividade_de("mcp__home__home", {"action": "run"}) == "mexendo na casa"
assert "casa" in c.descrever("mcp__home__home", {}, "casa", "destrancar porta")
assert "sensível" in c.descrever("mcp__home__home", {}, "casa", "destrancar porta")
print("home_assistant: OK")
