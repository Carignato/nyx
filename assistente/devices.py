"""Devices the Nyx can cast to: the saved list, network search, online check and choosing one
by the name the user said.

Kinds:
- "chromecast": Chromecast, Google TV, Android TV with Cast (mDNS _googlecast._tcp).
- "dlna": TVs and boxes that are UPnP/DLNA MediaRenderers (SSDP).
- "browser": a phone (Android or iPhone) paired once through the hub page
  https://<PC>:8766/watch; it receives while that page is open (WebSocket to call_server.py).

The list is %LOCALAPPDATA%\\Nyx\\devices.json (no secrets: a paired phone's key is derived
from the hub token, see media_link.device_key):
    {"devices": [{"id", "name", "kind", "model", "found_name", "host", "port", "location",
                  "control", "service", "added", "last_seen"}], "last": "<id>"}
"name" is what the user calls it (the panel can rename it); a new search never overwrites it.
"""
import json
import os
import re
import secrets
import socket
import time
import unicodedata
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

KINDS = {"chromecast": "Chromecast / Google TV", "dlna": "TV (DLNA)",
         "browser": "Celular (navegador)"}
CHROMECAST_TYPE = "_googlecast._tcp.local."
PROBE_SECONDS = 2
SEARCH_SECONDS = 3
NAME_LIMIT = 40

# Words that say which kind, not which device.
TV_WORDS = {"tv", "tvs", "televisao", "televisor", "tela", "smart", "smarttv", "chromecast",
            "googletv"}
PHONE_WORDS = {"celular", "telefone", "smartphone", "fone", "cel"}
FILLER = {"a", "o", "as", "os", "na", "no", "nas", "nos", "da", "do", "das", "dos", "de", "minha",
          "meu", "para", "pra", "pro", "em", "the", "my", "to", "on", "transmitir", "transmite",
          "manda", "mandar", "coloca", "colocar", "poe", "por"}


def path():
    return Path(os.environ.get("LOCALAPPDATA", "")) / "Nyx" / "devices.json"


def simple(text):
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]+", " ", text.lower()).split()


def now_text():
    return datetime.now().isoformat(timespec="seconds")


def clean_name(name):
    name = re.sub(r"[\x00-\x1f<>\"`]+", "", str(name or "")).strip()
    return re.sub(r"\s+", " ", name)[:NAME_LIMIT]


# ---------- the saved list ----------

def load():
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("devices"), list):
            return data
    except (OSError, ValueError):
        pass
    return migrate()


def migrate():
    """First run: the TV used before (cast.json "last") becomes the first item."""
    data = {"devices": [], "last": ""}
    try:
        old = json.loads((path().parent / "cast.json").read_text(encoding="utf-8")).get("last")
    except (OSError, ValueError, AttributeError):
        old = None
    if isinstance(old, dict) and old.get("id") and old.get("kind") in ("dlna", "chromecast"):
        item = {k: old[k] for k in ("id", "name", "kind", "control", "service") if k in old}
        item.update(found_name=item.get("name", ""), added=now_text(), last_seen="")
        data["devices"].append(item)
    return data


def save(data):
    path().parent.mkdir(parents=True, exist_ok=True)
    temporary = path().with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, path())


def find(data, device_id):
    return next((d for d in data["devices"] if d.get("id") == device_id), None)


def merge(data, found):
    """Adds what a search found and refreshes addresses; keeps the user's names."""
    for item in found:
        known = find(data, item["id"])
        if known is None:
            item = dict(item, found_name=item["name"], added=now_text(), last_seen=now_text())
            item["name"] = unique_name(data, item["name"])
            data["devices"].append(item)
        else:
            name = known["name"]
            known.update({k: v for k, v in item.items() if k != "name"})
            known.update(name=name, found_name=item["name"], last_seen=now_text())
    return data


def unique_name(data, name, skip=""):
    name = clean_name(name) or "Aparelho"
    taken = {simple_key(d["name"]) for d in data["devices"] if d.get("id") != skip}
    if simple_key(name) not in taken:
        return name
    n = 2
    while simple_key(f"{name} {n}") in taken:
        n += 1
    return f"{name} {n}"


def simple_key(name):
    return " ".join(simple(name))


