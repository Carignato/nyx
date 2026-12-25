# Configuração e uso

## Atalhos e painel

O instalador cria o atalho **Nyx** na área de trabalho (abre o Painel do Nyx) e a pasta
**Nyx** no menu Iniciar, com um atalho para cada tarefa:

| Atalho | O que faz |
|---|---|
| Painel do Nyx | Tudo num só lugar, em cinco seções (veja abaixo) |
| Iniciar o Nyx | Liga o assistente agora (caso ele não inicie sozinho) |
| Conectar mensagens | WhatsApp, Teams, Facebook e Gmail, com teste de envio que confere se a mensagem saiu |
| Parear celular | Mostra se o Android está conectado; conecta, pareia e espelha (scrcpy) |
| Outro ponto de entrada | Conversar com a Nyx pelo navegador de outro aparelho: passos, ligar, desligar e QR code |
| Criar senha falada | Cadastra ou troca a senha e testa pela voz |
| Tratamento | Como o assistente chama você (o nome dele é sempre Nyx) |
| Faça a Nyx te conhecer | Entrevista opcional por voz: a Nyx pergunta sobre você e guarda as respostas |
| Adicionar conectores | Liga conectores MCP extras |

O Painel do Nyx tem um menu à esquerda. Cada informação aparece em uma seção só:

| Seção | O que tem |
|---|---|
| Início | Assistente (rodando ou parado, Iniciar agora), Conta do Claude (Entrar) e Modelo de IA (Claude ou NVIDIA) |
| Conectores | Cartões com o logo de cada serviço: WhatsApp, Teams, Messenger, Gmail, Celular Android, Stremio, Steam e Outros conectores. Clicar abre a janela do serviço |
| Conversa | Tratamento, Faça a Nyx te conhecer e Outro ponto de entrada |
| Segurança | Senha falada e Permissões e Minhas regras |
| Sistema | Iniciar com o Windows, pasta da instalação e versão |

Os logos vêm do Simple Icons; origem e licença em `assets/icons/CREDITS.md`. Para testar uma
seção: `Nyx-Panel.exe --secao conectores --capturar <png>`.

Todas as janelas seguem o visual do instalador. Os `.cmd` antigos continuam funcionando e
só abrem a janela correspondente.

