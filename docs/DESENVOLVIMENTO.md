# Desenvolvimento

## Gerar o instalador

```powershell
powershell -ExecutionPolicy Bypass -File instalador\build.ps1
```

O arquivo sai em `dist\`. Publique-o em uma Release junto com o SHA-256 que o script
mostra.

## Estrutura

```
assistente/   voz, senha, conectores e ferramentas
celular/      pareamento e espelhamento com scrcpy
firecrawl/    conector Firecrawl com Obscura (patch, Compose, start e stop)
scripts/      instalação
instalador/   código do instalador .exe
assets/       logo
tests/        testes
guia/         imagem "o que falar" (HTML e PNG)
docs/         arquitetura e segurança
```

## Testes

Rode com o ambiente do assistente, a partir da raiz do projeto:

```powershell
assistente\venv\Scripts\python.exe tests\teste_seguranca.py    # sem rede
assistente\venv\Scripts\python.exe tests\teste_senha.py        # sem rede
assistente\venv\Scripts\python.exe tests\teste_nome.py         # sem rede
assistente\venv\Scripts\python.exe tests\teste_conectores.py   # usa o Obscura, se houver
assistente\venv\Scripts\python.exe tests\teste_mensagens.py    # lê o WhatsApp com NYX_TESTE_CONTATO
assistente\venv\Scripts\python.exe tests\ensaio_mensagens.py "pedido"  # o Claude usa as mensagens, sem voz (gasta tokens)
assistente\venv\Scripts\python.exe tests\test_gmail.py         # sem rede; com NYX_GMAIL lê a caixa de entrada
assistente\venv\Scripts\python.exe tests\teste_terminal.py     # sem rede
assistente\venv\Scripts\python.exe tests\teste_web.py          # usa rede, Obscura e Firecrawl
assistente\venv\Scripts\python.exe tests\teste_celular.py      # precisa do celular conectado
```

Em `teste_web.py` e `teste_celular.py`, o argumento `real` faz pedidos ao Claude e gasta
tokens.

## Limitações

- Só Windows.
- "Nyx" não é uma palavra em português, então o chamado usa um som próximo. Em testes com
  vozes sintetizadas, "Olá Nyx" foi reconhecido em 10 de 15 tentativas, e houve 4 disparos
  falsos em 135 outras frases. Ainda não foi medido com voz humana. O nome Nyx é fixo, então
  não dá para trocá-lo se o chamado falhar muito.
- O texto digitado no celular sai sem acentos, e telas com vídeo podem não ser lidas.
- O patch do Firecrawl vale para o commit fixado em `firecrawl/setup.sh`.
- O Obscura ignora o proxy por contexto do Playwright; por isso o Compose o inicia com
  `--proxy` apontando para o filtro de rede interna do Firecrawl.

Voltar ao [README](../README.md).