def rename(data, device_id, name):
    item = find(data, device_id)
    if item is None:
        raise KeyError("aparelho não está na lista")
    name = clean_name(name)
    if not name:
        raise ValueError("dê um nome ao aparelho")
    if simple_key(name) in {simple_key(d["name"]) for d in data["devices"] if d["id"] != device_id}:
        raise ValueError("já existe um aparelho com esse nome")
    item["name"] = name
    return item


def remove(data, device_id):
    before = len(data["devices"])
    data["devices"] = [d for d in data["devices"] if d.get("id") != device_id]
    if data.get("last") == device_id:
        data["last"] = ""
    return len(data["devices"]) < before


def add_phone(data, name):
    """A phone paired through the hub page. Returns the new item."""
    name = clean_name(name)
    if not name:
        raise ValueError("dê um nome ao celular")
    item = {"id": "phone-" + secrets.token_hex(8), "kind": "browser",
            "name": unique_name(data, name), "found_name": name, "model": "",
            "added": now_text(), "last_seen": now_text()}
    data["devices"].append(item)
    return item


# ---------- searching the network ----------

def chromecast_from_service(properties, addresses, port):
    """One _googlecast._tcp answer (its TXT record) -> device, or None.
    TXT keys: id (UUID without dashes), fn (friendly name), md (model)."""
    text = {}
    for key, value in (properties or {}).items():
        key = key.decode("utf-8", "replace") if isinstance(key, bytes) else str(key)
        value = value.decode("utf-8", "replace") if isinstance(value, bytes) else (value or "")
        text[key.lower()] = value
    if not text.get("id") or not text.get("fn") or not addresses:
        return None
    try:
        device_id = str(uuid.UUID(text["id"]))
    except ValueError:
        return None
    return {"kind": "chromecast", "id": device_id, "name": text["fn"], "model": text.get("md", ""),
            "host": addresses[0], "port": int(port or 8009)}


def search_chromecast(local_ip=None, seconds=SEARCH_SECONDS):
    """Chromecasts that answer mDNS now (zeroconf, installed with pychromecast)."""
    try:
        from zeroconf import ServiceBrowser, Zeroconf
    except ImportError:
        return []
    import cast
    cast._bloqueado(urlopen)
    names = []
    zc = Zeroconf(interfaces=[local_ip]) if local_ip else Zeroconf()
    try:
        class Listener:
            def add_service(self, _zc, kind, name):
                names.append((kind, name))

            def update_service(self, _zc, kind, name):
                pass

            def remove_service(self, _zc, kind, name):
                pass

        browser = ServiceBrowser(zc, CHROMECAST_TYPE, Listener())
        time.sleep(seconds)
        browser.cancel()
        found = []
        for kind, name in dict.fromkeys(names):
            info = zc.get_service_info(kind, name, timeout=1500)
            if info is None:
                continue
            item = chromecast_from_service(info.properties, info.parsed_addresses(), info.port)
            if item and all(f["id"] != item["id"] for f in found):
                found.append(item)
        return found
    finally:
        zc.close()


def search(local_ip=None, seconds=SEARCH_SECONDS):
    """Every receiver that answers now (DLNA and Chromecast, in parallel). Phones are paired,
    not searched."""
    import cast

    def dlna():
        found = cast.descobrir_dlna(local_ip, seconds)
        for item in found:
            item["host"] = urlsplit(item.get("location", "")).hostname or ""
        return found

    found = []
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(dlna), pool.submit(search_chromecast, local_ip, seconds)]
        for job in jobs:
            try:
                found += job.result()
            except cast.CastError:
                raise
            except Exception:
                continue
    return found


# ---------- online now ----------

def probe(item, phones_online=(), opener=urlopen, connect=socket.create_connection):
    """True when the device answers now. Short timeouts: the panel and the voice wait."""
    kind = item.get("kind")
    if kind == "browser":
        return item.get("id") in set(phones_online)
    try:
        if kind == "dlna" and item.get("location"):
            with opener(item["location"], timeout=PROBE_SECONDS) as answer:
                return answer.status == 200
        if kind == "dlna" and item.get("control"):
            parts = urlsplit(item["control"])
            connect((parts.hostname, parts.port or 80), PROBE_SECONDS).close()
            return True
        if kind == "chromecast" and item.get("host"):
            connect((item["host"], int(item.get("port") or 8009)), PROBE_SECONDS).close()
            return True
    except Exception:
        return False
    return False