"Parear celular" é a Nyx mexendo no celular; "Outro ponto de entrada" é você falando com a Nyx
de outro aparelho, só na rede de casa. Os passos estão em
[Outro ponto de entrada](#outro-ponto-de-entrada), no fim desta página. Ligar junto com o Windows grava o
valor `NyxCall` em `HKCU\...\Run` (`call_server.py autostart`, que espera a rede; o resultado fica
em `assistente\call_autostart.log`). Se o antivírus tiver um firewall próprio, libere nele a porta
TCP 8766.

Embaixo da carinha, uma legenda mostra os comandos de voz: "Olá Nyx" (chamar), "Pare Nyx" (parar), "Tchau Nyx" (encerrar a conversa), "Modo pausa" (parar de ouvir; volte pelo menu da carinha) e "Modo jogo".

## Modelo de IA: Claude ou NVIDIA

O **Claude** é o padrão. Dá para escolher o **NVIDIA Nemotron 3.5 Super** no instalador (passo
Personalizar) ou, a qualquer momento, em **Painel > Início > Modelo de IA**. Vale a partir da
próxima conversa.

1. Crie a sua chave em [build.nvidia.com](https://build.nvidia.com/settings/api-keys).
2. No Painel, cole a chave, clique em **Testar a NVIDIA** e depois em **Salvar**. A chave fica
   criptografada pelo Windows (DPAPI) em `%LOCALAPPDATA%\Nyx\ai_engine.json`.
3. O ID do modelo pode ser trocado no mesmo lugar (padrão `nvidia/nemotron-3.5-super-vl-120b-a12b`).
   Se a conta não tiver acesso, o teste avisa; a Nyx não troca de modelo sozinha.

O Claude Code continua sendo o agente, então ele precisa estar instalado, mas com a NVIDIA não é
preciso entrar em conta do Claude. As ferramentas, as permissões e o "confirmo" são os mesmos.

Limites com a NVIDIA:

- Uso gratuito só para protótipo e desenvolvimento, não para produção, até 40 pedidos por minuto.
  Um pedido falado pode gastar vários (um por passo com ferramenta). No erro 429, espere cerca
  de um minuto.
- Sem a ferramenta WebSearch (a pesquisa abre o Bing no navegador do assistente) e sem subagentes.
- O modelo só lê texto: fotos de tela (`screen look`) e imagens são trocadas por um aviso.
- Há um só modelo: "muda pro Opus" não se aplica. "Esforço alto" liga o raciocínio do Nemotron;
  nos outros níveis ele fica desligado, para a voz começar logo.
- Modelos que não são do Claude não têm suporte oficial no Claude Code: uma atualização dele
  pode quebrar essa opção. A qualidade em tarefas longas pode ser menor.

## Chat por texto

Painel do Nyx > Conversa > **Chat por texto** (ou clique direito na carinha > **Escrever para a
Nyx**). Escreva e tecle Enter (Shift+Enter quebra a linha). Se houver senha falada, digite-a
uma vez. No celular, abra o Outro ponto de entrada e toque em **Escrever em vez de falar**, ou
use **Chat com a Nyx** na página do Stremio. O botão Parar funciona como dizer "pare".

## Permissões e Minhas regras

No Painel, **Permissões** define, para cada tipo de ação, se a Nyx faz direto (liberar), pede
"confirmo" ou recusa (bloquear): excluir, enviar mensagens, enviar e-mails, ações sensíveis no
celular e conectores marcados. Duas linhas merecem atenção: **Mexer no programa da Nyx** (quando você pede, ela edita os próprios
arquivos: antes de cada arquivo faz uma cópia .bak, confere a sintaxe e avisa que é preciso reiniciar)
e **Mexer na sua tela** (digitar, clicar ou trazer janelas para a frente por cima do que você está
usando). Arquivos de senha ou sessão são sempre bloqueados. O padrão é pedir confirmação.

Em **Minhas regras** você descreve uma ação em texto e escolhe o que ela deve fazer (pedir
confirmação, fazer direto, fazer e avisar ou não fazer). Essas linhas são instruções para o
modelo: não criam habilidade nova. Quando falta uma habilidade, a Nyx pergunta "Quer que eu anote o pedido?" e só com um sim anota em
`%LOCALAPPDATA%\Nyx\requests_for_claude.md` (botão **Ver pedidos para o Claude**).

Tudo fica em `%LOCALAPPDATA%\Nyx\permissions.json`.

## Lista de tarefas na tela

Quando você pede algo com vários passos ou que demora (instalar, baixar, configurar, organizar
arquivos), a Nyx abre uma janelinha no canto inferior direito do monitor principal com a lista de
passos. Cada passo mostra um círculo vazio (pendente), um círculo laranja girando (em andamento) e
um check verde (feito); um passo que falha fica vermelho. No fim aparece "Concluído" e o botão
**OK**: a lista fica na tela até você clicar, para saber que terminou de verdade, e então some
com um efeito gradual. A janela nunca toma o foco e, enquanto a lista roda, o clique passa
direto. A Nyx monta a lista pela ferramenta `tarefas` (`assistente/tasks.py`); a janela é
`assistente/task_overlay.py`, um processo à parte que lê `%LOCALAPPDATA%\Nyx\tasks.json`.

## Por baixo dos panos

A Nyx executa tudo em segundo plano, sem abrir janelas, trazer janelas para a frente nem digitar ou
clicar por cima do que você está vendo. Se só der pela tela, ela avisa antes. O comando que usa
`SendKeys`, `AppActivate`, `SetForegroundWindow`, mouse ou teclado simulados passa pela linha
**Mexer na sua tela** das Permissões.

## Modo jogo

Diga qualquer frase com "modo jogo" ("vou jogar, ativa o modo jogo pra mim"). A Nyx liga o
Bluetooth, fecha o que atrapalha e, se existir o arquivo `assistente/game_mode_music.mp3` (pessoal,
nunca publicado), toca a música desde o começo enquanto configura e, ao terminar, abaixa o volume e
diz "Boa jogatina." Sem o arquivo, só fala.
## Zoom e desconexão do celular

Peça "dá um zoom na imagem" (ou "diminui o zoom"): a Nyx faz o gesto de pinça usando o
servidor do scrcpy. "Desconecta o celular" corta só a ligação do computador (adb). A depuração
por Wi-Fi continua ligada no aparelho. Para voltar, peça "conecta o celular" ou use
**Parear celular** no Painel.

## A carinha sumiu

Diga "mostra a carinha". Se ela estava fechada, volta no lugar de antes; se estava aberta e
fora de vista, vai para o canto da tela principal.

## Agente da Nyx no Claude Code

Diga "aciona o agente da Nyx" (pode juntar a tarefa: "aciona o agente da Nyx para corrigir a
carinha"). A Nyx repete e pede "confirmo"; então abre o Claude Code num terminal visível com o
`nyx-agent`, no modo de permissão normal. O que a sessão pedir você aprova na janela, nunca por
voz. Segue a linha "programa" das Permissões.

Precisa do Claude Code instalado. O instalador leva o `nyx-agent` junto (`.claude\agents\nyx-agent.md` na
pasta de instalação) e, sem configuração, a Nyx usa a própria pasta de instalação como projeto. Para
apontar outro clone do repositório, crie `%LOCALAPPDATA%\Nyx\agent_session.json`:

```json
{"repo_path": "C:\\caminho\\do\\repositorio\\nyx"}
```

(O caminho acima é só um exemplo: use a pasta onde você clonou o repositório.)

## Se a carinha sumir

O arquivo `%LOCALAPPDATA%\Nyx\face.log` registra quando ela abre, fecha (e por quê) ou falha.

## Modo pausa

Diga "modo pausa" (ou "para de me ouvir") durante a conversa: a Nyx para de ouvir o microfone.
Para voltar, clique com o botão direito na carinha e escolha **Retomar a escuta**.

## Subagentes (Haiku orquestra, Sonnet e Opus ajudam)

Com o interruptor ligado, o Haiku continua atendendo sozinho o que é simples (processos, abrir
programas, pesquisa simples, conversa curta) e delega o resto a subagentes do Agent SDK:
`integracoes` (Sonnet: Gmail, WhatsApp, Teams, Facebook e Stremio), `codigo` (Opus: programar) e
`raciocinio` (Opus: planejar e opinar). Quando delegar está em `assistente\voice_rules.md`
(bloco `DELEGACAO`) e as definições em `assistente\subagents.py`.

- Ligar: `"subagents": true` em `%LOCALAPPDATA%\Nyx\config.json`.
- Desligar: `"subagents": false` (ou apagar a chave), ou a variável de ambiente `NYX_SUBAGENTS=0`
  (vence o arquivo). `NYX_SUBAGENTS=1` liga só naquele processo. Padrão: desligado.
- A confirmação por voz, a tabela do painel e o "Pare Nyx" valem também dentro dos subagentes.
  Subagente em segundo plano é proibido (a resposta tem de voltar na mesma vez).
- As "Minhas regras" são copiadas no prompt do `integracoes` ao abrir a conversa; mudanças no
  painel só valem na próxima sessão.
- O modelo trocado por voz ("troca pro Opus") continua trocando o modelo do orquestrador.
- Testes: `tests\test_subagents.py` (sem rede); `try_subagents.py` e `try_stop.py` gastam tokens.

## Voz

O Nyx usa duas vozes locais, sem internet e sem enviar o texto a ninguém. Não há escolha de voz:

| Idioma | Voz |
|---|---|
| Português | Phonon, voz masculina `butler-light` (vai junto, só uso não comercial); sem os arquivos, Kokoro `af_bella` |
| Inglês | Kokoro, voz feminina `af_bella` |

Os dois idiomas usam o mesmo modelo (cerca de 350 MB), em `assistente\kokoro\`; o instalador baixa
tudo, e o assistente baixa o que faltar ao abrir. Cada frase vai para a voz do seu idioma. Nomes de
marcas e palavras em inglês comuns (Google, WhatsApp, e-mail...) são reescritos em `voice.py` do jeito que
um brasileiro fala; para acrescentar mais uma, basta uma linha na tabela `PRONUNCIAS`.

#### Música de fundo

Enquanto a Nyx fala no PC, toca `assistente/background_music.mp3` ("Clean Soul", Kevin MacLeod,
incompetech.com, licença CC BY 4.0). O volume é `background_music` em `config.json`, de 0 (desligada) a 100;
o padrão é 15. Sem o arquivo, ou em chamada pelo celular, não há música.

### Efeito da voz em português

Com a voz masculina (Phonon) instalada, a fala em português passa por um acabamento inspirado no J.A.R.V.I.S.
(`voice_effect.py`). Para mudar, edite `voice_effect` em `%LOCALAPPDATA%\Nyx\config.json` e reinicie a Nyx:
`"jarvis"` (padrão), `"jarvis_subtle"` (mais discreto) ou `"original"` (sem efeito). Para ligar ou desligar
um efeito: `{"preset": "jarvis", "effects": {"room": false}}` (`eq`, `room`, `limiter`).

A voz usada é `assistente/phonon/butler-light.safetensors`; sem ela, `butler.safetensors`. Se existir
`assistente/phonon/opening.wav` (24 kHz, estéreo), ele toca antes da resposta ao "Olá Nyx".

## Faça a Nyx te conhecer

Botão opcional na última página do instalador e no Painel. A Nyx abre uma conversa por voz
(em português) e pergunta nome, como você quer ser chamado, trabalho,
gostos, rotina e como prefere que ela fale. Diga "pular" para passar uma pergunta e "pare"
para encerrar. Nessa conversa ela não tem terminal, navegador nem arquivos: só anota. As
respostas ficam em `%LOCALAPPDATA%\Nyx\about_me.md` e as conversas normais passam a usá-las.
Apague o arquivo para ela esquecer tudo. Ela não pede nem anota senhas, documentos, cartões ou
endereço.

### Chamar em inglês: "Hi Nyx"

"Olá Nyx" abre a conversa em português e "Hi Nyx" abre em inglês, com a mesma voz Kokoro
`af_bella` falando inglês. A escolha vale só para aquela chamada e nada é gravado no
`config.json`. A senha é a mesma nos dois casos. Na conversa em inglês valem também "confirm"
e "bye Nyx", e dá para voltar ao português dizendo "speak Portuguese". O duplo clique na
carinha abre em português. O "Hi Nyx" precisa do modelo em `assistente\model-en`, baixado pelo
`scripts\install.ps1`.

### Inglês

O Whisper detecta quando você fala inglês: a resposta sai em inglês, com voz de inglês, e o
programa espera um pouco mais quando a frase parece incompleta. Peça "fale só em inglês" para fixar o
modo e "volte para português" para sair.

## Quanto a Nyx espera você terminar de falar

Ela encerra a sua fala depois de um tempo de silêncio, que depende do que já ouviu:

| O que você disse | Espera |
|---|---|
| "confirmo", "pare", "tchau" | 0,7 s |
| só "sim", "não", "ok" | 1 s |
| frase com ponto ou interrogação | 1,3 s |
| frase sem pontuação | 1,8 s |
| frase que termina em "e", "que", "para", vírgula ou reticências | 2,5 s |

Em inglês, a frase sem pontuação espera 2,5 s.

Para ajustar, crie `%LOCALAPPDATA%\Nyx\listening.json` com `{"pause_seconds": 2.5}`. O padrão
é 1.8 (aceita de 0.8 a 5). Aumente se ela ainda cortar você; diminua se demorar a responder.
Os três últimos tempos da tabela acompanham esse valor. Vale a partir da próxima frase.

## Quando a Nyx sabe que você fala com ela

Depois do "Olá Nyx" e da senha, a conversa fica aberta, mas ela só atende:

- frases com o nome dela em qualquer lugar ("Nyx, abre o navegador", "abre o navegador, Nyx");
  o programa aceita também como o Whisper costuma escrever o nome (Nix, Onyx, Nick...);
- qualquer frase que você **comece** até 8 s depois de ela terminar de falar (20 s quando ela
  fez uma pergunta), ou logo depois de você fazer um pedido (para corrigir);
- "confirmo" quando ela pediu confirmação, e "pare" a qualquer momento.

O resto é descartado no próprio computador: não vai ao Claude, não vira pedido e o texto não
entra no `conversation.log` (só "Fala sem o nome, ignorada"). Se uma frase dentro da janela
claramente não for para ela, o Claude responde em silêncio. Dizer só "Nyx" responde "Pois não"
e abre a janela. Diga "Nyx, escute tudo" para dispensar o nome até o fim da conversa e "Nyx,
só com o nome" para voltar.

## Microfone cortado por privacidade

Depois de 3 minutos sem ninguém falar com ela, a Nyx avisa e **fecha o microfone** (nada é
gravado nem transcrito). A carinha mostra "Microfone cortado". A conversa continua guardada:
para voltar, dê **duplo clique na carinha**, use o menu dela (**Ligar o microfone**) ou aperte
**Ctrl+Alt+M**. Não precisa de "Olá Nyx" nem de senha, e a próxima frase dispensa o nome.

Por segurança, se o Windows for bloqueado ou se passarem 30 minutos com o microfone cortado,
a conversa termina e a próxima vez volta a pedir "Olá Nyx" e a senha.

Ajustes em `listening.json` (todos opcionais):

| Chave | Padrão | O que faz |
|---|---|---|
| `require_name` | `true` | `false` volta ao jeito antigo: atende qualquer frase |
| `follow_up_seconds` | 8 | janela sem nome depois da fala dela |
| `question_follow_up_seconds` | 20 | a mesma janela quando ela pergunta algo |
| `mute_after_seconds` | 180 | silêncio até cortar o microfone (30 a 3600) |
| `muted_minutes` | 30 | quanto tempo a conversa espera com o microfone cortado (1 a 240) |

## Nome e tratamento

O nome do assistente é sempre **Nyx**: ele é fixo e não pode ser trocado. O tratamento
padrão é "senhor". O instalador pergunta como você quer ser chamado. Para trocar depois,
abra **Nyx > Tratamento** no menu Iniciar e reinicie o assistente.

- Digite `-` para não usar tratamento.

## A carinha na tela

O instalador também coloca `Nyx-Face.exe` ao lado do projeto, e o `nyx.py` o abre junto
com o assistente. É uma janelinha sempre no topo, com a onça do logo, que mostra o que a
Nyx está fazendo: dormindo, acordando, ouvindo, pensando, trabalhando, falando ou sem
microfone. Cada estado muda a cor dos circuitos e o clima ao redor.

Quando ela está trabalhando, aparece um balão com um ícone animado do que ela está fazendo:
navegador, pesquisa na web, WhatsApp, Teams, Messenger, e-mail, celular, Steam e modo jogo
(controle), terminal, arquivos (lendo ou escrevendo), busca em arquivos e uma engrenagem para o
resto. O `state.txt` leva a atividade como segunda palavra (`trabalhando whatsapp`).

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
com um microfone riscado na tela). "Microfone cortado" (lilás) é outra coisa: a conversa segue
aberta com o microfone fechado; duplo clique ou o menu **Ligar o microfone** religam.

Enquanto o microfone está cortado, a carinha dá lugar a uma onça-pintada de corpo inteiro, no
mesmo estilo low-poly, vivendo cenas em ordem aleatória (cerca de 13 segundos cada): brincando
com os filhotes, subindo numa árvore e deitando no galho, andando, cochilando num galho,
se espreguiçando e caçando uma borboleta. O microfone riscado continua no alto, num selo escuro,
e a etiqueta "Microfone cortado" continua embaixo. Ao religar o microfone, volta a carinha.

- Posição, tamanho e modelo dos olhos ficam em `%LOCALAPPDATA%\Nyx\face.ini`
  (`olho=1` a `olho=6`).
- O estado vem de `%LOCALAPPDATA%\Nyx\state.txt`, escrito por `assistente/state.py`. As
  ordens do mouse vão para `command.txt` (`acordar`, `pausar`, `retomar`, `parar`, `microfone`), que o
  `nyx.py` e a conversa leem e apagam.
- `Nyx-Face.exe --capturar <pasta>` gera uma imagem de cada estado (e `jungle.png`, com seis
  quadros de cada cena da onça), sem abrir janela, e
  `--olhos <pasta>` gera os 6 modelos de olhos.

## Instalação manual

Escolha uma pasta definitiva antes: a inicialização automática grava o caminho.

```powershell
# 1. Assistente (ambiente, modelos, nome do assistente e como chamar você)
powershell -ExecutionPolicy Bypass -File scripts\install.ps1

# 2. Senha falada (digite apenas nessa janela): menu Iniciar > Nyx > Criar senha falada
assistente\set-password.cmd

# 3. Iniciar junto com o Windows (vale a partir do próximo logon)
assistente\venv\Scripts\python.exe assistente\nyx.py --instalar

# Para começar agora
assistente\venv\Scripts\pythonw.exe assistente\nyx.py
```

Voltar ao [README](../README.md).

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


## Idioma (`language`)

O instalador pergunta o idioma na primeira janela (`pt` ou `en`) e grava `"language"` em
`%LOCALAPPDATA%\Nyx\config.json` (`configure.py --language en`). Com `en`, "Olá Nyx" e "Hi Nyx"
abrem a conversa em inglês (saudação e voz Kokoro feminina em inglês), e o Painel e a carinha
aparecem em inglês. Sem a chave, tudo continua em português. `NYX_LANGUAGE=en` força o idioma das
telas (testes). Ainda só em português: as outras janelas do Painel e a senha falada.
