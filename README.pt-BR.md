<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/English-555555?style=for-the-badge" alt="English"></a>
  <a href="README.pt-BR.md"><img src="https://img.shields.io/badge/Portugu%C3%AAs-1f6feb?style=for-the-badge" alt="Português"></a>
</p>

<p align="center"><img src="assets/logo.png" width="260" alt="Logo do Nyx"></p>

# Nyx

Nyx é um assistente de voz para Windows que fala português e inglês. Você diz **"Olá Nyx"**
(português) ou **"Hi Nyx"** (inglês), fala o
pedido, e ele age no computador usando o Claude Agent SDK. Com **conectores**, ele também
lê a web, controla um celular Android, lê e manda mensagens e cuida do seu Gmail.

![Guia do que falar](guide/guide.png)

**Antes de usar, leia [docs/SECURITY.md](docs/SECURITY.md).** O assistente executa
comandos na sua máquina.

## O que faz

- Escuta o chamado sem rede (Vosk) e transcreve a fala no próprio PC (Whisper).
- Pede uma senha falada a cada chamada (opcional, recomendada).
- Executa comandos no PowerShell e controla o Chrome e a Steam.
- Opcional: procura filmes e séries no Stremio por voz e transmite para a TV (Chromecast,
  Google TV ou DLNA) ou para o navegador do celular (veja [Stremio](#stremio) abaixo).
- Opcional: controla a casa inteligente pelo Home Assistant (luzes, TV, tomadas, portões);
  fechaduras e alarmes pedem "confirmo" (veja [docs/HOME_ASSISTANT.md](docs/HOME_ASSISTANT.md)).
- Também conversa por texto, no PC ou no celular pela rede de casa, com a mesma senha e as
  mesmas regras.
- Pede "confirmo" antes de excluir ou enviar.
- Mostra uma **carinha** na tela (a onça do logo) que dorme, acorda, ouve, pensa e fala
  junto com ele.

## Instalação

Requisitos: Windows 10 ou 11 (x64), microfone e o [Claude Code](https://claude.com/claude-code)
com a conta conectada. Placa NVIDIA é recomendada para o Whisper.

1. Baixe `Nyx-Installer.exe` na página de **Releases**.
2. Dê um duplo clique e siga as telas. O arquivo não é assinado: confira o SHA-256 da
   Release e, se bater, clique em **Mais informações > Executar assim mesmo**.
3. Ao terminar, use o **Painel do Nyx** (menu Iniciar > Nyx) para entrar na conta, criar a
   senha falada e iniciar o assistente.

Prefere instalar à mão? Veja [docs/CONFIGURATION.md](docs/CONFIGURATION.md).

## O que falar

A frase do chamado escolhe o idioma daquela conversa. Se você criou a senha, diga a mesma nos
dois idiomas, depois da saudação.

| Quero | Em português | Em inglês |
|---|---|---|
| Chamar | "Olá Nyx" (pronuncie "niks") | "Hi Nyx" |
| Abrir um site | "Abre o site [nome]" | "Open the website [name]" |
| Mandar mensagem | "Manda no WhatsApp para [contato]: [texto]", depois "confirmo" | "Send a WhatsApp to [contact]: [text]", depois "confirm" |
| Ver e-mails | "Tenho e-mail novo?" | "Do I have new email?" |
| Parar | "Pare" (ou "Pare Nyx" enquanto ele fala) | "Stop" |
| Autorizar | "Confirmo" | "Confirm" |
| Encerrar | "Tchau Nyx" | "Bye Nyx" |

Na conversa em inglês, alguns comandos do próprio programa (hora, tokens, modelo, pausa, modo
jogo) ainda são reconhecidos e respondidos só em português. A imagem no topo traz a lista maior
de comandos.

## Stremio

Opcional. Requisitos: o app do Stremio para Windows e uma conta do Stremio. Abra
**Painel do Nyx > Conectores > Stremio**:

1. **Instalar o Stremio**, se faltar: a Nyx baixa o instalador oficial de
   [stremio.com/downloads](https://www.stremio.com/downloads), confere a assinatura digital
   (Smart Code OOD) e só abre depois do seu "sim". O Stremio não vem dentro do instalador da Nyx.
2. **Entrar na conta do Stremio**: abre o Stremio Web no perfil do Edge da Nyx, na tela de login.
   O painel só mostra se a conta está conectada; nunca lê o seu e-mail.
3. **Addons recomendados**: links para as páginas públicas oficiais dos addons com que a Nyx foi
   testada (Torrentio, FrostStream). Cinemeta, YouTube, WatchHub, Public Domain Movies,
   OpenSubtitles v3 e Local Files já vêm no Stremio. A lista fica em
   `assistente/stremio_addons.json`.
4. Aba **Transmitir** > **Dispositivos e como conectar**: clique em **Procurar dispositivos na
   rede** para TVs com Chromecast, Google TV ou DLNA (Samsung, LG, Sony...), ou em **Parear
   celular** para um Android ou iPhone: leia o QR code (ou digite o endereço curto e o código de
   6 números), aceite o aviso de certificado (o certificado é criado pelo seu próprio PC) e dê um
   nome ao celular. A página precisa ficar aberta para receber. A janela traz o passo a passo de
   cada tipo de aparelho.

Depois diga "transmitir para a TV da sala" ou "transmitir para o celular do João". Com o Outro
ponto de entrada ligado e o Firewall liberado, o vídeo vai por links assinados que vencem em 6
horas, em vez da porta 11470 do Stremio, que não tem senha (veja
[docs/SECURITY.md](docs/SECURITY.md)).

A Nyx guarda os arquivos do Stremio na pasta `stremio` dentro da pasta de instalação
(por padrão `%LOCALAPPDATA%\Programs\Nyx\stremio`). Detalhes em
[docs/CONNECTORS.md](docs/CONNECTORS.md).

## Outro ponto de entrada

Converse com a Nyx pelo navegador de um celular, tablet ou outro computador na rede da sua casa.
Vem desligado.

Abra o **Painel do Nyx** e clique em **Criar outro ponto de entrada**. A janela confere cada passo
sozinha e mostra um botão para o que falta:

1. Senha falada. É obrigatória.
2. Rede de casa marcada como **Privada** no Windows (**Abrir ajustes**).
3. Regra no Firewall do Windows (**Liberar**, pede permissão de administrador). Vale só para o
   Python da Nyx, em redes Privadas e na sua sub-rede local.

Depois clique em **Ligar**, abra **QR code e link** e aponte a câmera do outro aparelho. Na primeira
vez o navegador avisa que a conexão não é particular, porque o certificado foi criado pelo seu
próprio PC: toque em **Avançado** e continue (no iPhone, **Mostrar detalhes** e **visitar este
site**). Escolha **Olá** (português) ou **Hi** (inglês), toque em **Falar**, libere o microfone e
diga a senha. Se o IP do PC mudar, leia o QR code de novo. **Desligar** encerra e oferece remover a
regra do Firewall.

**Ligar sozinho junto com o Windows** mantém ligado depois de reiniciar (vem desmarcado).
`start-call.cmd` e `stop-call.cmd`, na pasta `assistente`, fazem o mesmo pelo terminal.

O link contém a chave de pareamento: não o compartilhe. **Gerar link novo** troca a chave. Nada é
aberto para a internet (sem redirecionamento de porta). Uma conversa por
vez, com a senha e o "confirmo" de sempre. O que abre uma janela no PC (como o agente do Claude
Code) ainda precisa ser respondido no PC. Um silêncio longo encerra a conversa.

## Vozes

As duas vozes rodam no seu PC, sem internet e sem enviar o texto a ninguém:

- **Português do Brasil**: a voz feminina `af_bella` do Kokoro. Tem um pouco de sotaque estrangeiro, mas é muito mais
  rápida que as vozes online (como a da Microsoft, que dependem da sua conexão).
- **Inglês**: a mesma voz.

O instalador baixa o modelo (cerca de 350 MB).

## Privacidade

| Dado | Para onde vai |
|---|---|
| Áudio do microfone | Fica no PC |
| Texto do pedido, telas, páginas e resultados de conectores | Anthropic |
| Voz falada | Fica no PC: as vozes são locais |
| O que você conta na entrevista "Faça a Nyx te conhecer" | `about_me.md` no PC; o texto vai à Anthropic junto com as conversas |
| Senha falada | Fica no PC |

## Saiba mais

- [Conectores](docs/CONNECTORS.md): Obscura, Firecrawl, celular, mensagens, Gmail e como
  ligar qualquer conector MCP.
- [Configuração e uso](docs/CONFIGURATION.md): painel e atalhos, voz, tratamento, a
  carinha, instalação manual.
- [Desenvolvimento](docs/DEVELOPMENT.md): gerar o instalador, estrutura, testes e
  limitações.
- [Arquitetura](docs/ARCHITECTURE.md) e [Segurança](docs/SECURITY.md).

## Licenças de terceiros

`firecrawl/obscura.patch` modifica código do Firecrawl e segue a licença dele (AGPL-3.0).
Obscura (Apache-2.0), scrcpy (Apache-2.0), os modelos Vosk e Whisper e os pacotes Python
têm licenças próprias e não são redistribuídos aqui.
`assistente/vendor/hls.light.min.js` é o hls.js 1.7.5 (Apache-2.0, licença em
`assistente/vendor/hls.js-LICENSE.txt`), servido pela Nyx para a página do celular.
