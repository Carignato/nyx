"""Two-finger pinch on the phone, to zoom in or out.

Android's "input" command only moves one finger. The scrcpy server, already installed with
scrcpy, injects multi-touch events: it is pushed to the phone, used for one gesture with video
and audio off, and removed.
"""
import asyncio
import contextlib
import re
import secrets
import struct
import subprocess

from phone import ferramenta, run_adb

JAR = "/data/local/tmp/nyx-scrcpy-server.jar"
DOWN, UP, MOVE = 0, 1, 2
STEPS = 20


def touch(action, finger, x, y, width, height):
    """scrcpy control message "inject touch event"."""
    return struct.pack(">BBqiiHHHII", 2, action, finger, x, y, width, height,
                       0 if action == UP else 0xFFFF, 0, 0)


def gesture(zoom_in, x, y, width, height):
    """Messages of one pinch around (x, y): fingers move apart to zoom in, together to zoom out."""
    short = min(width, height)
    near, far = short // 12, int(short * 0.38)
    start, end = (near, far) if zoom_in else (far, near)

    def at(action, finger, distance):
        side = -1 if finger == 1 else 1
        # Diagonal fingers, kept inside the screen.
        px = min(width - 2, max(1, x + side * distance * 7 // 10))
        py = min(height - 2, max(1, y + side * distance * 7 // 10))
        return touch(action, finger, px, py, width, height)

    moves = [start + (end - start) * step // STEPS for step in range(1, STEPS + 1)]
    return [at(DOWN, 1, start), at(DOWN, 2, start),
            *(at(MOVE, finger, d) for d in moves for finger in (1, 2)),
            at(UP, 2, end), at(UP, 1, end)]


def version():
    found = re.search(r"v(\d+(?:\.\d+)+)$", ferramenta("adb.exe").parent.name)
    if not found:
        raise RuntimeError("não sei a versão do scrcpy instalado")
    return found.group(1)


async def adb(serial, *arguments):
    code, text = await run_adb("-s", serial, *arguments, timeout=20)
    if code:
        raise RuntimeError(text.splitlines()[-1] if text else "o adb falhou")
    return text


async def open_control(port):
    """Socket to the server. The forwarded port accepts before the server is up: waits its byte."""
    for _ in range(50):
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        if await asyncio.wait_for(reader.read(1), 5):
            return writer
        writer.close()
        await asyncio.sleep(0.1)
    raise RuntimeError("o gesto não iniciou no celular")


async def pinch(serial, zoom_in, x, y, width, height):
    scid = f"{secrets.randbelow(0x7FFFFFFF):08x}"
    await adb(serial, "push", str(ferramenta("scrcpy-server")), JAR)
    port = int((await adb(serial, "forward", "tcp:0", f"localabstract:scrcpy_{scid}")).split()[-1])
    server = None
    try:
        server = subprocess.Popen(
            [str(ferramenta("adb.exe")), "-s", serial, "shell",
             f"CLASSPATH={JAR} app_process / com.genymobile.scrcpy.Server {version()} "
             f"scid={scid} log_level=warn video=false audio=false control=true "
             "tunnel_forward=true cleanup=false power_on=false clipboard_autosync=false"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        writer = await open_control(port)
        for message in gesture(zoom_in, x, y, width, height):
            writer.write(message)
            await writer.drain()
            await asyncio.sleep(0.015)
        await asyncio.sleep(0.4)           # lets the server inject before the socket closes
        writer.close()
    finally:
        if server:
            try:
                await asyncio.to_thread(server.wait, 5)
            except subprocess.TimeoutExpired:
                server.kill()
        with contextlib.suppress(RuntimeError):
            await adb(serial, "forward", "--remove", f"tcp:{port}")
            await adb(serial, "shell", f"rm -f {JAR}")
