"""Translator on 127.0.0.1: Claude Code's Messages API on one side, NVIDIA's chat completions on
the other. It runs as a thread of the conversation process and only answers who has its token.

Only what Claude Code needs: text and tool calls, streamed. The model is always the one chosen
in the Painel, whatever name claude.exe sends. Reasoning is never passed on (it would be spoken).
Headers, bodies and the key are never logged.
"""
import hmac
import json
import logging
import secrets
import threading
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import ai_engine

UPSTREAM = ai_engine.BASE_URL          # tests point it at a local fake
MAX_OUTPUT = 16384
TIMEOUT = 120
NO_IMAGE = ("[Imagem omitida: o modelo atual só lê texto. Diga isso ao usuário ou use uma "
            "ferramenta que devolva texto.]")
# Lines Claude Code adds to the system prompt that would tell another model it is Claude.
_IDENTITY = ("x-anthropic-billing-header", "You are a Claude", "You are Claude Code")

last_status = None                     # last failed request (0 = no connection); None after a good one
_server = None
_lock = threading.Lock()


# ---------- request: Anthropic -> OpenAI ----------

def _text(content):
    """Plain text of a string or of a list of blocks."""
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        kind = block.get("type")
        if kind == "text":
            parts.append(block.get("text", ""))
        elif kind == "image":
            parts.append(NO_IMAGE)
        elif kind == "document":
            source = block.get("source") or {}
            parts.append(source.get("data", "") if source.get("type") == "text" else NO_IMAGE)
    return "\n".join(p for p in parts if p)


def _system(system):
    blocks = [{"type": "text", "text": system}] if isinstance(system, str) else system or []
    return "\n\n".join(b.get("text", "") for b in blocks
                       if not (b.get("text", "").startswith(_IDENTITY)
                               and len(b.get("text", "")) < 300))


def short_name(name):
    """OpenAI-style APIs accept up to 64 characters in a function name."""
    if len(name) <= 64:
        return name
    return name[:55] + "_" + uuid.uuid5(uuid.NAMESPACE_OID, name).hex[:8]


def translate(body, model):
    """(chat completions request, {name sent: original tool name})."""
    messages = []
    system = _system(body.get("system"))
    if system:
        messages.append({"role": "system", "content": system})
    for message in body.get("messages", []):
        role, content = message.get("role"), message.get("content")
        if role == "assistant":
            blocks = [] if isinstance(content, str) else content or []
            calls = [{"id": b.get("id"), "type": "function",
                      "function": {"name": short_name(b.get("name", "")),
                                   "arguments": json.dumps(b.get("input") or {},
                                                           ensure_ascii=False)}}
                     for b in blocks if b.get("type") == "tool_use"]
            text = _text(content)
            if text or calls:
                item = {"role": "assistant", "content": text}
                if calls:
                    item["tool_calls"] = calls
                messages.append(item)
            continue
        if isinstance(content, list):
            # Tool results must come right after the call, before any other text.
            for block in content:
                if block.get("type") == "tool_result":
                    result = _text(block.get("content")) or "(sem saída)"
                    if block.get("is_error"):
                        result = "ERRO: " + result
                    messages.append({"role": "tool", "tool_call_id": block.get("tool_use_id"),
                                     "content": result})
        text = _text(content)
        if text:
            messages.append({"role": "user", "content": text})

    names, tools = {}, []
    for tool in body.get("tools") or []:
        if "input_schema" not in tool:      # server tools (web search) only exist at Anthropic
            continue
        names[short_name(tool["name"])] = tool["name"]
        tools.append({"type": "function",
                      "function": {"name": short_name(tool["name"]),
                                   "description": tool.get("description", ""),
                                   "parameters": tool["input_schema"]}})

    effort = (body.get("output_config") or {}).get("effort")
    request = {"model": model, "messages": messages, "stream": True,
               "stream_options": {"include_usage": True},
               "max_tokens": min(int(body.get("max_tokens") or MAX_OUTPUT), MAX_OUTPUT),
               # Thinking delays the voice: only when a high effort was asked.
               "chat_template_kwargs": {"enable_thinking": effort in ("high", "xhigh", "max")}}
    if body.get("temperature") is not None:
        request["temperature"] = body["temperature"]
    if tools:
        request["tools"] = tools
        choice = (body.get("tool_choice") or {})
        if choice.get("type") == "tool":
            request["tool_choice"] = {"type": "function",
                                      "function": {"name": short_name(choice.get("name", ""))}}
        else:
            request["tool_choice"] = {"any": "required", "none": "none"}.get(choice.get("type"),
                                                                             "auto")
    return request, names


