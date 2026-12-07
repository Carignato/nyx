"""Checks that the same PowerShell is reused and measures the time per command."""
import asyncio
import time

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))

from terminal import Terminal  # noqa: E402


async def main():
    t = Terminal()

    async def rodar(comando, espera=90):
        inicio = time.time()
        try:
            saida = await t.executar(comando, espera)
        except Exception as erro:
            saida = f"({type(erro).__name__})"
        print(f"{time.time() - inicio:5.2f}s {comando[:45]!r} -> {saida[:70]!r}")
        return saida

    primeiro = await rodar("$PID")
    await rodar("$x = 'ação'; Set-Location $env:TEMP")
    await rodar("\"$x em $(Get-Location)\"")
    await rodar("foreach ($n in 1..3) {\n  $n\n}")
    for _ in range(2):
        await rodar("(Get-ScheduledTask | Measure-Object).Count")
    await rodar("Get-Item C:\\nao-existe")
    await rodar("isto não é um comando (")
    await rodar("cmd /c echo nativo")
    assert await rodar("$PID") == primeiro, "abriu outro PowerShell"
    await rodar("Start-Sleep 5", espera=1)
    await rodar("'recuperou'")
    t.fechar()
    antigo = time.time()
    for _ in range(2):
        p = await asyncio.create_subprocess_exec(
            "powershell.exe", "-NoProfile", "-Command", "(Get-ScheduledTask).Count",
            stdout=asyncio.subprocess.DEVNULL)
        await p.wait()
    print(f"modo antigo, por consulta: {(time.time() - antigo) / 2:.2f}s")


asyncio.run(main())
