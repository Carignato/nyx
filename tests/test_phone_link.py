"""Tests the connection states with a fake adb: no phone, network or tokens needed."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))
os.environ["NYX_PHONE_FILE"] = str(Path(tempfile.mkdtemp()) / "phone.json")

import phone  # noqa: E402

ADDRESS = "192.168.0.10:40000"


class FakeAdb:
    def __init__(self, connect_answer="", devices=(), announced=""):
        self.connect_answer, self.devices, self.announced = connect_answer, list(devices), announced
        self.calls = []

    async def run(self, *args, timeout=10):
        self.calls.append(args)
        if args[0] == "devices":
            return 0, "List of devices attached\n" + "\n".join(self.devices)
        if args[0] == "mdns":
            return 0, self.announced
        if args[0] == "connect":
            if not self.connect_answer:
                self.devices = [f"{args[1]}  device product:x model:Test_1 device:x"]
                return 0, f"connected to {args[1]}"
            return 0, self.connect_answer
        if args[0] == "pair":
            return 0, "Successfully paired to x" if args[2] == "123456" else "Failed: Wrong password"
        return 0, ""


def with_adb(**options):
    fake = FakeAdb(**options)
    phone.run_adb = fake.run
    return fake


async def nothing():
    pass


async def main():
    phone.start_server = nothing
    phone.ferramenta = lambda name: Path(name)

    with_adb()
    assert (await phone.link())["state"] == "disconnected"
    assert (await phone.link("192.168.0.10"))["state"] == "error"           # no port
    assert (await phone.pair(ADDRESS, "12"))["state"] == "error"
    assert (await phone.pair(ADDRESS, "000000"))["state"] == "error"
    with_adb(connect_answer="failed to connect to " + ADDRESS)
    assert (await phone.pair(ADDRESS, "123456"))["state"] == "paired"

    with_adb()
    result = await phone.link(ADDRESS)
    assert result["state"] == "connected" and result["model"] == "Test 1", result
    assert phone.load_memory()["address"] == ADDRESS

    fake = with_adb()                       # not announced on the network: uses the memory
    assert (await phone.link())["state"] == "connected"
    assert ("connect", ADDRESS) in fake.calls

    fake = with_adb(devices=[ADDRESS + " offline"])
    assert (await phone.link())["state"] == "connected"
    assert ("disconnect", ADDRESS) in fake.calls

    for output, words in (("cannot connect to x: recusou (10061)", "recusou"),
                          ("cannot connect to x: (10060)", "não respondeu"),
                          ("failed to connect to x", "não pareado")):
        with_adb(connect_answer=output)
        result = await phone.link()
        assert result["state"] == "paired" and words in result["message"], result
        assert (await phone.link(ADDRESS))["state"] == "error"

    with_adb(connect_answer="failed", devices=[ADDRESS + " unauthorized"])
    assert "autorizou" in (await phone.link())["message"]
    # QR code: the phone is not announced, so the known IP is searched for the pairing port.
    async def ports(ip, wanted, **_):
        assert ip == "192.168.0.10"
        return [41000] if wanted == phone.PORTS[0] else []

    phone.open_ports = ports
    fake = with_adb()

    async def run(*args, timeout=10):
        if args[0] == "pair":
            fake.calls.append(args)
            return 0, "Successfully paired to x"
        return await FakeAdb.run(fake, *args)

    phone.run_adb = run
    shown = []
    result = await phone.pair_by_qr(shown.append, wait=10)
    assert result["state"] == "connected", result
    assert any(call[:2] == ("pair", "192.168.0.10:41000") for call in fake.calls)
    assert len(shown[0]) == len(shown[0][0]) >= 21

    async def none(ip, wanted, **_):
        return []

    phone.open_ports = none
    with_adb()
    assert "QR" in (await phone.pair_by_qr(shown.append, wait=1))["message"]
    print("ok")


asyncio.run(main())
