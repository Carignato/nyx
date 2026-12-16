# Casa inteligente (Home Assistant)

## O que é o Home Assistant

O **Home Assistant (HA)** é um programa livre que fica ligado na sua casa e conversa com os
aparelhos: luzes, tomadas, TV, ar-condicionado, portões, fechaduras, aspirador. Ele já conhece
milhares de marcas ("integrações") e guarda cada aparelho como uma **entidade** (por exemplo
`light.sala` ou `media_player.tv_samsung`). A Nyx **não substitui** o HA: ela fala com ele pela
rede local e transforma frases como "desliga a TV e apaga a luz da sala" em comandos do HA.

Sem um HA funcionando na rede, este conector não faz nada.

## Onde rodar o HA

| Opção | Quando serve | Observação |
|---|---|---|
| **HA já existente** (mini PC, Raspberry Pi, NAS) | Você já tem | Só pegar endereço e token |
| **Home Assistant OS** num mini PC ou Raspberry Pi | O recomendado pelo projeto: o HA fica ligado 24 h, fora do PC | Mais simples e com todas as funções (add-ons) |
| **Máquina virtual** no PC (HA OS no VirtualBox/Hyper-V) | Para testar sem comprar nada | Só funciona com o PC ligado; use rede em modo "ponte" |
| **Docker** (`ghcr.io/home-assistant/home-assistant:stable`) | Se você já usa Docker | Sem add-ons. No Windows precisa de `network_mode: host`, que o Docker Desktop não oferece; por isso use VM ou WSL em rede espelhada |

A Nyx procura o HA sozinha (botão "Procurar na rede") nos nomes `homeassistant.local` /
`homeassistant` e na porta 8123 da sua rede local. A instalação do HA em si é por conta do
usuário: https://www.home-assistant.io/installation/.

## Como a Nyx fala com o HA

- **REST API** do HA, com um **token de acesso de longa duração** (perfil do HA > Segurança).
  `GET /api/states` lista entidades; `POST /api/services/<domínio>/<serviço>` executa uma ação
  (`light/turn_on`, `media_player/volume_set`...).
- O endereço e o token ficam em `%LOCALAPPDATA%\Nyx\home_assistant.json`. O token é
  criptografado com DPAPI (`secret_store.py`): só o seu usuário do Windows, neste PC, abre.
  Nunca vai para o Claude, para logs ou para a linha de comando.
- A ferramenta MCP `home` (arquivo `assistente/home_assistant.py`) recebe do Claude parâmetros
  estruturados: `action` (`list`, `state`, `run`) e `commands`, uma lista de
  `{target, service, data}`. Pedidos compostos viram vários commands na mesma chamada.
- A WebSocket API do HA (eventos em tempo real) não é usada: a Nyx pergunta o estado na hora.

## Passo a passo (também no painel: Conectores > Casa inteligente > Como conectar)

1. Tenha o HA ligado na mesma rede do PC.
2. No HA: clique no seu nome (canto inferior esquerdo) > aba **Segurança** > **Tokens de acesso
   de longa duração** > **Criar token**, nome `Nyx`. Copie o texto (só aparece uma vez).
3. No Painel do Nyx > Conectores > **Casa inteligente** > aba **Como conectar**: clique em
   **Procurar na rede** (ou digite `http://IP-do-HA:8123`), cole o token e clique em **Conectar**.
4. Aba **Dispositivos** > **Sincronizar com o Home Assistant**. Os aparelhos vêm desmarcados.
   Marque os que a Nyx pode usar, escreva o nome que você fala (vários, separados por vírgula:
   `TV, televisão`) e marque **Sensível** nos que exigem "confirmo". Clique em **Salvar**.
5. Chame a Nyx de novo e fale: "liga a luz da sala".

**Adicionar um aparelho novo:** adicione-o no HA (como qualquer integração) e clique em
**Sincronizar**; ele aparece na lista. Não se edita arquivo.

## TV Samsung (Samsung CU8000 e similares, Tizen)

- A Nyx já transmite filmes para a TV por DLNA (`cast.py`). DLNA só reproduz mídia: **não liga,
  não desliga e não muda o volume**.
- Para isso use a integração **Samsung Smart TV** do HA: Configurações > Dispositivos e
  serviços; a TV costuma aparecer em "Descobertos". A TV mostra um pedido de permissão (use o
  controle remoto e escolha Permitir). Ela vira `media_player.<nome>`.
- Ligar: o HA usa Wake-on-LAN (a TV precisa estar na mesma rede, com "Ligar com celular"
  ativado) ou o `turn_on` por rede quando a TV está em espera. Desligar, volume, mudo, fonte e
  play/pause funcionam pelo `media_player`.

## Segurança

- Só as entidades que **você marcou** no painel existem para a Nyx; o resto do HA fica
  inalcançável. O `entity_id` enviado ao HA sempre vem dessa lista, nunca de texto livre.
- Só os serviços da tabela `SERVICES` (`home_assistant.py`) são aceitos: ligar/desligar,
  volume, abrir/fechar, trancar... Nada de reiniciar o HA, `shell_command` ou apagar coisas.
- **Sensível** (fechaduras, alarmes, portões, sirenes, válvulas e o que você marcar): a Nyx repete
  o que vai fazer e espera "confirmo". Em Permissões > "Casa inteligente sensível" você troca
  para Liberado ou Bloqueado.
- O token viaja em um cabeçalho HTTP pela rede local. Em `http` ele pode ser lido por quem
  estiver na sua rede: não use Wi-Fi de visitantes e **não exponha o HA na internet** por causa
  da Nyx. Se o seu HA tem `https` válido, prefira esse endereço.
- Para revogar: apague o token no seu perfil do HA (e/ou "Desconectar" no painel).

## Arquivos

| Arquivo | Para que serve |
|---|---|
| `assistente/home_assistant.py` | cliente da API, lista de dispositivos, ferramenta MCP `home` |
| `assistente/panel_api.py` | comandos `ha-status`, `ha-salvar`, `ha-procurar`, `ha-sincronizar`, `ha-dispositivos`, `ha-gravar`, `ha-chamar`, `ha-desconectar` |
| `assistente/conversation.py` | liga a ferramenta e pede confirmação nos sensíveis |
| `assistente/permissions.py` | linha "Casa inteligente sensível" |
| `assistente/voice_rules.md` | como a Nyx usa o HA por voz |
| `installer/Screens.cs`, `installer/Panel.cs` | janela `--tela home` e o cartão em Conectores |
| `tests/test_home_assistant.py` | testes com um HA falso, sem rede |
| `%LOCALAPPDATA%\Nyx\home_assistant.json` | endereço, token (DPAPI), nomes e marcas dos dispositivos |

## Limites desta versão

Só controla e lê o estado de aparelhos. Não lê sensores (temperatura, consumo), não cria
automações e não ouve eventos. Dá para acrescentar depois.
