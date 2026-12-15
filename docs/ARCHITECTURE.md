# Arquitetura

```
microfone → nyx.py (chamado, offline)
              └→ conversation.py (senha, Whisper, Claude Agent SDK, voz)
                    ├ ps        PowerShell persistente      terminal.py
                    ├ nav       Chrome por CDP (9333)       browser.py
                    ├ steam     links steam://              steam.py
                    ├ stremio   Stremio por CDP (9336/9335)  stremio.py (se o Stremio estiver instalado)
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
   Enquanto espera o chamado, a conversa pré-carregada (`conversation.py --espera`) já deixa as
   vozes Kokoro carregadas e a sessão do Claude aberta, com as ferramentas (`Preparo`). No
   chamado ela só reaproveita: o `nyx.log` registra "Pronta para ouvir X s após o gatilho". Se
   regras, perfil, conectores ou contas mudarem depois da pré-carga, a sessão é aberta de novo
   no chamado. O `nyx.py` refaz a pré-carga em segundo plano quando o código muda, quando o
   processo cai ou a cada 6 horas. Custo com a Nyx parada: cerca de 550 MB a mais de memória
   (vozes e o processo `claude.exe`), com CPU perto de zero.
2. Se houver senha cadastrada, o programa a pede (três tentativas).
3. A fala é transcrita localmente. Frases sem o nome dela, fora da janela curta depois da
   fala dela, são descartadas ali mesmo (`Conversa.para_mim`). Comandos simples (hora, parar,
   modelo, tokens) são respondidos sem chamar o Claude.
4. Antes de cada ferramenta, um hook decide se precisa de confirmação por voz.
5. A resposta é falada em fluxo. A conversa termina com "Tchau Nyx". Depois de 3 minutos sem
   falarem com ela, o microfone é fechado (`Conversa.cortar_microfone`, estado `mudo` da
   carinha) até o duplo clique na carinha ou Ctrl+Alt+M; Windows bloqueado ou 30 minutos
   cortado encerram a conversa.

## Personalidade e instruções

As instruções da conversa são montadas por `regras_da_conversa()` em `conversation.py`, nesta
ordem:

| Arquivo | Assunto |
|---|---|
| `persona/personality.md` | quem ela é: crítica, curiosa, opina e discorda com motivo |
| `persona/conversation.md` | conversa contínua e estilo adaptado (papo, ideias, planejamento, execução) |
| `persona/initiative.md` | quando contribuir sem ser chamada e quando perguntar (pouco) |
| `persona/technical_partner.md` | postura de colega técnica: questionar necessidade, custo e alternativas |
| `persona/speech_style.md` | fala para voz: tamanho da resposta, confirmações variadas, idioma |
| `voice_rules.md` | execução, ferramentas, segurança e o pedido para o Claude Code |

No fim entram o perfil de `about_me.md` (no lugar de `{SOBRE_MIM}`) e as regras do painel.
Mudar `persona/` pelo terminal ou pelas ferramentas de arquivo pede confirmação, como o resto do
programa.

Modelo por fala (`escolher_nivel`): pedidos comuns vão ao Haiku; opinião, ideia, decisão e
planejamento ("o que você acha", "vale a pena", "tô pensando em", "vou migrar...") vão ao
Sonnet com esforço médio, e a discussão continua no Sonnet até um pedido rápido (abrir,
fechar...). Código e depuração vão ao Sonnet com esforço alto.

Continuidade: a conversa inteira fica na mesma sessão do Claude. Quando o contexto passa de
60 mil tokens, uma sessão leve (Haiku, sem ferramentas) resume as falas trocadas (assunto,
decisões, dúvidas em aberto) e o resumo entra no primeiro pedido da sessão nova. Pedido à
própria sessão, a personalidade tratava o resumo como injeção e recusava. Nada é guardado
entre conversas.

Frases curtas que não passam pelo Claude ou que ele costuma usar ("Feito.", "Prontinho.",
"Deixa comigo.", "All set.") ficam gravadas em `assistente/phrases` e tocam sem esperar a
síntese. A frase antes da primeira ferramenta varia e nunca repete a anterior.

## Mensagens

Cada serviço roda num Chrome sem janela (`channel="chrome"`) com perfil próprio, separado do
`chrome-profile` da ferramenta navegador. Uma trava de arquivo (`profiles/<serviço>.lock`)
impede que a conversa e o configurador abram a mesma sessão juntos, porque o Chrome do
Playwright não trava o perfil sozinho. A marca `profiles/<serviço>.connected` é gravada quando
o login dá certo e decide quais ferramentas entram na sessão. O WhatsApp é aberto enquanto
a saudação toca; com ele pronto, um envio leva de 0,2 a 1,2 segundo.

Os seletores das páginas ficam no topo de `messengers/<serviço>.py`. Os sites mudam o HTML
sem aviso; quando uma ação falhar, esse é o lugar de ajustar.

## Chat por texto

`assistente/chat_server.py` (127.0.0.1:8767) é um processo à parte, aberto sob demanda pelo
painel (Conversa > Chat por texto), pelo menu da carinha ou pelo celular. A conversa é a mesma
classe `Conversa` da voz, com texto no lugar do microfone e do alto-falante: mesmas ferramentas,
regras, tabela de permissões, arquivos protegidos e "pare". Cada frase dela vira um balão no
chat; o pedido de confirmação vira os botões Confirmo / Não (ou "confirmo" escrito).

- Uma sessão do Claude só para o chat, aberta quando o processo sobe (e de novo quando uma
  janela aparece depois de ela ter sido fechada). A primeira resposta não espera a sessão.
- Voz e texto nunca dividem a sessão. Enquanto houver conversa por voz (`state.txt` diferente
  de dormindo, pausada ou erro), as mensagens do chat esperam ela acabar: a voz tem prioridade.
  Se a voz for chamada no meio de uma resposta do chat, as duas seguem em processos separados;
  uma ferramenta que só aceita um uso por vez (perfil dos mensageiros) recusa o segundo.
- Regras, permissões ou contas mudaram: a próxima mensagem abre uma sessão nova com o resumo
  do fio. 30 minutos sem mensagens fecham a sessão; 5 minutos sem nenhuma janela aberta
  encerram o processo. Um `.py` novo reinicia o servidor na próxima abertura, se estiver ocioso.
- O logo da Nyx (`assets/logo.png`/`logo.ico`) vai como favicon e manifest (`/chat-icon.png`,
  `/favicon.ico`, `/chat.webmanifest`, sem login): a janela `--app` mostra a onça no título, na
  barra de tarefas (botão próprio, separado do Edge) e no Alt+Tab.
- PC: janela do Edge em modo app (`--app`, perfil `%LOCALAPPDATA%\Nyx\chat-window`) aberta com
  um ingresso de uso único. Celular: `call_server.py` serve `chat.html` em `/chat` e repassa
  `/chat/api/*` ao chat.
- Histórico só na memória do processo, compartilhado entre PC e celular. Log em
  `assistente/chat.log`.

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
| `assistente/call.log`, `call_autostart.log` | servidor do outro ponto de entrada |
| `%LOCALAPPDATA%\Nyx\chrome-profile` | perfil do navegador, com logins |
| `%LOCALAPPDATA%\Nyx\connectors.json` | seus conectores, talvez com chaves |
| `%LOCALAPPDATA%\Nyx\messengers\profiles` | sessões do WhatsApp, Teams e Facebook (são a credencial) |
| `%LOCALAPPDATA%\Nyx\gmail.json` | e-mail e senha de app do Gmail, criptografada (DPAPI) |
