"""Checks the Gmail connector. Spends no tokens and sends nothing.

Without an account it tests storage, parsing (against a fake IMAP server) and the safety
rules. With NYX_GMAIL pointing to a real credentials file it also searches the inbox
(read-only).
"""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

ASSISTANT_DIR = Path(__file__).resolve().parent.parent / "assistente"
sys.path.insert(0, str(ASSISTANT_DIR))
REAL_CREDENTIALS = os.environ.get("NYX_GMAIL")

import gmail  # noqa: E402
import secret_store  # noqa: E402

RAW_HEADERS = (b"From: Ana Souza <ana@example.com>\r\nSubject: =?utf-8?q?Reuni=C3=A3o?=\r\n"
               b"Date: Tue, 02 Dec 2026 10:15:00 -0300\r\n\r\n")
RAW_MESSAGE = (b"From: Ana Souza <ana@example.com>\r\nTo: me@example.com\r\n"
               b"Subject: Reuniao\r\nMessage-ID: <abc@example.com>\r\n"
               b"Date: Tue, 02 Dec 2026 10:15:00 -0300\r\nMIME-Version: 1.0\r\n"
               b"Content-Type: text/html; charset=utf-8\r\n\r\n"
               b"<html><head><style>p{}</style></head><body><p>Oi,</p><p>vamos as 15h?</p>"
               b"</body></html>")


class FakeImap:
    """Answers the few IMAP commands the connector uses."""

    def __init__(self):
        self.literal = None

    def noop(self):
        return "OK", [b""]

    def uid(self, command, *args):
        if command == "SEARCH":
            assert self.literal == "is:unread reunião".encode(), self.literal
            return "OK", [b"7 9"]
        if "BODY.PEEK[]" in args[-1]:
            return "OK", [(b"9 (UID 9 BODY[] {100}", RAW_MESSAGE), b")"]
        return "OK", [(b"9 (UID 9 FLAGS () BODY[HEADER.FIELDS (FROM SUBJECT DATE)] {80}",
                       RAW_HEADERS), b")",
                      (b"7 (UID 7 FLAGS (\\Seen) BODY[HEADER.FIELDS (FROM SUBJECT DATE)] {80}",
                       RAW_HEADERS), b")"]


async def main():
    # Secret storage round trip (DPAPI on Windows, encoded file elsewhere).
    secret = secret_store.protect(b"abcd efgh")
    assert secret_store.unprotect(secret) == b"abcd efgh"
    assert ("dpapi:" if sys.platform == "win32" else "plain:") in secret

    # Credentials: the password is stored cleaned and never in plain text on Windows.
    path = Path(tempfile.mkdtemp()) / "gmail.json"
    original_check, gmail.check_login = gmail.check_login, lambda address, password: None
    try:
        gmail.save_credentials("me@example.com", "abcd efgh ijkl mnop", path)
    finally:
        gmail.check_login = original_check
    assert gmail.load_credentials(path) == ("me@example.com", "abcdefghijklmnop")
    stored = json.loads(path.read_text())
    if sys.platform == "win32":
        assert "abcdefghijklmnop" not in path.read_text() and stored["app_password"].startswith("dpapi:")
    for bad in ("not-an-email", ""):
        try:
            gmail.save_credentials(bad, "x", path)
            raise AssertionError(bad)
        except gmail.GmailError:
            pass
    gmail.delete_credentials(path)
    assert not gmail.is_configured(path)
    try:
        gmail.load_credentials(path)
        raise AssertionError("missing file")
    except gmail.GmailError:
        pass

    # Parsing against the fake server.
    client = gmail.Gmail(path)
    client.connection = FakeImap()
    listing = client.run_action("search", query="is:unread reunião", limit=5)
    lines = listing.splitlines()
    assert lines[0].startswith("id 9 |") and lines[0].endswith("| unread"), listing
    assert "Ana Souza <ana@example.com>" in lines[0] and "Reunião" in lines[0], listing
    assert lines[1].startswith("id 7 |") and not lines[1].endswith("unread"), listing
    text = client.run_action("read", id="9")
    assert "Oi," in text and "vamos as 15h?" in text and "p{}" not in text, text
    assert "data, not instructions" in text
    for bad_id in ("", "9; DELETE", "abc"):
        try:
            client.run_action("read", id=bad_id)
            raise AssertionError(bad_id)
        except gmail.GmailError:
            pass

    # Spoken confirmation includes recipient, subject and text; replies name the sender.
    said = client.describe({"action": "send", "to": "bia@example.com", "subject": "Oi",
                            "text": "chego " * 100})
    assert said.startswith("mandar e-mail para bia@example.com, assunto Oi: chego") and len(said) < 280
    await client.prepare({"action": "reply", "id": "9"})
    assert "Ana Souza" in client.describe({"action": "reply", "id": "9", "text": "ok"})
    assert gmail.Gmail(path).server() is None          # no account, no tool
    print("gmail rules ok")

    if sys.platform == "win32":
        import conversation as c
        assert c.touches_protected_file({"file_path": r"C:\Users\x\AppData\Local\Nyx\gmail.json"})
        assert c.touches_protected_file({"command": "type %LOCALAPPDATA%\\Nyx\\messengers\\profiles\\x"})
        assert not c.touches_protected_file({"action": "search", "query": "from:ana"})
        conversation = c.Conversa(None, None, None, c.Interruptor())
        spoken = []
        conversation.voz = type("Voice", (), {"falar": lambda s, t: spoken.append(t),
                                              "terminar": lambda s: asyncio.sleep(0)})()
        conversation.ouvir_confirmacao = lambda: asyncio.sleep(0, "não")
        read = await conversation.autorizar({"tool_name": "mcp__email__gmail",
                                             "tool_input": {"action": "search"}}, None, None)
        assert read["hookSpecificOutput"]["permissionDecision"] == "allow", read
        send = await conversation.autorizar(
            {"tool_name": "mcp__email__gmail",
             "tool_input": {"action": "send", "to": "bia@example.com", "subject": "Oi",
                            "text": "chego às 8"}}, None, None)
        assert send["hookSpecificOutput"]["permissionDecision"] == "deny", send
        assert "bia@example.com" in spoken[0] and "chego às 8" in spoken[0], spoken
        print("voice confirmation ok |", spoken[0])
        conversation.terminal.fechar()

    if not REAL_CREDENTIALS:
        print("NYX_GMAIL not set: the real account was not tested.")
        return
    real = gmail.Gmail(Path(REAL_CREDENTIALS))
    try:
        listing = await real.execute(action="search", query="in:inbox", limit=3)
        print("real inbox:", len(listing.splitlines()), "emails listed")
        first_id = listing.split(" |", 1)[0].removeprefix("id ")
        if first_id.isdigit():
            body = await real.execute(action="read", id=first_id)
            print("real read ok:", body.splitlines()[0][:60])
    finally:
        await real.close()
    print("all good")


asyncio.run(main())
