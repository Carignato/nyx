# Arquitetura

```
microfone → nyx.py (chamado, offline)
              └→ conversa.py (senha, Whisper, Claude Agent SDK, voz)
                    ├ ps        PowerShell persistente      terminal.py
                    ├ nav       Chrome por CDP (9333)       navegador.py
                    ├ steam     links steam://              steam.py
                    ├ web       Obscura e Firecrawl         web.py
                    ├ celular   adb pela rede               celular.py
                    └ extras    seus conectores MCP         conectores.py
```

As ferramentas que vêm no projeto são servidores MCP internos do SDK. Os conectores do
usuário vêm de `%LOCALAPPDATA%\Nyx\conectores.json`. O assistente usa
`strict_mcp_config=True`: MCPs configurados no Claude Code não chegam a ele. Sem
conectores extras, o contexto ficou entre 8 e 10 mil tokens nos testes.

## Fluxo de uma chamada

1. `nyx.py` ouve "Olá Nyx" com o Vosk e abre o modo conversa, já pré-carregado.
2. Se houver senha cadastrada, o programa a pede (três tentativas).
3. A fala é transcrita localmente. Comandos simples (hora, parar, modelo, tokens) são
   respondidos sem chamar o Claude.
4. Antes de cada ferramenta, um hook decide se precisa de confirmação por voz.
5. A resposta é falada em fluxo. A conversa termina com "Tchau Nyx" ou por silêncio.

## Firecrawl com Obscura

```
Claude → API do Firecrawl (127.0.0.1:3002) → playwright-service → Obscura (CDP) → site
                                              └ filtro de rede interna (127.0.0.1:3128)
```

O Obscura divide a rede do `playwright-service`, então a porta CDP não é publicada.

## Arquivos gerados em uso (não versionados)

| Arquivo | Conteúdo |
|---|---|
| `assistente/conversa.log` | última conversa, com o texto falado |
| `assistente/tempos.jsonl` | tempos e trechos das falas, acumulados |
| `%LOCALAPPDATA%\Nyx\config.json` | nome do assistente e seu tratamento |
| `%LOCALAPPDATA%\Nyx\senha.json` | resumo criptográfico da senha |
| `%LOCALAPPDATA%\Nyx\perfil-chrome` | perfil do navegador, com logins |
| `%LOCALAPPDATA%\Nyx\conectores.json` | seus conectores, talvez com chaves |
