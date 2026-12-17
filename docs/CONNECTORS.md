# Conectores

Um **conector** liga o Nyx a outro programa ou serviço e dá a ele novas habilidades. Os
conectores abaixo já vêm preparados. Todos são opcionais.

| Conector | O que acrescenta | Onde roda | Precisa de |
|---|---|---|---|
| **Obscura** | Ler páginas da web e listar links | No seu PC | Nada além do próprio Obscura |
| **Firecrawl** | Pesquisar na web e extrair texto limpo | No seu PC (Docker no WSL) | WSL, Docker e o Obscura |
| **Celular (scrcpy)** | Abrir apps, ler a tela, tocar e digitar no Android | PC e celular, pela rede local | Depuração por Wi-Fi |
| **Mensagens** | Ler e mandar mensagens no WhatsApp, Teams e Facebook Messenger | No seu PC (Chrome sem janela) | Google Chrome e sua conta em cada serviço |
| **Gmail** | Buscar, ler, enviar e responder e-mails | No seu PC, direto com o Gmail | Verificação em duas etapas e uma senha de app |
| **Casa inteligente (Home Assistant)** | Ligar e desligar luzes, TV, tomadas, portões por voz | Seu Home Assistant, pela rede local | Um HA funcionando e um token (veja `docs/HOME_ASSISTANT.md`) |

## Conector Obscura

