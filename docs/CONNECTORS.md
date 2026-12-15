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
3. **Addons recomendados:** os que já vêm no Stremio (Cinemeta, YouTube, WatchHub, Public Domain
   Movies, OpenSubtitles v3, Local Files) aparecem só como lista. Os outros têm o botão
   **Instalar**, que abre a página pública oficial do addon (Torrentio:
   `https://torrentio.strem.fun/configure`; FrostStream: `https://froststream.cc/`, que pede conta
   no site). Depois de entrar na conta, os instalados aparecem como "instalado". A lista fica em
   `assistente\stremio_addons.json` (fácil de editar: `id`, `name`, `builtin`, `link`,
   `manifest`, `note`). Só vale link público `https://` ou `stremio://`; nunca ponha ali o link
   de instalação do seu perfil, que pode levar chave de debrid.
4. Para o celular, aba **Celular** (veja abaixo).

### Pasta de trabalho

- Padrão: `<pasta de instalação da Nyx>\stremio\` (por exemplo
  `%LOCALAPPDATA%\Programs\Nyx\stremio\`), descoberta em tempo de execução a partir do próprio
  `assistente\stremio.py`, criada no primeiro uso, com `edge-profile\` (perfil do Edge da Nyx,
  sem sincronização e sem extensões) e `phone\` (`config.json` com o código de acesso gerado na
  primeira vez, `current.json` com o título atual e `poster.jpg`). O código da página do celular
  é versionado em `assistente\stremio_phone\` (`server.py` e ícones). O instalador só
  sobrescreve arquivos do programa; essa pasta continua lá nas atualizações.
- Outra pasta: só se estiver configurada em `folder` no `%LOCALAPPDATA%\Nyx\stremio.json`, por
  exemplo `{"folder": "E:\\minha-pasta-do-stremio"}`. Se ela tiver o layout auxiliar antigo
  (`perfil\`, `celular\servidor.py`, `celular\atual.json`), a Nyx usa do jeito antigo. Se a
  pasta configurada não existir, volta para o padrão.
- A versão 1.9.1 guardava em `%LOCALAPPDATA%\Nyx\stremio\`: no primeiro uso essa pasta é
  movida para o padrão (copiada, se o Edge estiver aberto), sem sobrescrever nada.
- O servidor da página do celular roda com o Python base do venv (`home` do
  `venv\pyvenv.cfg`, ou `sys.base_prefix`), nunca com um caminho fixo.

### Como funciona

- Controla o app do Stremio no PC pela porta de depuração 9336 (preferido, quando configurada)
  ou o Stremio Web no Edge pela 9335, com o perfil da pasta de trabalho. Nunca fecha nenhum
  dos dois.
- "Quero assistir X" já é a ordem de tocar. Com título, áudio (dublado ou original), legenda
  e, em série, temporada e episódio, a ação `assistir` faz tudo sem perguntar: busca pelo nome
  em inglês, abre o título, lê as fontes direto dos links da página (seeds, tamanho, codec,
  áudio PT pelas bandeiras ou por "DUAL"), toca a melhor, põe a legenda e atualiza o celular.
  Se faltar algo, a Nyx faz uma pergunta curta só com o que falta. "Veja se tem X" só informa.
- **Sem detalhes técnicos na fala:** ao buscar e tocar a Nyx não fala qualidade, codec, tamanho,
  seeds nem addon. A resposta de `assistir` e `tocar` vem em duas partes: `PARA FALAR:` (frase
  curta, como "Pronto, tocando Jogos Vorazes, com legenda em português.") e `SÓ SE PEDIREM:`
  (fonte, addon, falhas), usada só quando o usuário pergunta "qual fonte?" ou "que qualidade?".
  "Veja se tem X" responde só "Tem sim, quer que eu coloque?".
- **Todos os addons instalados:** a lista vem do próprio Stremio (`profile.addons` no
  localStorage; a chave da conta não é lida, e as configurações dos addons ficam só na memória).
  As fontes juntam os links da página do título e a resposta do recurso `stream` de cada addon que
  atende o tipo e o prefixo do id, em paralelo, com até 8 s por addon. Um addon que falha ou demora
  é ignorado e só o nome e o erro curto vão para `stremio.log`. A busca usa a página de busca do
  Stremio, que já reúne todos os catálogos com busca. Legendas: todos os addons de legenda
  instalados (OpenSubtitles v3 quando a lista não é conhecida). Addons do protocolo antigo, sem
  `manifest.json` no endereço, ficam de fora.
- Filtro: áudio PT quando pedido; no navegador, sem x265 (o Edge não decodifica); torrents só com
  seeds; links que abrem outro app ou site (Netflix, YouTube) ficam de fora. Ordem: primeiro
  links diretos de debrid (começam na hora, sem seeds), depois torrents com seeds, por último os
  outros links diretos (sem como medir a saúde). Dentro de cada grupo: abaixo de 15 GB, x264,
  1080p, mais seeds. No PC só toca o que a página mostrou; o resto vale para o celular, que também
  aceita link direto (convertido em HLS pelo servidor 11470 quando o navegador não toca o formato).
- Quando é a Nyx que abre o Stremio Web, a janela nasce fora da tela e minimizada, sem roubar o
  foco: busca, fontes e escolha acontecem escondidas. Ela só aparece (maximizada e na frente) na
  hora de tocar no PC. Para o celular nada aparece: o vídeo vem direto do servidor 11470. Um
  Stremio que você já deixou aberto e visível não é escondido. O Edge sobe sem freio de segundo
  plano (`--disable-background-timer-throttling` e afins).
- Confere se tocou: o vídeo do player precisa andar em até 35 s. Erro de decodificação, 0 peers
  em duas leituras seguidas ou tempo esgotado passam para a próxima fonte, até 3; então avisa.
- Tudo que toca no PC (por `assistir` ou `tocar`) também vai para o título atual da página do
  celular (`phone\current.json`, ou `celular\atual.json` na pasta antiga), e o
  servidor do celular é ligado se estiver desligado. A janela do QR code só abre com a ação
  celular.
- **Celular:** o celular precisa estar no mesmo Wi-Fi do PC. A ação celular grava o título
  atual (vídeo e legenda pelo IP do PC na rede de casa, detectado na hora:
  adaptador com rota padrão e menor métrica, ignorando Tailscale, Hyper-V, WSL e VPN; dá para
  fixar com a chave `phone_ip` em `stremio.json`), liga o servidor da página (porta 8787;
  `assistente\stremio_phone\server.py --data <pasta>\phone`, ou `celular\servidor.py` na pasta
  antiga) se estiver desligado e abre a janela Stremio do painel na aba Celular, com o QR code.
  A saída do servidor é descartada (o servidor antigo imprime o código de acesso; o novo não).
- **Página do celular:** só mostra o que está escolhido (pôster, série, temporada, episódio e nome
  do episódio, ou o filme), com o botão Assistir (player na própria página, legenda em WebVTT
  ligada por padrão; se o formato não tocar, tenta o HLS do servidor do Stremio e depois oferece
  o VLC) e Falar com a Nyx (abre o Outro ponto de entrada em `https://<IP local>:8766/`). O
  arquivo do título atual tem `tipo`, `serie`/`filme`, `temporada`, `episodio`, `nome_episodio`,
  `legenda_idioma` e `poster` (o pôster é baixado para a pasta da página), mantendo `titulo`,
  `video` e `legenda`.
- A página do celular tem também **Chat com a Nyx**, que abre o chat por texto pelo Outro ponto
  de entrada (`https://<IP local>:8766/chat`).
- **Painel do Nyx > Conectores > Stremio** (`--tela stremio`; `--tela stremio-phone` abre direto na
  aba Celular): aba **Stremio e addons** (instalado e versão, conta, aberto ou fechado, addons
  recomendados) e aba **Celular** (servidor de vídeo 11470, página do celular, QR code e o passo
  a passo para fixar a página na tela inicial do celular).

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
