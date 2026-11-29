<p align="center"><img src="assets/logo.png" width="260" alt="Logo do Nyx"></p>

# Nyx

Nyx é um assistente de voz em português para Windows. Você diz "Olá Claude", fala o pedido, e ele
age no computador, no navegador e no celular Android usando o Claude Agent SDK.

![Guia do que falar](guia/guia.png)

## O que faz

- Escuta o chamado sem rede (Vosk) e transcreve a fala no próprio PC (Whisper).
- Pede uma senha falada a cada chamada (opcional, recomendada).
- Executa comandos no PowerShell, controla o Chrome (Playwright) e a Steam.
- Lê e pesquisa na web com [Obscura](https://github.com/h4ckf0r0day/obscura) e um
  [Firecrawl](https://github.com/firecrawl/firecrawl) local.
- Controla um celular Android pela rede (adb do [scrcpy](https://github.com/Genymobile/scrcpy)).
- Pede "confirmo" antes de excluir e, no celular, antes de tocar em botões como enviar,
  pagar ou instalar.

Antes de usar, leia [docs/SEGURANCA.md](docs/SEGURANCA.md). O assistente executa comandos
na sua máquina.

## Privacidade

| Dado | Para onde vai |
|---|---|
| Áudio do microfone | Fica no PC |
| Texto do pedido, telas e páginas lidas | Anthropic |
| Texto das respostas faladas | Microsoft (voz `edge-tts`) |
| Senha falada | Fica no PC |

## Como funciona, em resumo

**Obscura** é um navegador sem janela, leve, que abre a página, executa o JavaScript e
devolve o texto. O assistente o usa para ler páginas e listar links. Não precisa do WSL.

**Firecrawl** é uma API que transforma sites em texto limpo, pesquisa na web e percorre
várias páginas. Aqui ele roda no seu PC (Docker no WSL) e usa o Obscura como navegador.
Fica desligado até você pedir.

**Depuração do celular por Wi-Fi** é um recurso do Android que deixa um computador
pareado controlar o aparelho pela rede local com o `adb`. Para ativar:

1. Em **Sobre o telefone**, toque sete vezes no número da versão (em alguns aparelhos,
   "Versão do SO").
2. Em **Opções do desenvolvedor**, ligue a **Depuração por Wi-Fi**.
3. Toque em **Parear dispositivo com código** e rode `celular\parear-celular.cmd`.
4. Em Xiaomi, se os toques forem recusados, ligue também **Depuração USB (Configurações de
   segurança)**.

PC e celular precisam estar na mesma rede. Desligue a depuração quando não usar.

## Requisitos

- Windows 10 ou 11 (x64), Python 3.12 e microfone.
- [Claude Code](https://claude.com/claude-code) instalado e com a conta conectada.
- Google Chrome para a ferramenta de navegador.
- Placa NVIDIA recomendada para o Whisper.
- Para o Firecrawl: WSL 2 com Ubuntu 22.04 e Docker com Compose.
- Para o celular: Android com "Depuração por Wi-Fi".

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
| Componentes | Marcar Obscura, celular, Firecrawl e início com o Windows |
| Instalação | Clicar em **Instalar** e aguardar os downloads |
| Concluir | Entrar na conta, criar a senha, parear o celular e iniciar |

O Firecrawl exige WSL com Ubuntu 22.04 e Docker já instalados; o instalador não os instala.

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

# 2. Senha falada (digite apenas nessa janela)
assistente\definir-senha.cmd

# 3. Iniciar junto com o Windows (vale a partir do próximo logon)
assistente\venv\Scripts\python.exe assistente\ola_claude.py --instalar

# Para começar agora
assistente\venv\Scripts\pythonw.exe assistente\ola_claude.py
```

### Nome e tratamento

O instalador pergunta o nome do assistente e como você quer ser chamado. Para trocar
depois, use `assistente\configurar.cmd` e reinicie o assistente.

- O padrão é "Claude" e "senhor". Digite `-` para não usar tratamento.
- O nome precisa existir no reconhecimento em português. Se não existir, o script pede
  como ele soa usando palavras comuns.
- Nos exemplos deste projeto, troque "Claude" pelo nome escolhido. O nome do projeto, a
  imagem do guia e os modelos Haiku, Sonnet e Opus não mudam.

### Obscura (leitura de páginas)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\instalar-obscura.ps1
```

### Firecrawl local (opcional)

No terminal do WSL, dentro da pasta `firecrawl` deste projeto:

```bash
bash setup.sh
```

Se a distribuição não for `Ubuntu-22.04`, defina a variável de ambiente `OLA_WSL_DISTRO`
no Windows. O `stop` encerra a distribuição inteira, inclusive outros containers dela.

### Celular (opcional)

```powershell
winget install Genymobile.scrcpy
celular\parear-celular.cmd   # só na primeira vez
celular\abrir-celular.cmd    # espelha a tela
```

### MCPs no Claude Code digitado (opcional)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\instalar-mcps.ps1
```

## O que falar

| Quero | Falo |
|---|---|
| Chamar | "Olá Claude", depois a senha |
| Ler uma página | "Lê a página [endereço] e resume" |
| Pesquisar com o Firecrawl | "Pesquisa [assunto] no Firecrawl" |
| Abrir um site | "Abre o site [nome]" |
| Ver a bateria do celular | "Quanto de bateria tem meu celular?" |
| Abrir um app no celular | "No celular, abre o [app]" |
| Parar | "Pare" (ou "Pare Claude" enquanto ele fala) |
| Autorizar | "Confirmo" |
| Encerrar | "Tchau Claude" |

A imagem em `guia/guia.png` traz a lista maior de comandos do PC. Ela ainda não inclui o
celular nem a senha.

## Estrutura

```
assistente/   código do assistente de voz e ferramentas (web, celular, navegador, steam)
celular/      pareamento e espelhamento com scrcpy
firecrawl/    instalação do Firecrawl com Obscura (patch, Compose, start e stop)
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
assistente\venv\Scripts\python.exe tests\teste_seguranca.py   # sem rede
assistente\venv\Scripts\python.exe tests\teste_senha.py       # sem rede
assistente\venv\Scripts\python.exe tests\teste_nome.py        # sem rede
assistente\venv\Scripts\python.exe tests\teste_terminal.py    # sem rede
assistente\venv\Scripts\python.exe tests\teste_web.py         # usa rede, Obscura e Firecrawl
assistente\venv\Scripts\python.exe tests\teste_celular.py     # precisa do celular conectado
```

Em `teste_web.py` e `teste_celular.py`, o argumento `real` faz pedidos ao Claude e gasta
tokens.

## Limitações

- Só Windows.
- O texto digitado no celular sai sem acentos, e telas com vídeo podem não ser lidas.
- O patch do Firecrawl vale para o commit fixado em `firecrawl/setup.sh`.
- O Obscura ignora o proxy por contexto do Playwright; por isso o Compose o inicia com
  `--proxy` apontando para o filtro de rede interna do Firecrawl.

## Licenças de terceiros

`firecrawl/obscura.patch` modifica código do Firecrawl e segue a licença dele (AGPL-3.0).
Obscura (Apache-2.0), scrcpy (Apache-2.0), os modelos Vosk e Whisper e os pacotes Python
têm licenças próprias e não são redistribuídos aqui.