O [Obscura](https://github.com/h4ckf0r0day/obscura) é um navegador sem janela, leve, que
abre a página, executa o JavaScript e devolve o texto. Não precisa do WSL.

- Instalação: marque no instalador ou rode
  `powershell -ExecutionPolicy Bypass -File scripts\install-obscura.ps1`
- Fale: "Lê a página [endereço] e resume".

## Conector Firecrawl

O [Firecrawl](https://github.com/firecrawl/firecrawl) é uma API que transforma sites em
texto limpo, pesquisa na web e percorre várias páginas. Aqui ele roda no seu PC e usa o
Obscura como navegador. Fica desligado até você pedir.

- Instalação: com WSL (Ubuntu 22.04) e Docker prontos, marque no instalador ou rode
  `bash setup.sh` no WSL, dentro da pasta `firecrawl`.
- Fale: "Pesquisa [assunto] no Firecrawl" ou "Desliga o Firecrawl".
- Se a distribuição não for `Ubuntu-22.04`, defina a variável de ambiente
  `NYX_WSL_DISTRO` no Windows. Desligar encerra a distribuição inteira, inclusive outros
  containers dela.

## Conector Celular (scrcpy)

Usa o `adb` que vem com o [scrcpy](https://github.com/Genymobile/scrcpy). A **depuração
por Wi-Fi** é um recurso do Android que deixa um computador pareado controlar o aparelho
pela rede local.

1. Instale: marque no instalador ou rode `winget install Genymobile.scrcpy`.
2. No celular, em **Sobre o telefone**, toque sete vezes no número da versão (em alguns
   aparelhos, "Versão do SO").
3. Em **Opções do desenvolvedor**, ligue a **Depuração por Wi-Fi**.
4. **Parear (só na primeira vez):** toque em **Parear dispositivo com código** e abra
   **Nyx > Parear celular** no menu Iniciar (ou **4. Celular** no Painel do Nyx). Copie o
   IP:porta e o código dessa janelinha e clique em **Parear**.
   **Ou por QR code:** clique em **QR code** e, no celular, toque em **Parear
   dispositivo com QR code**. O Nyx procura o celular pela rede (mDNS) e, se o roteador não
   repassar esse anúncio, testa as portas do IP já conhecido do celular. Sem nenhuma conexão
   anterior e sem mDNS, use o código de 6 números.
5. **Conectar:** se não conectar sozinho, digite o IP:porta do topo da tela **Depuração por
   Wi-Fi** (porta diferente da de pareamento) e clique em **Conectar**.
6. Em Xiaomi, se os toques forem recusados, ligue também **Depuração USB (Configurações de
   segurança)**.

A tela mostra o estado: **Conectado** (modelo e endereço), **Pareado, mas não conectado**,
**Desconectado** ou **Erro** (com o motivo e o que fazer), e se atualiza sozinha. O último
endereço que funcionou fica em `%LOCALAPPDATA%\Nyx\phone.json` e o Nyx o tenta de novo,
porque alguns aparelhos não se anunciam na rede. Se a porta mudar nesses aparelhos, digite o
endereço novo uma vez.

PC e celular precisam estar na mesma rede. Desligue a depuração quando não usar.

- Fale: "Quanto de bateria tem meu celular?" ou "No celular, abre o [app]".
- Antes de tocar em botões como enviar, pagar ou instalar, o Nyx pede "confirmo".

## Conector Mensagens (WhatsApp, Teams e Facebook Messenger)

O Nyx usa as versões web dos serviços num Chrome sem janela, com um perfil só para isso
(separado do navegador do assistente). Não há intermediários: nada passa por outro serviço
além do próprio WhatsApp, Microsoft ou Facebook.

1. Abra **Nyx > Conectar mensagens** no menu Iniciar (ou o botão no Painel do Nyx). O Nyx
   pode continuar ligado esperando o chamado; só não converse com ele enquanto usa a janela.
2. Clique em **Conectar** no serviço. Uma janela abre e você mesmo faz o login: QR code no
   WhatsApp (celular > Dispositivos conectados > Conectar dispositivo), conta Microsoft no
   Teams, e-mail e senha no Facebook. A senha não passa pelo Nyx nem pelo Claude.
3. Se quiser, mande uma mensagem de teste pela mesma janela.

- Fale: "Lê as últimas mensagens do grupo da família", "Quais conversas eu tenho no Teams?"
  ou "Manda no WhatsApp para a Ana: chego às oito".
- Antes de enviar, o Nyx repete o destinatário e o texto e espera "confirmo".
- Só os serviços conectados viram ferramentas, para não gastar tokens.
- A sessão fica em `%LOCALAPPDATA%\Nyx\mensageiros`. Quem copiar essa pasta entra nas suas
  contas. Para sair, use **Desconectar**; no WhatsApp, desconecte também pelo celular.
- Enquanto uma conversa com o Nyx estiver aberta, o configurador não consegue usar a
  sessão, e o contrário também vale.
- Automatizar esses sites vai contra os termos de uso deles e a conta pode ser sinalizada.
  Use com ritmo humano e nunca para envio em massa. No Teams da empresa, confira a política
  de TI.

## Conector Gmail

Fala direto com os servidores do Gmail (IMAP para ler, SMTP para enviar), sem intermediário
e sem biblioteca extra. A conta é ligada com uma **senha de app** do Google.

1. Na sua conta Google, ligue a verificação em duas etapas.
2. Abra **Nyx > Conectar mensagens**, clique em **Conectar** na linha do Gmail e
   use o botão que abre a página de senhas de app. Crie uma com o nome Nyx.
3. Cole o e-mail e a senha de app e clique em **Testar e salvar**.

- Fale: "Tenho e-mail novo?", "Lê o último e-mail da Ana" ou "Responde o e-mail da Ana
  dizendo que eu confirmo a reunião".
- Antes de enviar ou responder, o Nyx repete o destinatário, o assunto e o texto e espera
  "confirmo". Ler não marca o e-mail como lido.
- A senha de app fica em `%LOCALAPPDATA%\Nyx\gmail.json`, criptografada pelo Windows para o
  seu usuário. Ela não vai para o Claude, e o Nyx bloqueia qualquer ferramenta que tente
  abrir esse arquivo.
- Para sair, use **Desconectar** e apague a senha "Nyx" em
  [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
- A senha de app dá acesso a todo o e-mail da conta. Em contas do trabalho, o administrador
  pode ter bloqueado senhas de app.

## Conector Stremio (filmes e séries)

Ferramenta interna (`assistente/stremio.py`), ligada sozinha quando o app do Stremio está
instalado no PC (`%LOCALAPPDATA%\Programs\Stremio\stremio-runtime.exe`).

### Requisitos e primeira configuração

1. **Painel do Nyx > Conectores > Stremio**, aba **Stremio e addons**. Se o Stremio não estiver
   instalado, clique em **Instalar o Stremio**: a Nyx lê o link do instalador oficial em
   [stremio.com/downloads](https://www.stremio.com/downloads) (só aceita `https://dl.strem.io/`),
   baixa para `%TEMP%\Nyx\stremio-setup`, confere a assinatura digital (Authenticode válida, de
   *Smart Code OOD*, a empresa do Stremio) e só abre o instalador depois do seu **Sim**. Se a
   assinatura não conferir, o arquivo é apagado. O Stremio não vem dentro do instalador da Nyx.
2. Clique em **Entrar na conta do Stremio**: abre o Stremio Web no perfil do Edge da Nyx, já na
   tela de login. Entre com a sua conta (ou crie uma) e clique em **Atualizar**. Se o Edge pedir
   permissão para acessar outros apps do aparelho, permita: é o servidor de vídeo do Stremio
   (porta 11470). O painel mostra só "conta conectada" ou "sem conta": não lê o e-mail nem a
   chave da conta.
3. **Addons recomendados:** a Nyx foi testada com o Torrentio
   (`https://torrentio.strem.fun/configure`) e o FrostStream (`https://froststream.cc/`, que pede
   conta no site). A Nyx não traz nem instala addons de terceiros: se quiser, adicione no próprio
   Stremio. O painel lista só os que já vêm no Stremio (Cinemeta, YouTube, WatchHub, Public
   Domain Movies, OpenSubtitles v3, Local Files), em `assistente\stremio_addons.json`.
4. Opcional: **Recomendado: TorBox** mostra o passo a passo do serviço debrid (veja "TorBox
   (opcional)" abaixo).
5. Para ver em uma TV ou no celular, aba **Transmitir** > **Dispositivos e como conectar** (veja
   "Transmitir para TV e celular" abaixo).

### TorBox (opcional)

A Nyx funciona sem ele. O [TorBox](https://torbox.app/) é um serviço de terceiros, sem vínculo
com a Nyx. Os links desta seção não têm código de indicação.

**Por que recomendamos**

- O que já está no cache do TorBox começa mais rápido e trava menos (a sua internet continua
  contando).
- Nas fontes entregues pelo TorBox, o PC baixa por HTTPS dos servidores dele: quem participa da
  rede torrent é o TorBox e o seu IP não aparece lá. O TorBox vê e registra o seu IP
  ([política de privacidade](https://torbox.app/privacy)). Fontes sem TorBox (outros addons ou um
  Torrentio sem chave) continuam sendo torrent, se você escolher uma delas.

**Como funciona:** é um serviço "debrid". Ele baixa o torrent nos próprios servidores, guarda em
cache e entrega ao Stremio um link comum. O que não está no cache precisa ser baixado por ele
antes de tocar. O plano grátis tem limites (10 downloads por mês, um por vez, um a cada 24 horas,
até 10 GB) e, segundo a [página de planos](https://torbox.app/pricing), não libera API nem apps
de terceiros: **para o Stremio é preciso um plano pago** (o menor, Essential, era de US$ 3 por mês
em 16/12/2026; confira o preço atual na página).

**Como instalar**

1. Crie a conta em [torbox.app](https://torbox.app/) e assine um plano pago.
2. Nas configurações (Settings) do site, copie a sua chave de API.
3. No navegador, abra
   [torrentio.strem.fun/configure](https://torrentio.strem.fun/configure). Em **Debrid
   Provider** escolha **TorBox**, cole a chave em **API Key** e clique em **Install**. Instale na
   mesma conta do Stremio que a Nyx usa.
4. Se já havia um Torrentio sem chave, remova-o em Addons no Stremio, para não sobrarem fontes de
   torrent.
5. Peça um filme à Nyx e depois "quais fontes tem?": as do TorBox aparecem como link direto.

O addon do próprio TorBox para o Stremio foi desligado em 20/05/2026
([changelog, v8.4.4](https://api-docs.torbox.app/docs/changelog)): guias antigos que o usam não
funcionam mais.

**Cuidados:** a chave de API dá acesso à sua conta. Não dite para a Nyx, não publique e não
mostre o link de instalação, que a contém; se vazar, gere outra no site e reinstale o addon. O
serviço é de terceiros (preços e regras podem mudar) e você é responsável por usar apenas
conteúdo que tem direito de acessar.

### Pasta de trabalho

- Padrão: `<pasta de instalação da Nyx>\stremio\` (por exemplo
  `%LOCALAPPDATA%\Programs\Nyx\stremio\`), descoberta em tempo de execução a partir do próprio
  `assistente\stremio.py`, criada no primeiro uso, com `edge-profile\` (perfil do Edge da Nyx,
  sem sincronização e sem extensões) e `phone\` (`current.json` com o título atual, que é o que
  a Nyx transmite). O instalador só sobrescreve arquivos do programa; essa pasta continua lá nas
  atualizações.
- Outra pasta: só se estiver configurada em `folder` no `%LOCALAPPDATA%\Nyx\stremio.json`, por
  exemplo `{"folder": "E:\\minha-pasta-do-stremio"}`. Se ela tiver o layout auxiliar antigo
  (`perfil\`, `celular\servidor.py`, `celular\atual.json`), a Nyx usa do jeito antigo. Se a
  pasta configurada não existir, volta para o padrão.
- A versão 1.9.1 guardava em `%LOCALAPPDATA%\Nyx\stremio\`: no primeiro uso essa pasta é
  movida para o padrão (copiada, se o Edge estiver aberto), sem sobrescrever nada.
- O endereço antigo da página do celular (porta 8787, `assistente\stremio_phone\server.py`)
  só sobe se a página antiga já foi usada neste PC (`phone\config.json` existe) e agora só mostra
  "A página do celular mudou", com o link para a página nova do hub. Fica por uma versão; roda
  com o Python base do venv, nunca com um caminho fixo.

### Como funciona

- Controla o app do Stremio no PC pela porta de depuração 9336 (preferido, quando configurada)
  ou o Stremio Web no Edge pela 9335, com o perfil da pasta de trabalho. Nunca fecha nenhum
  dos dois.
- "Quero assistir X" abre o título: a ação `assistir` busca pelo nome em inglês, abre a página,
  lê as fontes dos links (seeds, tamanho, codec, áudio PT pelas bandeiras ou por "DUAL") e mostra
  a janela. **A Nyx não escolhe nem ordena fontes:** você clica na que quiser ou diz o número
  (ação `tocar`, que põe a legenda pedida e deixa pronto para transmitir). Se faltar temporada ou
  episódio, ela pergunta. "Veja se tem X" só informa.
- **Sem detalhes técnicos na fala:** as respostas de `assistir` e `tocar` vêm em duas partes:
  `PARA FALAR:` (frase curta, como "Abri Jogos Vorazes. Escolha a fonte na tela ou diga o
  número.") e `SÓ SE PEDIREM:` (lista de fontes ou a fonte tocada), usada só quando você pede a
  lista ou pergunta "que qualidade?". "Veja se tem X" responde só "Tem sim, quer que eu coloque?".
- **Todos os addons instalados:** a lista vem do próprio Stremio (`profile.addons` no
  localStorage; a chave da conta não é lida, e as configurações dos addons ficam só na memória).
  As fontes juntam os links da página do título e a resposta do recurso `stream` de cada addon que
  atende o tipo e o prefixo do id, em paralelo, com até 8 s por addon. Um addon que falha ou demora
  é ignorado e só o nome e o erro curto vão para `stremio.log`. A busca usa a página de busca do
  Stremio, que já reúne todos os catálogos com busca. Legendas: todos os addons de legenda
  instalados (OpenSubtitles v3 quando a lista não é conhecida). Addons do protocolo antigo, sem
  `manifest.json` no endereço, ficam de fora.
- Sem filtro nem ordenação: as fontes vêm na ordem do Stremio (as 10 primeiras são descritas),
  seguidas das que só os addons responderam, que valem só para o celular (ação `celular`). Link
  direto também vale no celular (convertido em HLS pelo servidor 11470 quando o navegador não
  toca o formato).
- Quando é a Nyx que abre o Stremio Web, a janela nasce fora da tela e minimizada, sem roubar o
  foco: busca, fontes e escolha acontecem escondidas. Ela só aparece (maximizada e na frente) na
  hora de você escolher a fonte ou de tocar no PC. Para o celular nada aparece: o vídeo vai pelo hub. Um
  Stremio que você já deixou aberto e visível não é escondido. O Edge sobe sem freio de segundo
  plano (`--disable-background-timer-throttling` e afins).
- Confere se tocou: o vídeo do player precisa andar em até 35 s. Erro de decodificação, 0 peers
  em duas leituras seguidas ou tempo esgotado: a Nyx avisa e você escolhe outra fonte.
- Tudo que toca no PC (por `assistir` ou `tocar`) vira o título atual (`phone\current.json`, ou
  `celular\atual.json` na pasta antiga): é o que "transmitir" manda. Se você clicou na fonte na tela, o
  "transmitir" lê o que está no player antes de enviar. O IP do PC na rede de casa é
  detectado na hora (adaptador com rota padrão e menor métrica, ignorando Tailscale, Hyper-V, WSL
  e VPN; dá para fixar com a chave `phone_ip` em `stremio.json`).
- **Painel do Nyx > Conectores > Stremio** (`--tela stremio`): aba **Stremio e addons**
  (instalado e versão, conta, aberto ou fechado, addons recomendados) e aba **Transmitir**
  (servidor de vídeo 11470, ponto de entrada, título pronto para transmitir e os botões
  **Dispositivos e como conectar** e **Parear celular**).

### Transmitir para TV e celular

Diga "transmitir para a TV" (ou "põe na TV do quarto", "transmitir para o celular do João") com
algo tocando no Stremio. A Nyx acha o aparelho pelo nome na lista, manda o vídeo e pausa o PC.
Se nada estiver tocando, ela busca e toca primeiro. Ações da ferramenta stremio: `transmitir`,
`transmissao` (pausar, continuar, parar), `dispositivos` e `celular` (só no celular, sem tocar no
PC). Código: `devices.py` (lista e escolha), `cast.py` (TVs), `cast_hub.py` e `call_server.py`
(hub), `media_link.py` (links assinados), `watch.html` (página do celular).

**Lista de dispositivos** (`%LOCALAPPDATA%\Nyx\devices.json`, sem segredos): nome, tipo
(Chromecast / Google TV, TV DLNA, Celular navegador), visto por último. A janela
**Dispositivos para transmitir** (`--tela devices`; `devices-pair` abre em Parear celular,
`devices-help` em Como conectar; o antigo `stremio-phone` abre em Parear celular) mostra o status
"ligado agora" (TV: responde na rede em 2 s; celular: página aberta no hub), renomeia e remove.
Uma nova procura nunca troca o nome que você deu.

**Como conectar** (o mesmo passo a passo está na aba Como conectar da janela):

- **TV com Chromecast ou Google TV:** ligada, na mesma rede Wi-Fi do PC. Clique em **Procurar
  dispositivos na rede** (mDNS `_googlecast._tcp`, pelo `zeroconf` que vem com o
  `pychromecast`). O vídeo vai convertido pelo servidor do Stremio (HLS, h264/aac), com a
  legenda em WebVTT.
- **TV com DLNA (Samsung, LG, Sony, Philips, TCL...):** ligada de verdade (não em espera), na
  mesma rede, com o compartilhamento de mídia ativo ("DLNA", "Compartilhamento de mídia",
  "Media Renderer" ou "Acesso ao dispositivo"; se a TV perguntar, permita o PC). Clique em
  **Procurar**. Achada por SSDP (MediaRenderer) e controlada por SOAP (AVTransport). A TV recebe o
  vídeo como veio da fonte: se ela não abrir um formato (HEVC, MKV em TVs antigas), peça outra
  fonte.
- **Celular sem nada instalado (Android ou iPhone):** precisa da senha falada (o hub só liga com
  ela). Na aba **Parear celular** a Nyx liga o ponto de entrada e mostra o QR code, um endereço
  curto (`https://<IP do PC>:8766/watch`) e um código de 6 números (vale 10 minutos, uma vez,
  5 tentativas). O celular lê o QR ou digita o endereço e o código, aceita o aviso de certificado
  (criado pelo próprio PC; seguro na rede de casa) e dá um nome ("Celular do João"). Pronto: ele
  entra na lista. A página precisa ficar aberta para receber (pode apagar a tela); fechada, o
  celular fica "desligado". O vídeo toca na própria página; formatos que o navegador não toca
  passam pelo HLS do Stremio (hls.js servido pelo hub, sem CDN; iPhone usa o HLS nativo), e o
  botão **Abrir no VLC** abre qualquer formato no app VLC.

**Escolha pelo nome:** "TV", "televisão", "tela" e "Chromecast" dizem o tipo; "celular" e
"telefone" também; o resto é comparado com o nome (sem acento, por começo de palavra). Entre
vários, vale o único ligado; com dois ligados do mesmo tipo a Nyx pergunta "Em qual?". Não
achou ou o aparelho não responde: a Nyx procura TVs na rede uma vez (alguns segundos) e, se
ainda falhar, avisa e sugere o que fazer.

**O que a Nyx responde quando não dá:**

| Situação | Resposta (resumo) |
|---|---|
| lista vazia | "Ainda não conheço nenhum aparelho... clique em Procurar dispositivos na rede; para um celular, Parear celular." |
| nome desconhecido | "Não achei X na lista. Conheço: ... Se for um aparelho novo, procure novos dispositivos no painel." |
| TV desligada ou em outra rede | "X não respondeu. Veja se está ligada e no mesmo Wi-Fi do PC..." |
| página do celular fechada | "X não está conectado. Abra a página da Nyx no celular... e deixe a página aberta." |
| dois do mesmo tipo ligados | "Tenho mais de um: A e B. Em qual?" |
| TV recusou o vídeo | "X não aceitou o vídeo... procure novos dispositivos no painel." |

**Por onde o vídeo vai:** com o ponto de entrada ligado e o Firewall liberado (regra "Nyx call
(TCP)" com as portas 8766 e 8768), TVs e VLC recebem um link assinado na porta 8768 (HTTP, só
rede de casa) e o celular na própria página (HTTPS 8766); o hub confere a assinatura e repassa ao
Stremio em 127.0.0.1:11470, com Range. Sem isso, as TVs usam o endereço direto
`http://<IP local>:11470` (sem senha), e o Firewall precisa aceitar a 11470 em rede Privada. Uma
regra antiga do Firewall (só 8766) aparece como "falta a porta de vídeo" em **Criar outro ponto
de entrada**: clique em Liberar de novo. Veja `docs/SECURITY.md`.

O `cast.json` antigo (TV padrão e última) é lido uma vez para criar a lista. A Nyx só transmite
quando você pede (regra em `voice_rules.md`). Procurar só lista o que responde na rede; não manda
nada para os aparelhos.

## Adicione os conectores que quiser

Os três acima são só o começo: **você pode ligar qualquer conector no padrão
[MCP](https://modelcontextprotocol.io)**, como agenda, e-mail, automação da casa ou banco
de dados.

1. Abra **Nyx > Adicionar conectores** no menu Iniciar (ou o botão no Painel do Nyx).
2. Dê um nome, escolha **Programa (comando)** ou **Endereço (URL)**, preencha e clique em
   **Adicionar**. O botão **Abrir o arquivo (avançado)** edita o JSON direto (variáveis de
   ambiente e cabeçalhos).

   ```json
   {
     "mcpServers": {
       "meu-programa": {
         "command": "cmd",
         "args": ["/c", "npx", "-y", "NOME-DO-PACOTE-MCP@VERSAO"],
         "env": { "CHAVE_DE_API": "sua-chave" },
         "confirmar": true
       },
       "meu-servico": { "type": "http", "url": "https://exemplo.com/mcp" }
     }
   }
   ```

3. Salve, feche e chame o Nyx de novo.

Cuidados:

- Um conector é um programa com acesso aos seus dados. Use só os de origem confiável e
  fixe a versão.
- Com `"confirmar": true`, o Nyx pede "confirmo" antes de cada uso. Sem isso, ele só
  pergunta quando o nome da ferramenta indica exclusão.
- Cada conector aumenta o texto enviado ao modelo. Muitos deixam o assistente mais lento e
  caro, e podem fazer a conversa reiniciar.
- O arquivo fica em `%LOCALAPPDATA%\Nyx\connectors.json`, fora do projeto. Não o publique:
  ele pode ter chaves.
- Conectores configurados no Claude Code do terminal não chegam ao Nyx automaticamente.

Para usar o Obscura e o Firecrawl também no Claude Code digitado:
`powershell -ExecutionPolicy Bypass -File scripts\install-mcps.ps1`

Voltar ao [README](../README.md).
