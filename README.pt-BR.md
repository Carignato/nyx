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

## Falar pelo celular

Use o navegador do celular como microfone e alto-falante da Nyx. Funciona só dentro da sua rede
[Tailscale](https://tailscale.com): PC e celular na mesma conta.

1. Uma vez, ative **HTTPS Certificates** e **Serve** no
   [console do Tailscale](https://login.tailscale.com/admin/dns).
2. No PC, abra `start-call.cmd` na pasta `assistente`
   (`%LOCALAPPDATA%\Programs\Nyx\assistente`). Ele mostra um QR code e um link.
3. No celular, abra o link, escolha **Olá** (português) ou **Hi** (inglês), toque em **Falar** e
   libere o microfone. Diga a senha falada como sempre.
4. Para desligar, abra `stop-call.cmd`. Depois de reiniciar o Windows, abra `start-call.cmd` de novo.

O link contém a chave de pareamento: não o compartilhe. Para gerar outra, apague
`%LOCALAPPDATA%\Nyx\call_token.json`. O servidor escuta só no PC, é publicado com
`tailscale serve` (nunca `funnel`), aceita uma ligação por vez e mantém a senha e o "confirmo".
O que abre uma janela no PC (como o agente do Claude Code) ainda precisa ser respondido no PC.
Um silêncio longo encerra a ligação.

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
