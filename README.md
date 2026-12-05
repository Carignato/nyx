<p align="center"><img src="assets/logo.png" width="260" alt="Logo do Nyx"></p>

# Nyx

Nyx é um assistente de voz em português para Windows. Você diz **"Olá Nyx"**, fala o
pedido, e ele age no computador usando o Claude Agent SDK. Com **conectores**, ele também
lê a web, pesquisa, controla um celular Android, lê e manda mensagens no WhatsApp, Teams e
Facebook Messenger, cuida do seu Gmail, e se liga aos programas que você quiser.

![Guia do que falar](guia/guia.png)

## O que faz sem nenhum conector externo

- Escuta o chamado sem rede (Vosk) e transcreve a fala no próprio PC (Whisper).
- Pede uma senha falada a cada chamada (opcional, recomendada).
- Executa comandos no PowerShell e controla o Chrome (Playwright) e a Steam.
- Pede "confirmo" antes de excluir.

Antes de usar, leia [docs/SEGURANCA.md](docs/SEGURANCA.md). O assistente executa comandos
na sua máquina.

## Conectores

Um **conector** liga o Nyx a outro programa ou serviço e dá a ele novas habilidades. Os
conectores abaixo já vêm preparados. Todos são opcionais.

| Conector | O que acrescenta | Onde roda | Precisa de |
|---|---|---|---|
| **Obscura** | Ler páginas da web e listar links | No seu PC | Nada além do próprio Obscura |
| **Firecrawl** | Pesquisar na web e extrair texto limpo | No seu PC (Docker no WSL) | WSL, Docker e o Obscura |
| **Celular (scrcpy)** | Abrir apps, ler a tela, tocar e digitar no Android | PC e celular, pela rede local | Depuração por Wi-Fi |
| **Mensagens** | Ler e mandar mensagens no WhatsApp, Teams e Facebook Messenger | No seu PC (Chrome sem janela) | Google Chrome e sua conta em cada serviço |
| **Gmail** | Buscar, ler, enviar e responder e-mails | No seu PC, direto com o Gmail | Verificação em duas etapas e uma senha de app |

### Conector Obscura

