# Configuração e uso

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
| Tratamento e voz | Como o assistente chama você e qual voz usa (o nome dele é sempre Nyx) |
| Faça a Nyx te conhecer | Entrevista opcional por voz: a Nyx pergunta sobre você e guarda as respostas |
| Adicionar conectores | Liga conectores MCP extras |

Todas as janelas seguem o visual do instalador. Os `.cmd` antigos continuam funcionando e
só abrem a janela correspondente.

## Voz

Há três vozes, escolhidas no instalador (página **Voz**) e trocáveis depois em
**Painel do Nyx > Tratamento e voz** ou falando ("troque para a voz da Microsoft",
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

O nome do assistente é sempre **Nyx**: ele é fixo e não pode ser trocado. O tratamento
padrão é "senhor". O instalador pergunta como você quer ser chamado. Para trocar depois,
abra **Nyx > Tratamento e voz** no menu Iniciar e reinicie o assistente.

- Digite `-` para não usar tratamento.

## A carinha na tela

O instalador também coloca `Nyx-Carinha.exe` ao lado do projeto, e o `nyx.py` o abre junto
com o assistente. É uma janelinha sempre no topo, com a onça do logo, que mostra o que a
Nyx está fazendo: dormindo, acordando, ouvindo, pensando, trabalhando, falando ou sem
microfone. Cada estado muda a cor dos circuitos e o clima ao redor.

Quando ela está trabalhando, aparece um balão com um ícone animado do que ela está fazendo:
navegador, pesquisa na web, WhatsApp, Teams, Messenger, e-mail, celular, Steam e modo jogo
(controle), terminal, arquivos (lendo ou escrevendo), busca em arquivos e uma engrenagem para o
resto. O `estado.txt` leva a atividade como segunda palavra (`trabalhando whatsapp`).

Com o mouse:

| Ação | O que acontece |
|---|---|
| Passar o mouse | Os olhos seguem o ponteiro enquanto ele se mexe |
| Clique | Carinho: ela sorri e solta corações (dormindo, abre um olho e resmunga). Se estiver falando, o clique a faz parar, como "Pare Nyx" |
| Duplo clique, com ela dormindo | Acorda, como dizer "Olá Nyx" |
| Arrastar | Muda de lugar; ela se assusta e se inclina com o movimento |
| Roda do mouse | Muda o tamanho |
| Botão direito | Acordar agora, pausar ou retomar a escuta, escolher os olhos, tamanho e fechar |

"Pausar a escuta" faz a Nyx parar de ouvir o chamado até você retomar (estado "Pausada",
com um microfone riscado na tela).

- Posição, tamanho e modelo dos olhos ficam em `%LOCALAPPDATA%\Nyx\carinha.ini`
  (`olho=1` a `olho=6`).
- O estado vem de `%LOCALAPPDATA%\Nyx\estado.txt`, escrito por `assistente/estado.py`. As
  ordens do mouse vão para `comando.txt` (`acordar`, `pausar`, `retomar`, `parar`), que o
  `nyx.py` e a conversa leem e apagam.
- `Nyx-Carinha.exe --capturar <pasta>` gera uma imagem de cada estado, sem abrir janela, e
  `--olhos <pasta>` gera os 6 modelos de olhos.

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

Voltar ao [README](../README.md).