# ---------- answer: OpenAI -> Anthropic ----------

class ThinkFilter:
    """Drops <think>...</think> that some templates leave inside the text, even split in pieces."""
    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self):
        self.buffer, self.thinking = "", False

    def feed(self, piece, last=False):
        self.buffer += piece
        out = []
        while True:
            tag = self.CLOSE if self.thinking else self.OPEN
            at = self.buffer.find(tag)
            stray = -1 if self.thinking else self.buffer.find(self.CLOSE)
            if stray >= 0 and (at < 0 or stray < at):     # a closing tag nobody opened
                out.append(self.buffer[:stray])
                self.buffer = self.buffer[stray + len(self.CLOSE):].lstrip("\n")
                continue
            if at >= 0:
                if not self.thinking:
                    out.append(self.buffer[:at])
                self.buffer = self.buffer[at + len(tag):].lstrip("\n")
                self.thinking = not self.thinking
                continue
            break
        keep = 0
        if not last:                                      # a tag may be arriving
            for tag in (self.OPEN, self.CLOSE):
                for size in range(len(tag) - 1, keep, -1):
                    if self.buffer.endswith(tag[:size]):
                        keep = size
                        break
        ready = self.buffer[:len(self.buffer) - keep]
        self.buffer = self.buffer[len(self.buffer) - keep:]
        if not self.thinking:
            out.append(ready)
        return "".join(out)


