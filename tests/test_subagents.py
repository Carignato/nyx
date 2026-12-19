"""Offline checks of the subagents switch (spends no tokens)."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))
pasta = tempfile.mkdtemp(prefix="nyx-subtest-", dir="D:/testes")
os.environ["NYX_CONFIG"] = str(Path(pasta) / "config.json")
os.environ["NYX_PERMISSOES"] = str(Path(pasta) / "permissions.json")
os.environ.pop("NYX_SUBAGENTS", None)

import conversation as c  # noqa: E402
import subagents  # noqa: E402

assert not subagents.enabled()                                   # off by default
assert "Quando delegar" not in c.regras_da_conversa()
assert "DELEGACAO" not in c.regras_da_conversa()
Path(os.environ["NYX_CONFIG"]).write_text(json.dumps({"subagents": True}), encoding="utf-8")
assert subagents.enabled()
assert "Quando delegar" in c.regras_da_conversa()
agents = subagents.definitions()
assert {n: a.model for n, a in agents.items()} == {
    "codigo": "opus", "raciocinio": "opus", "integracoes": "sonnet"}
for name, agent in agents.items():           # least privilege: no phone, home, screen, browser
    assert not any(x in t for t in agent.tools for x in ("celular", "home", "screen", "nav"))
assert agents["integracoes"].background is False
assert subagents.blocks_background("Agent", {"run_in_background": True})
assert not subagents.blocks_background("Agent", {"prompt": "x"})
conversa = c.Conversa(None, None, None, c.Interruptor.__new__(c.Interruptor))
conversa.interruptor.disparou = __import__("threading").Event()
resp = asyncio.run(conversa.autorizar(
    {"tool_name": "Agent", "tool_input": {"run_in_background": True, "prompt": "x"}}, None, None))
assert resp["hookSpecificOutput"]["permissionDecision"] == "deny"
print("ok")
