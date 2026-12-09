# Arquitetura

```
microfone → nyx.py (chamado, offline)
              └→ conversation.py (senha, Whisper, Claude Agent SDK, voz)
                    ├ ps        PowerShell persistente      terminal.py
                    ├ nav       Chrome por CDP (9333)       browser.py
                    ├ steam     links steam://              steam.py
                    ├ web       Obscura e Firecrawl         web.py
                    ├ celular   adb pela rede               phone.py
                    ├ mensagens WhatsApp/Teams/Facebook web  messages.py → messengers/
                    ├ email     Gmail por IMAP e SMTP        gmail.py, secret_store.py
                    └ extras    seus conectores MCP         connectors.py
```

As ferramentas que vêm no projeto são servidores MCP internos do SDK. Os conectores do
usuário vêm de `%LOCALAPPDATA%\Nyx\connectors.json`. O assistente usa
`strict_mcp_config=True`: MCPs configurados no Claude Code não chegam a ele. Sem
conectores extras, o contexto ficou entre 8 e 10 mil tokens nos testes.

## Fluxo de uma chamada

1. `nyx.py` ouve "Olá Nyx" (modelo Vosk em português) ou "Hi Nyx" (modelo em inglês, mesmo
   áudio) e abre o modo conversa, já pré-carregado, avisando o idioma (`ir pt` ou `ir en`). Se
   o modelo em português ouvir "olá", o inglês é ignorado. As frases fixas em inglês ficam em
   `english.py`.
2. Se houver senha cadastrada, o programa a pede (três tentativas).
3. A fala é transcrita localmente. Frases sem o nome dela, fora da janela curta depois da
   fala dela, são descartadas ali mesmo (`Conversa.para_mim`). Comandos simples (hora, parar,
   modelo, tokens) são respondidos sem chamar o Claude.
4. Antes de cada ferramenta, um hook decide se precisa de confirmação por voz.
5. A resposta é falada em fluxo. A conversa termina com "Tchau Nyx". Depois de 3 minutos sem
   falarem com ela, o microfone é fechado (`Conversa.cortar_microfone`, estado `mudo` da
   carinha) até o duplo clique na carinha ou Ctrl+Alt+M; Windows bloqueado ou 30 minutos
   cortado encerram a conversa.

## Mensagens

Cada serviço roda num Chrome sem janela (`channel="chrome"`) com perfil próprio, separado do
`chrome-profile` da ferramenta navegador. Uma trava de arquivo (`profiles/<serviço>.lock`)
impede que a conversa e o configurador abram a mesma sessão juntos, porque o Chrome do
Playwright não trava o perfil sozinho. A marca `profiles/<serviço>.connected` é gravada quando
o login dá certo e decide quais ferramentas entram na sessão. O WhatsApp é aberto enquanto
a saudação toca; com ele pronto, um envio leva de 0,2 a 1,2 segundo.

Os seletores das páginas ficam no topo de `messengers/<serviço>.py`. Os sites mudam o HTML
sem aviso; quando uma ação falhar, esse é o lugar de ajustar.

## Firecrawl com Obscura

```
Claude → API do Firecrawl (127.0.0.1:3002) → playwright-service → Obscura (CDP) → site
                                              └ filtro de rede interna (127.0.0.1:3128)
```

O Obscura divide a rede do `playwright-service`, então a porta CDP não é publicada.

## Arquivos gerados em uso (não versionados)

| Arquivo | Conteúdo |
|---|---|
| `assistente/conversation.log` | última conversa, com o texto falado |
| `assistente/timings.jsonl` | tempos e trechos das falas, acumulados |
| `%LOCALAPPDATA%\Nyx\config.json` | tratamento (o nome do assistente é sempre Nyx) |
| `%LOCALAPPDATA%\Nyx\password.json` | resumo criptográfico da senha |
| `%LOCALAPPDATA%\Nyx\call_token.json` | chave de pareamento do outro ponto de entrada, criptografada (DPAPI) |
| `%LOCALAPPDATA%\Nyx\call_cert.pem`, `call_key.pem`, `call_cert.json` | certificado HTTPS da rede de casa; a chave é cifrada |
| `%LOCALAPPDATA%\Nyx\call.json` | se o acesso fora de casa está ligado |
| `assistente/call.log`, `call_autostart.log` | servidor do outro ponto de entrada |
| `%LOCALAPPDATA%\Nyx\chrome-profile` | perfil do navegador, com logins |
| `%LOCALAPPDATA%\Nyx\connectors.json` | seus conectores, talvez com chaves |
| `%LOCALAPPDATA%\Nyx\messengers\profiles` | sessões do WhatsApp, Teams e Facebook (são a credencial) |
| `%LOCALAPPDATA%\Nyx\gmail.json` | e-mail e senha de app do Gmail, criptografada (DPAPI) |
