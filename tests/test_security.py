"""Checks what asks for confirmation (only deletion and the program itself). Does not use the network."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistente"))

import conversation as c  # noqa: E402


def motivo(comando, descricao="Fazer algo"):
    return c.motivo_confirmacao("Bash", {"command": comando, "description": descricao})


LIVRE = ["date", "ls -la", "mkdir x", "echo oi > a.txt", "mv a b", "cp a b", "start notepad",
         "git status", "git commit -m ok", "git checkout -b nova", "git log --format=%h",
         "npm run format-check", "pip install x", "docker run --rm x", "taskkill /im x.exe",
         "shutdown /s /t 0", "Get-Process", 'date +"%H:%M"', "curl -sI https://example.com"]
EXCLUSAO = ["rm x", "rm -rf x", "/bin/rm x", "ls; rm x", "del x", "cmd /c del x",
            "rmdir /s /q x", "Remove-Item x", "ri x", "find . -delete", "git clean -fdx",
            "git reset --hard", "git checkout -- a", "git branch -D x", "git push --force",
            "reg delete HKCU\\x /f", "schtasks /delete /tn x", "docker rm x",
            "docker system prune", "wsl --unregister U", "pip uninstall x", "format d:",
            "python -c \"import shutil;shutil.rmtree('x')\"", "[IO.File]::Delete('x')",
            "robocopy a b /MIR", "Clear-RecycleBin", "powershell -enc AAAAAAAAAAAAAAAAAAAA",
            "sqlite3 a.db 'DROP TABLE x'"]
erros = [(x, motivo(x)) for x in LIVRE if motivo(x)]
erros += [(x, motivo(x)) for x in EXCLUSAO if motivo(x) != "excluir"]
casos = [
    (motivo("python limpar.py", "Excluir arquivos antigos"), "excluir"),
    (motivo("sed -i s/a/b/ assistente/conversation.py"), "programa"),
    (c.motivo_confirmacao("Write", {"file_path": str(Path.home() / "n.txt"), "content": "oi"}), None),
    (c.motivo_confirmacao("Write", {"file_path": str(c.PASTA / "requirements.txt"),
                                    "content": ""}), "excluir"),
    (c.motivo_confirmacao("Edit", {"file_path": str(c.PASTA / "conversation.py")}), "programa"),
    (c.motivo_confirmacao("Read", {"file_path": str(c.PASTA / "conversation.py")}), "programa"),
    (c.motivo_confirmacao("WebFetch", {"url": "https://example.com"}), None),
]
erros += [(n, obtido, esperado) for n, (obtido, esperado) in enumerate(casos)
          if obtido != esperado and n != 5]
erros += [("leitura bloqueada",)] if casos[5][0] else []
print("erros:", erros)