O [Obscura](https://github.com/h4ckf0r0day/obscura) é um navegador sem janela, leve, que
abre a página, executa o JavaScript e devolve o texto. Não precisa do WSL.

- Instalação: marque no instalador ou rode
  `powershell -ExecutionPolicy Bypass -File scripts\instalar-obscura.ps1`
- Fale: "Lê a página [endereço] e resume".

### Conector Firecrawl

O [Firecrawl](https://github.com/firecrawl/firecrawl) é uma API que transforma sites em
texto limpo, pesquisa na web e percorre várias páginas. Aqui ele roda no seu PC e usa o
Obscura como navegador. Fica desligado até você pedir.

- Instalação: com WSL (Ubuntu 22.04) e Docker prontos, marque no instalador ou rode
  `bash setup.sh` no WSL, dentro da pasta `firecrawl`.
- Fale: "Pesquisa [assunto] no Firecrawl" ou "Desliga o Firecrawl".
- Se a distribuição não for `Ubuntu-22.04`, defina a variável de ambiente
  `NYX_WSL_DISTRO` no Windows. Desligar encerra a distribuição inteira, inclusive outros
  containers dela.

### Conector Celular (scrcpy)

Usa o `adb` que vem com o [scrcpy](https://github.com/Genymobile/scrcpy). A **depuração
por Wi-Fi** é um recurso do Android que deixa um computador pareado controlar o aparelho
pela rede local.

1. Instale: marque no instalador ou rode `winget install Genymobile.scrcpy`.
2. No celular, em **Sobre o telefone**, toque sete vezes no número da versão (em alguns
   aparelhos, "Versão do SO").
3. Em **Opções do desenvolvedor**, ligue a **Depuração por Wi-Fi**.
4. Toque em **Parear dispositivo com código** e abra **Nyx > Parear celular** no menu
   Iniciar (ou o botão no Painel do Nyx). Clique em **Procurar na rede**, digite o código e
   clique em **Parear**; depois, em **Conectar**.
5. Em Xiaomi, se os toques forem recusados, ligue também **Depuração USB (Configurações de
   segurança)**.

PC e celular precisam estar na mesma rede. Desligue a depuração quando não usar.

- Fale: "Quanto de bateria tem meu celular?" ou "No celular, abre o [app]".
- Antes de tocar em botões como enviar, pagar ou instalar, o Nyx pede "confirmo".

### Conector Mensagens (WhatsApp, Teams e Facebook Messenger)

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

### Conector Gmail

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

### Adicione os conectores que quiser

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
- O arquivo fica em `%LOCALAPPDATA%\Nyx\conectores.json`, fora do projeto. Não o publique:
  ele pode ter chaves.
- Conectores configurados no Claude Code do terminal não chegam ao Nyx automaticamente.

Para usar o Obscura e o Firecrawl também no Claude Code digitado:
`powershell -ExecutionPolicy Bypass -File scripts\instalar-mcps.ps1`

## Privacidade

| Dado | Para onde vai |
|---|---|
| Áudio do microfone | Fica no PC |
| Texto do pedido, telas, páginas e resultados de conectores | Anthropic |
| Texto das respostas faladas | Microsoft (voz `edge-tts`), só nas vozes Microsoft e mista; com a Kokoro fica no PC |
| O que você conta na entrevista "Faça a Nyx te conhecer" | Arquivo `sobre_mim.md` no PC; o texto vai à Anthropic junto com as conversas |
| Senha falada | Fica no PC |

Conectores que você adicionar podem enviar dados a outros serviços.

## Requisitos

- Windows 10 ou 11 (x64), Python 3.12 e microfone.
- [Claude Code](https://claude.com/claude-code) instalado e com a conta conectada.
- Google Chrome para a ferramenta de navegador.
- Placa NVIDIA recomendada para o Whisper.

## Instalação fácil

1. Baixe `Nyx-Instalador.exe` na página de **Releases** do projeto.
2. Dê um duplo clique. O arquivo não é assinado, então o Windows pode mostrar "O Windows
   protegeu o computador". Confira o SHA-256 publicado na Release e, se bater, clique em
   **Mais informações > Executar assim mesmo**.
3. Siga as telas:

| Tela | O que fazer |
|---|---|
| Boas-vindas | Ler o aviso de privacidade e marcar que quer continuar |
| Requisitos | Instalar o que faltar (Python 3.12, Claude Code, Chrome) e conferir de novo |
| Personalizar | Escolher a pasta, o nome do assistente e como quer ser chamado |
| Conectores | Marcar Obscura, Celular, Mensagens e Gmail, Firecrawl e o início com o Windows |
| Instalação | Clicar em **Instalar** e aguardar os downloads |
| Concluir | Entrar na conta, criar a senha, parear o celular, conectar mensagens e Gmail e adicionar conectores |

Depois, os passos da tela Concluir ficam no **Painel do Nyx** (menu Iniciar > Nyx):
entrar na conta, criar a senha, conectar mensagens, iniciar o assistente, adicionar
conectores e abrir a pasta. Ele mostra o que já foi feito e se o assistente está rodando.

O instalador não instala o WSL nem o Docker.

### A carinha na tela

O instalador também coloca `Nyx-Carinha.exe` ao lado do projeto, e o `nyx.py` o abre junto
com o assistente. É uma janelinha sempre no topo, com a onça do logo, que mostra o que a
Nyx está fazendo: dormindo, acordando, ouvindo, pensando, trabalhando, falando ou sem
microfone. Cada estado muda a cor dos circuitos e o clima ao redor.

- Arraste para mudar de lugar. Botão direito: tamanho e fechar.
- Posição, tamanho e modelo dos olhos ficam em `%LOCALAPPDATA%\Nyx\carinha.ini`
  (`olho=1` a `olho=6`).
- O estado vem de `%LOCALAPPDATA%\Nyx\estado.txt`, escrito por `assistente/estado.py`.
- `Nyx-Carinha.exe --capturar <pasta>` gera uma imagem de cada estado, sem abrir janela, e
  `--olhos <pasta>` gera os 6 modelos de olhos.

### Gerar o instalador

```powershell
powershell -ExecutionPolicy Bypass -File instalador\build.ps1
```

O arquivo sai em `dist\`. Publique-o em uma Release junto com o SHA-256 que o script
mostra.

## Instalação manual

Escolha uma pasta definitiva antes: a inicialização automática grava o caminho.

```powershell
# 1. Assistente (ambiente, modelos, nome do assistente e como chamar você)
powershell -ExecutionPolicy Bypass -File scripts\instalar.ps1

# 2. Senha falada (digite apenas nessa janela): menu Iniciar > Nyx > Criar senha falada
assistente\definir-senha.cmd

# 3. Iniciar junto com o Windows (vale a partir do próximo logon)
assistente\venv\Scripts\python.exe assistente\nyx.py --instalar

# Para começar agora
assistente\venv\Scripts\pythonw.exe assistente\nyx.py
```

## Atalhos e painel

O instalador cria o atalho **Nyx** na área de trabalho (abre o Painel do Nyx) e a pasta
**Nyx** no menu Iniciar, com um atalho para cada tarefa:

| Atalho | O que faz |
|---|---|
| Painel do Nyx | Todos os passos num só lugar, com o estado de cada um, e a opção de iniciar com o Windows |
| Iniciar o Nyx | Liga o assistente agora (caso ele não inicie sozinho) |
| Conectar mensagens | WhatsApp, Teams, Facebook e Gmail, com teste de envio que confere se a mensagem saiu |
| Parear celular | Pareia e espelha um Android (scrcpy) |
| Criar senha falada | Cadastra ou troca a senha e testa pela voz |
| Nome, tratamento e voz | Como o assistente se chama, como ele chama você e qual voz usa |
| Faça a Nyx te conhecer | Entrevista opcional por voz: a Nyx pergunta sobre você e guarda as respostas |
| Adicionar conectores | Liga conectores MCP extras |

Todas as janelas seguem o visual do instalador. Os `.cmd` antigos continuam funcionando e
só abrem a janela correspondente.

## Voz

Há três vozes, escolhidas no instalador (página **Voz**) e trocáveis depois em
**Painel do Nyx > Nome, tratamento e voz** ou falando ("troque para a voz da Microsoft",
"usa a voz Kokoro", "quero a voz mista"):

| Voz | Como é |
|---|---|
| Kokoro (padrão) | Local, sem internet. Português com leve sotaque americano |
| Microsoft | Online, a Thalita (`pt-BR-ThalitaMultilingualNeural`). Mais natural em português |
| Mista | Português na Microsoft e inglês na Kokoro |

A escolha fica em `%LOCALAPPDATA%\Nyx\config.json` (`"voz"`).

### Voz local opcional (Kokoro)

Com os dois arquivos do modelo em `assistente\kokoro\`, a voz é gerada no próprio PC
(CPU, sem rede, cerca de 400 MB de RAM). O instalador baixa os arquivos (cerca de 350 MB)
quando você escolhe Kokoro ou Mista; trocar para ela depois também baixa. Sem eles, o Nyx
usa a voz da Microsoft. Se a Kokoro falhar, a Microsoft assume na hora.

### Faça a Nyx te conhecer

Botão opcional na última página do instalador e no Painel. A Nyx abre uma conversa por voz
(em português, voz da Microsoft) e pergunta nome, como você quer ser chamado, trabalho,
gostos, rotina e como prefere que ela fale. Diga "pular" para passar uma pergunta e "pare"
para encerrar. Nessa conversa ela não tem terminal, navegador nem arquivos: só anota. As
respostas ficam em `%LOCALAPPDATA%\Nyx\sobre_mim.md` e as conversas normais passam a usá-las.
Apague o arquivo para ela esquecer tudo. Ela não pede nem anota senhas, documentos, cartões ou
endereço.

### Inglês

O Whisper detecta quando você fala inglês: a resposta sai em inglês, com voz de inglês, e o
programa espera mais tempo antes de cortar a sua fala. Peça "fale só em inglês" para fixar o
modo e "volte para português" para sair.

## Nome e tratamento

O nome padrão é **Nyx** e o tratamento padrão é "senhor". O instalador pergunta os dois.
Para trocar depois, abra **Nyx > Nome e tratamento** no menu Iniciar e reinicie o assistente.

- Digite `-` para não usar tratamento.
- Um nome novo precisa existir no reconhecimento em português. Se não existir, o script
  pede como ele soa usando palavras comuns.

## O que falar

| Quero | Falo |
|---|---|
| Chamar | "Olá Nyx" (pronuncie "niks"), depois a senha |
| Abrir um site | "Abre o site [nome]" |
| Ler uma página (Obscura) | "Lê a página [endereço] e resume" |
| Ler mensagens | "Lê as últimas mensagens do [contato] no WhatsApp" |
| Mandar mensagem | "Manda no WhatsApp para [contato]: [texto]", depois "confirmo" |
| Ver e-mails | "Tenho e-mail novo?" ou "Lê o último e-mail do [remetente]" |
| Responder e-mail | "Responde o e-mail do [remetente] dizendo [texto]", depois "confirmo" |
| Pesquisar (Firecrawl) | "Pesquisa [assunto] no Firecrawl" |
| Ver a bateria (Celular) | "Quanto de bateria tem meu celular?" |
| Parar | "Pare" (ou "Pare Nyx" enquanto ele fala) |
| Autorizar | "Confirmo" |
| Encerrar | "Tchau Nyx" |

A imagem no topo traz a lista maior de comandos do PC.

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
  falsos em 135 outras frases. Ainda não foi medido com voz humana. Se falhar muito,
  escolha outro nome em **Nyx > Nome e tratamento**.
- O texto digitado no celular sai sem acentos, e telas com vídeo podem não ser lidas.
- O patch do Firecrawl vale para o commit fixado em `firecrawl/setup.sh`.
- O Obscura ignora o proxy por contexto do Playwright; por isso o Compose o inicia com
  `--proxy` apontando para o filtro de rede interna do Firecrawl.

## Licenças de terceiros

`firecrawl/obscura.patch` modifica código do Firecrawl e segue a licença dele (AGPL-3.0).
Obscura (Apache-2.0), scrcpy (Apache-2.0), os modelos Vosk e Whisper e os pacotes Python
têm licenças próprias e não são redistribuídos aqui.