def events(lines, model, names):
    """Turns the upstream SSE lines into (event name, data) pairs of the Messages API."""
    message = {"id": "msg_" + uuid.uuid4().hex, "type": "message", "role": "assistant",
               "model": model, "content": [], "stop_reason": None, "stop_sequence": None,
               "usage": {"input_tokens": 0, "output_tokens": 0}}
    yield "message_start", {"type": "message_start", "message": message}
    think, calls, usage, finish = ThinkFilter(), {}, {}, None
    index, open_text = 0, False

    def text_events(piece):
        nonlocal open_text
        if not piece or (not open_text and not piece.strip()):
            return
        if not open_text:
            open_text = True
            yield "content_block_start", {"type": "content_block_start", "index": index,
                                          "content_block": {"type": "text", "text": ""}}
        yield "content_block_delta", {"type": "content_block_delta", "index": index,
                                      "delta": {"type": "text_delta", "text": piece}}

    for line in lines:
        line = line.decode("utf-8", "replace").strip() if isinstance(line, bytes) else line.strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if payload == "[DONE]":
            break
        chunk = json.loads(payload)
        if chunk.get("error"):
            raise ValueError("error in the middle of the answer")
        usage = chunk.get("usage") or usage
        for choice in chunk.get("choices") or []:
            delta = choice.get("delta") or {}
            finish = choice.get("finish_reason") or finish
            # "reasoning_content"/"reasoning" are ignored on purpose.
            if delta.get("content"):
                yield from text_events(think.feed(delta["content"]))
            for call in delta.get("tool_calls") or []:
                item = calls.setdefault(call.get("index", 0),
                                        {"id": "", "name": "", "arguments": ""})
                function = call.get("function") or {}
                item["id"] = call.get("id") or item["id"]
                item["name"] += function.get("name") or ""
                item["arguments"] += function.get("arguments") or ""
    if finish is None:
        raise ValueError("the answer stopped before the end")
    yield from text_events(think.feed("", last=True))
    if open_text:
        yield "content_block_stop", {"type": "content_block_stop", "index": index}
        index += 1
    for _, item in sorted(calls.items()):
        arguments = item["arguments"] or "{}"
        # A cut or broken call must not run with empty arguments.
        if finish == "length" or not isinstance(json.loads(arguments), dict):
            raise ValueError("incomplete tool call")
        yield "content_block_start", {
            "type": "content_block_start", "index": index,
            "content_block": {"type": "tool_use", "id": item["id"] or "toolu_" + uuid.uuid4().hex,
                              "name": names.get(item["name"], item["name"]), "input": {}}}
        yield "content_block_delta", {
            "type": "content_block_delta", "index": index,
            "delta": {"type": "input_json_delta", "partial_json": arguments}}
        yield "content_block_stop", {"type": "content_block_stop", "index": index}
        index += 1
    cached = ((usage.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0
    stop = "tool_use" if calls else "max_tokens" if finish == "length" else "end_turn"
    yield "message_delta", {
        "type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
        "usage": {"input_tokens": max((usage.get("prompt_tokens") or 0) - cached, 0),
                  "cache_read_input_tokens": cached, "cache_creation_input_tokens": 0,
                  "output_tokens": usage.get("completion_tokens") or 0}}
    yield "message_stop", {"type": "message_stop"}


def collect(stream):
    """The whole message, for the requests made without streaming."""
    message, partial = None, {}
    for name, data in stream:
        if name == "message_start":
            message = data["message"]
        elif name == "content_block_start":
            message["content"].append(dict(data["content_block"]))
        elif name == "content_block_delta":
            delta = data["delta"]
            if delta["type"] == "text_delta":
                message["content"][data["index"]]["text"] += delta["text"]
            else:
                partial[data["index"]] = delta["partial_json"]
        elif name == "message_delta":
            message["stop_reason"] = data["delta"]["stop_reason"]
            message["usage"] = data["usage"]
    for index, arguments in partial.items():
        message["content"][index]["input"] = json.loads(arguments)
    return message


# ---------- server ----------

_TYPES = {400: "invalid_request_error", 401: "authentication_error", 403: "permission_error",
          404: "not_found_error", 429: "rate_limit_error"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, data):
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def fail(self, status, message):
        self.reply(status, {"type": "error",
                            "error": {"type": _TYPES.get(status, "api_error"), "message": message}})

    def do_HEAD(self):
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        given = self.headers.get("Authorization", "")
        if not hmac.compare_digest(given.encode(), f"Bearer {self.server.token}".encode()):
            return self.fail(401, "wrong token")
        path = self.path.split("?")[0]
        if path == "/v1/messages/count_tokens":
            return self.reply(200, {"input_tokens": len(body) // 4})
        if path != "/v1/messages":
            return self.fail(404, "not found")
        try:
            self.answer(json.loads(body))
        except (BrokenPipeError, ConnectionError):
            pass                        # "pare": claude.exe hung up, the upstream call closes too

    def upstream_failed(self, status):
        global last_status
        last_status = status
        logging.warning("NVIDIA: %s", ai_engine.error_text(status))
        self.fail(status or 502, ai_engine.error_text(status))

    def answer(self, body):
        global last_status
        settings, key = ai_engine.load(), ai_engine.api_key()
        if not key:
            return self.upstream_failed(401)
        request, names = translate(body, settings["model"])
        outgoing = urllib.request.Request(
            UPSTREAM + "/chat/completions", json.dumps(request).encode(),
            {"Content-Type": "application/json", "Accept": "text/event-stream",
             "Authorization": "Bearer " + key})
        try:
            upstream = urllib.request.urlopen(outgoing, timeout=TIMEOUT)
        except urllib.error.HTTPError as error:
            return self.upstream_failed(error.code)
        except OSError:
            return self.upstream_failed(0)
        with upstream:
            stream = events(upstream, settings["model"], names)
            if not body.get("stream"):
                try:
                    message = collect(stream)
                except (OSError, ValueError):
                    return self.upstream_failed(502)
                last_status = None
                return self.reply(200, message)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            try:
                for name, data in stream:
                    self.write_event(name, data)
                last_status = None
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                raise
            except (OSError, ValueError) as error:
                last_status = 502
                logging.warning("NVIDIA stream failed: %s", type(error).__name__)
                self.write_event("error", {"type": "error", "error": {
                    "type": "api_error", "message": ai_engine.error_text(502)}})

    def write_event(self, name, data):
        self.wfile.write(f"event: {name}\ndata: {json.dumps(data)}\n\n".encode())
        self.wfile.flush()


def start():
    """(address, token) of the translator of this process, started on first use."""
    global _server
    with _lock:
        if _server is None:
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            server.daemon_threads = True
            server.token = secrets.token_urlsafe(32)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            _server = server
    return f"http://127.0.0.1:{_server.server_address[1]}", _server.token
