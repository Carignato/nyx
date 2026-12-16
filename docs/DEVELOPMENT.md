# Desenvolvimento

## Gerar o instalador

```powershell
powershell -ExecutionPolicy Bypass -File installer\build.ps1
```

O arquivo sai em `dist\`. Publique-o em uma Release junto com o SHA-256 que o script
mostra.

## Estrutura

```
assistente/   voz, senha, conectores e ferramentas
phone/        pareamento e espelhamento com scrcpy
firecrawl/    conector Firecrawl com Obscura (patch, Compose, start e stop)
scripts/      instalação
installer/   código do instalador .exe
assets/       logo
tests/        testes
guide/         imagem "o que falar" (HTML e PNG)
docs/         arquitetura e segurança
```

## Testes

Rode com o ambiente do assistente, a partir da raiz do projeto:

```powershell
assistente\venv\Scripts\python.exe tests\test_security.py    # sem rede
assistente\venv\Scripts\python.exe tests\test_password.py        # sem rede
assistente\venv\Scripts\python.exe tests\test_name.py         # sem rede
assistente\venv\Scripts\python.exe tests\test_attention.py    # sem rede; --mic testa o corte no microfone real
assistente\venv\Scripts\python.exe tests\test_wake.py         # sem rede; "Olá Nyx" e "Hi Nyx" com áudio sintetizado
assistente\venv\Scripts\python.exe tests\test_call.py         # sem rede; quem pode ligar pelo celular
assistente\venv\Scripts\python.exe tests\test_home_assistant.py  # sem rede; usa um Home Assistant falso local
assistente\venv\Scripts\python.exe tests\test_connectors.py   # usa o Obscura, se houver
assistente\venv\Scripts\python.exe tests\test_messages.py    # lê o WhatsApp com NYX_TESTE_CONTATO
assistente\venv\Scripts\python.exe tests\try_messages.py "pedido"  # o Claude usa as mensagens, sem voz (gasta tokens)
assistente\venv\Scripts\python.exe tests\test_persona.py     # sem rede; montagem das instruções e escolha de modelo
assistente\venv\Scripts\python.exe tests\try_persona.py [--antes]  # conversas de exemplo por texto (gasta tokens)
assistente\venv\Scripts\python.exe tests\test_gmail.py         # sem rede; com NYX_GMAIL lê a caixa de entrada
assistente\venv\Scripts\python.exe tests\test_terminal.py     # sem rede
assistente\venv\Scripts\python.exe tests\test_stremio.py      # sem rede (fontes, pasta de trabalho, endereço antigo do celular (8787) só apontando para o hub); "links" confere os manifests e o link do instalador; "live" busca no Stremio aberto, sem tocar
assistente\venv\Scripts\python.exe tests\test_cast.py         # sem rede: transmitir para a TV (SSDP, SOAP e Chromecast falsos; NYX_CAST_OFF=1 bloqueia qualquer envio real)
assistente\venv\Scripts\python.exe tests\test_devices.py      # sem rede: lista de aparelhos, escolha pelo nome, links assinados, proxy com Range (11470 falso), pareamento e WebSocket do celular
assistente\venv\Scripts\python.exe tests\test_chat.py         # chat sem Claude: senha, bloqueio, confirmação, pare
assistente\venv\Scripts\python.exe tests\test_web.py          # usa rede, Obscura e Firecrawl
assistente\venv\Scripts\python.exe tests\test_phone.py      # precisa do celular conectado
assistente\venv\Scripts\python.exe tests\test_phone_link.py # estados da conexão, com adb falso
```

Em `test_web.py` e `test_phone.py`, o argumento `real` faz pedidos ao Claude e gasta
tokens.

## Limitações

- Só Windows.
- "Nyx" não é uma palavra em português, então o chamado usa um som próximo. Em testes com
  vozes sintetizadas, "Olá Nyx" foi reconhecido em 10 de 15 tentativas, e houve 4 disparos
  falsos em 135 outras frases. Ainda não foi medido com voz humana. O nome Nyx é fixo, então
  não dá para trocá-lo se o chamado falhar muito.
- "Hi Nyx" usa um segundo modelo Vosk, em inglês (`assistente\model-en`, cerca de 70 MB). Sem
  essa pasta só "Olá Nyx" funciona. Só foi testado com vozes sintetizadas (`test_wake.py`).
  "Hi Nick" soa igual e pode acordar a Nyx.
- Na conversa em inglês, os comandos locais (hora, tokens, modelo, pausa, modo jogo) e as
  respostas deles continuam em português.
- O texto digitado no celular sai sem acentos, e telas com vídeo podem não ser lidas.
- O patch do Firecrawl vale para o commit fixado em `firecrawl/setup.sh`.
- O Obscura ignora o proxy por contexto do Playwright; por isso o Compose o inicia com
  `--proxy` apontando para o filtro de rede interna do Firecrawl.

Voltar ao [README](../README.md).
