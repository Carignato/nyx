"""Um único PowerShell escondido, reaproveitado em todos os comandos da conversa."""
import asyncio
import base64
import subprocess
import uuid
from pathlib import Path

LIMITE_SAIDA = 6000       # caracteres devolvidos ao Claude (economia de tokens)
ESPERA = 90               # segundos por comando

DESCRICAO = """Executa um comando no PowerShell do Windows. A sessão é sempre a mesma e já
está aberta: variáveis, módulos e pasta atual continuam entre as chamadas. Não use
"powershell -Command" nem abra outro terminal. command = comando; description = frase em
português, começando com verbo no infinitivo, dizendo o que o comando faz."""

ESQUEMA = {
    "type": "object",
    "properties": {"command": {"type": "string"}, "description": {"type": "string"}},
    "required": ["command", "description"],
}

PREPARO = ("$ProgressPreference='SilentlyContinue'; $ConfirmPreference='None'; "
           "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
           "$OutputEncoding=[Console]::OutputEncoding")


class Terminal:
    def __init__(self):
        self.processo = None
        self.trava = asyncio.Lock()

    async def abrir(self):
        if self.processo and self.processo.returncode is None:
            return
        self.processo = await asyncio.create_subprocess_exec(
            "powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", "-",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT, cwd=Path.home(), limit=2 ** 22,
            creationflags=subprocess.CREATE_NO_WINDOW)
        await self._enviar(PREPARO)

    async def _enviar(self, linha):
        """Manda uma linha e lê até a marca de fim."""
        marca = f"FIM-{uuid.uuid4().hex}"
        self.processo.stdin.write(f"{linha}\nWrite-Output '{marca}'\n".encode("utf-8"))
        await self.processo.stdin.drain()
        saida, tamanho = [], 0
        while True:
            bruto = await self.processo.stdout.readline()
            if not bruto:
                raise RuntimeError("o PowerShell fechou\n" + "".join(saida)[-1000:])
            texto = bruto.decode("utf-8", "replace")
            if texto.strip() == marca:
                return "".join(saida).strip()
            if tamanho < LIMITE_SAIDA:
                saida.append(texto[:LIMITE_SAIDA - tamanho])
                tamanho += len(texto)
                if tamanho >= LIMITE_SAIDA:
                    saida.append("\n[saída cortada]")

    async def executar(self, comando, espera=ESPERA):
        # Base64 permite comandos de várias linhas numa linha só.
        codigo = base64.b64encode(comando.encode("utf-8")).decode("ascii")
        linha = ("try { . ([ScriptBlock]::Create([Text.Encoding]::UTF8.GetString("
                 f"[Convert]::FromBase64String('{codigo}')))) 2>&1 | Out-String -Stream "
                 "-Width 200 } catch { \"ERRO: $_\" }")
        async with self.trava:
            await self.abrir()
            try:
                return await asyncio.wait_for(self._enviar(linha), espera)
            except BaseException:
                # Travou, fechou ou foi interrompido: a próxima chamada abre outro.
                self.fechar()
                raise

    def fechar(self):
        if self.processo and self.processo.returncode is None:
            self.processo.kill()
        self.processo = None

    def servidor(self):
        from claude_agent_sdk import create_sdk_mcp_server, tool

        @tool("powershell", DESCRICAO, ESQUEMA)
        async def powershell(argumentos):
            try:
                saida = await self.executar(argumentos["command"])
                return {"content": [{"type": "text", "text": saida or "Feito, sem saída."}]}
            except asyncio.TimeoutError:
                erro = f"passou de {ESPERA} segundos e foi encerrado"
            except Exception as falha:
                erro = str(falha)
            return {"content": [{"type": "text", "text": f"Falhou: {erro}"}], "is_error": True}

        return create_sdk_mcp_server("ps", tools=[powershell])