def check_online(data, phones_online=(), opener=urlopen, connect=socket.create_connection):
    """{id: online} for every device, probed in parallel; updates last_seen in data."""
    items = data["devices"]
    if not items:
        return {}
    with ThreadPoolExecutor(min(8, len(items))) as pool:
        states = list(pool.map(lambda d: probe(d, phones_online, opener, connect), items))
    online = {}
    for item, on in zip(items, states):
        online[item["id"]] = on
        if on:
            item["last_seen"] = now_text()
    return online


def listing(data, online):
    """What the panel shows (no addresses)."""
    return [{"id": d["id"], "name": d["name"], "kind": d["kind"],
             "kind_label": KINDS.get(d["kind"], d["kind"]), "model": d.get("model", ""),
             "online": bool(online.get(d["id"])), "last_seen": d.get("last_seen", "")}
            for d in data["devices"]]


# ---------- choosing by name ----------

def wanted(spoken):
    """(kinds or None, name words) from what the user said."""
    words = simple(spoken)
    kinds = None
    if any(w in TV_WORDS for w in words):
        kinds = {"chromecast"} if "chromecast" in words else {"chromecast", "dlna"}
    if any(w in PHONE_WORDS for w in words):
        kinds = (kinds or set()) | {"browser"}
    names = [w for w in words if w not in TV_WORDS | PHONE_WORDS | FILLER]
    return kinds, names


def matches(item, names):
    tokens = simple(f"{item['name']} {item.get('found_name', '')} {item.get('model', '')}")
    return all(any(t.startswith(n) for t in tokens) for n in names)


def resolve(data, spoken, online):
    """{"device": item} or {"reason": none|not_found|offline|ambiguous, "candidates": [...]}.
    online = {id: bool}. Among several matches, the only one online wins; two online: ask."""
    items = data["devices"]
    if not items:
        return {"reason": "none", "candidates": []}
    kinds, names = wanted(spoken)
    found = [d for d in items if (kinds is None or d["kind"] in kinds) and matches(d, names)]
    if not found and kinds and names:          # "TV Sala" for a DLNA box named only "Sala"
        found = [d for d in items if matches(d, names)]
    if not found:
        return {"reason": "not_found", "candidates": []}
    exact = [d for d in found if simple_key(d["name"]) == " ".join(simple(spoken))]
    if len(exact) == 1:
        found = exact
    on = [d for d in found if online.get(d["id"])]
    if len(found) == 1:
        return {"device": found[0]} if on else {"reason": "offline", "candidates": found}
    if len(on) == 1:
        return {"device": on[0]}
    if not on:
        return {"reason": "offline", "candidates": found}
    return {"reason": "ambiguous", "candidates": on}


def _names(items):
    names = [d["name"] for d in items]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " e " + names[-1]


PANEL = "Painel da Nyx > Stremio > Dispositivos"


def offline_hint(item):
    if item["kind"] == "browser":
        return (f"{item['name']} não está conectado. Abra a página da Nyx no celular (o atalho "
                "ou o endereço que aparece no painel) e deixe a página aberta.")
    return (f"{item['name']} não respondeu. Veja se está ligada e no mesmo Wi-Fi do PC. Se ela "
            f"mudou de rede, procure novos dispositivos no painel ({PANEL}).")


def message(result, spoken, data):
    """What the Nyx says when resolve found no single device."""
    reason, candidates = result.get("reason"), result.get("candidates") or []
    if reason == "none":
        return ("Ainda não conheço nenhum aparelho para transmitir. No PC, abra o "
                f"{PANEL} e clique em Procurar dispositivos na rede; para um celular, "
                "clique em Parear celular.")
    if reason == "not_found":
        known = _names(data["devices"])
        return (f"Não achei {spoken or 'esse aparelho'} na lista. Conheço: {known}. Se for um "
                f"aparelho novo, procure novos dispositivos no painel ({PANEL}).")
    if reason == "offline":
        if len(candidates) == 1:
            return offline_hint(candidates[0])
        return (f"Nenhum deles respondeu agora ({_names(candidates)}). Veja se estão ligados e "
                "no mesmo Wi-Fi do PC; o celular precisa estar com a página da Nyx aberta.")
    if reason == "ambiguous":
        return f"Tenho mais de um: {_names(candidates)}. Em qual?"
    return "Não consegui escolher o aparelho."
