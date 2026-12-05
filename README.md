<p align="center"><img src="assets/logo.png" width="260" alt="Logo do Nyx"></p>

# Nyx

Nyx é um assistente de voz em português para Windows. Você diz **"Olá Nyx"**, fala o
pedido, e ele age no computador usando o Claude Agent SDK. Com **conectores**, ele também
lê a web, controla um celular Android, lê e manda mensagens e cuida do seu Gmail.

![Guia do que falar](guia/guia.png)

**Antes de usar, leia [docs/SEGURANCA.md](docs/SEGURANCA.md).** O assistente executa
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

1. Baixe `Nyx-Instalador.exe` na página de **Releases**.
2. Dê um duplo clique e siga as telas. O arquivo não é assinado: confira o SHA-256 da
   Release e, se bater, clique em **Mais informações > Executar assim mesmo**.
3. Ao terminar, use o **Painel do Nyx** (menu Iniciar > Nyx) para entrar na conta, criar a
   senha falada e iniciar o assistente.

Prefere instalar à mão? Veja [docs/CONFIGURACAO.md](docs/CONFIGURACAO.md).

## O que falar

| Quero | Falo |
|---|---|
| Chamar | "Olá Nyx" (pronuncie "niks"), depois a senha |
| Abrir um site | "Abre o site [nome]" |
| Mandar mensagem | "Manda no WhatsApp para [contato]: [texto]", depois "confirmo" |
| Ver e-mails | "Tenho e-mail novo?" |
| Parar | "Pare" (ou "Pare Nyx" enquanto ele fala) |
| Autorizar | "Confirmo" |
| Encerrar | "Tchau Nyx" |

A imagem no topo traz a lista maior de comandos.

## Vozes

- **Kokoro** (padrão): roda no seu PC, sem internet. Tem sotaque ao falar português, mas é muito mais
  rápida, porque não depende de conexão.
- **Microsoft**: soa mais natural em português, mas depende da conexão com a Microsoft e fica mais
  lenta quando a internet oscila.
- **Mista**: português na Microsoft e inglês na Kokoro.

Troque em **Painel do Nyx > Tratamento e voz** ou falando ("troque para a voz da Microsoft").

## Privacidade

| Dado | Para onde vai |
|---|---|
| Áudio do microfone | Fica no PC |
| Texto do pedido, telas, páginas e resultados de conectores | Anthropic |
| Texto das respostas faladas | Microsoft, só nas vozes Microsoft e mista; com a Kokoro fica no PC |
| O que você conta na entrevista "Faça a Nyx te conhecer" | `sobre_mim.md` no PC; o texto vai à Anthropic junto com as conversas |
| Senha falada | Fica no PC |

## Saiba mais

- [Conectores](docs/CONECTORES.md): Obscura, Firecrawl, celular, mensagens, Gmail e como
  ligar qualquer conector MCP.
- [Configuração e uso](docs/CONFIGURACAO.md): painel e atalhos, voz, tratamento, a
  carinha, instalação manual.
- [Desenvolvimento](docs/DESENVOLVIMENTO.md): gerar o instalador, estrutura, testes e
  limitações.
- [Arquitetura](docs/ARQUITETURA.md) e [Segurança](docs/SEGURANCA.md).

## Licenças de terceiros

`firecrawl/obscura.patch` modifica código do Firecrawl e segue a licença dele (AGPL-3.0).
Obscura (Apache-2.0), scrcpy (Apache-2.0), os modelos Vosk e Whisper e os pacotes Python
têm licenças próprias e não são redistribuídos aqui.
