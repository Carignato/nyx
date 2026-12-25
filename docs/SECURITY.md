# Segurança

O assistente executa comandos no seu computador e pode tocar na tela do seu celular. Use
sabendo o que cada proteção cobre.

## Proteções

| Proteção | Cobre | Não cobre |
|---|---|---|
| Senha por chamada | outra pessoa, TV ou vídeo acionando o assistente | quem ouviu ou gravou a senha; texto malicioso lido depois |
| "Confirmo" para excluir | exclusões reconhecidas no comando ou no botão | formas de apagar que a regra não reconhece |
| "Confirmo" no celular | botões com texto como enviar, pagar, instalar | ícones sem nome, tecla enter, toques em área sem texto |
| Filtro de rede interna | páginas tentando acessar a rede local | |
| `"confirmar": true` em um conector | todo uso daquele conector | o que o conector faz por conta própria |
| "Confirmo" nos e-mails | todo envio e resposta pelo Gmail, com destinatário, assunto e texto repetidos | o que você mesmo confirmar sem ouvir com atenção |
| Arquivos intocáveis | ferramentas que citem `password.json`, `gmail.json` ou as sessões dos mensageiros | um comando que esconda o nome do arquivo |
| "Confirmo" nas mensagens | todo envio pelo WhatsApp, Teams ou Facebook, com destinatário e texto repetidos | o que você mesmo confirmar sem ouvir com atenção |

A senha não reconhece quem está falando.

Com o microfone cortado por inatividade, a conversa continua liberada: quem estiver no
computador pode religá-lo com duplo clique na carinha ou Ctrl+Alt+M sem a senha. Para limitar
isso, a conversa termina sozinha quando o Windows é bloqueado (Win+L) ou depois de 30 minutos
cortada (`muted_minutes` em `listening.json`). Bloqueie o Windows ao sair de perto.

Os pedidos de "confirmo" acima são o padrão. Em **Painel > Permissões** você pode liberar ou
bloquear cada um: o que for liberado passa a ser feito **sem perguntar**. As linhas de "Minhas
regras" são instruções ao modelo, não uma barreira garantida.

## NVIDIA no lugar do Claude

Opcional e desligado por padrão. Com ele, o texto dos pedidos, o resultado das ferramentas
(mensagens, e-mails, telas do celular, arquivos lidos) e as instruções vão para a NVIDIA em vez
da Anthropic, sob os termos de teste da NVIDIA. Cada usuário usa a própria chave, criptografada
por DPAPI em `ai_engine.json`; as ferramentas da Nyx não podem ler nem alterar esse arquivo, e a
chave nunca vai para o git, os logs ou a linha de comando. O `claude.exe` fala com um tradutor
em `127.0.0.1` (`nvidia_proxy.py`), que exige um token novo a cada processo; a chave real não é
entregue ao `claude.exe`.

## Desenhar na tela

Quando você pede ajuda para achar algo ou pede um desenho, a ferramenta `screen` pode ler os
nomes dos controles visíveis e tirar uma foto do monitor em uso. Os nomes e a foto vão para o
Claude, como o resto da conversa: não peça com senha ou dado sigiloso à mostra. A foto é
apagada do disco logo depois de lida. Os desenhos não recebem cliques nem teclado. O texto
que aparece na tela é tratado como de terceiros, mas isso é instrução ao modelo, não garantia.

## Outro ponto de entrada (navegador de outro aparelho)

Vem desligado. Quem tiver o link de pareamento, estiver na mesma rede de casa do PC
e souber a senha falada controla o PC por voz. Não compartilhe o link nem o QR code.

**O que fica exposto na rede de casa**

- A porta TCP 8766 (HTTPS) nos endereços privados do PC (10/8, 172.16/12, 192.168/16) e, durante a
  conversa, uma porta UDP de áudio no mesmo endereço.
- A porta TCP 8768 (HTTP), nos mesmos endereços, só com links de vídeo assinados (veja
  "Transmitir para TV e celular" abaixo). Qualquer outro caminho nela responde 404.
- Só abre se o Windows tratar a rede como Privada e existir a regra do Firewall. A regra é criada
  pelo botão **Liberar** (com UAC), para o `pythonw.exe` da Nyx, perfil Privado e sub-rede local. A
  regra de áudio vale para qualquer porta UDP desse `pythonw.exe`, portanto outros programas em
  Python rodando com ele também ficam acessíveis por UDP na sua rede local.
- O botão também desativa regras antigas de bloqueio desse `pythonw.exe`.
- Qualquer aparelho da mesma sub-rede consegue abrir a página. Para conversar precisa do token do
  link; o servidor confere ainda o Host, a Origin e se o endereço é da sub-rede.
- O certificado é autoassinado e criado neste PC. A chave privada fica cifrada
  (`%LOCALAPPDATA%\Nyx\call_key.pem`, senha protegida por DPAPI) e fora do repositório. Como o
  aparelho não tem como validar o certificado sozinho, o aviso do navegador só é seguro de aceitar
  na sua própria rede; a janela do QR code mostra o início da impressão digital para comparar.
- Não há UPnP, redirecionamento de porta, STUN nem TURN. Não redirecione a porta no roteador.

**Regras**

- A senha falada é obrigatória: sem ela o servidor não liga, e se for apagada ele recusa conversas.
- Uma conversa por vez. Para trocar a chave: **Gerar link novo**.
- O link não aparece na janela principal nem nos logs, e as ferramentas da Nyx são proibidas de
  pedi-lo (`panel_api.py call-link`) ou de ler `call_token.json` e `call_key.pem`. Usar
  `panel_api.py` pelas ferramentas pede "confirmo".
- Só funciona na rede de casa: não há acesso de fora.
- **Ligar sozinho junto com o Windows** vem desmarcado. Desligue quando não for usar.

## Chat por texto

- O servidor do chat escuta só em 127.0.0.1:8767 e confere Host e Origin. Na rede, só existe
  pelo Outro ponto de entrada, com as mesmas checagens da ligação: Origin do próprio
  servidor, token de pareamento e senha falada configurada. Só as rotas do chat são repassadas.
- A janela do PC recebe um ingresso de uso único (60 s), trocado por um cookie HttpOnly e
  SameSite=Strict. Outros processos falam com o servidor com um segredo cifrado por DPAPI
  (`%LOCALAPPDATA%\Nyx\chat_secret.json`), protegido das ferramentas da Nyx como as senhas.
- A senha falada, digitada, abre o chat: sempre no celular e no PC quando existe uma senha.
  3 erros bloqueiam aquele aparelho por 5 minutos; 30 minutos sem escrever trancam de novo.
  O token sozinho não abre o chat. A senha nunca entra no histórico nem nos logs.
- Tudo que a Nyx faz pelo chat passa pelo mesmo `autorizar` da voz: a tabela de permissões
  (liberar, confirmar, bloquear), os arquivos protegidos e o "pare". Confirmar pelo celular
  vale como dizer "confirmo". Sem resposta em 2 minutos, ela não faz.

## Injeção de instruções

Mensagens, páginas e telas lidas entram no contexto do modelo. Um texto malicioso pode
tentar dar ordens ao assistente. Há regras no prompt para ignorá-las, mas isso **não é uma
barreira garantida**. Não peça para ler conteúdo de origem duvidosa e não use o controle do
celular com aplicativos de banco abertos.

## Mensagens

As conversas lidas no WhatsApp, Teams e Facebook vão para o modelo e podem conter ordens
escritas por outras pessoas. O prompt manda ignorá-las e todo envio pede "confirmo", mas
leia o que for repetido antes de confirmar. As sessões em `%LOCALAPPDATA%\Nyx\messengers`
dão acesso às suas contas: não as copie, não as sincronize com a nuvem e use **Desconectar**
num computador que não for seu.

## Gmail

A senha de app abre todo o e-mail da conta. Ela é digitada só na janela do configurador e
guardada criptografada pelo Windows (DPAPI), presa ao seu usuário neste PC: outro usuário ou
outro computador não a abre. Um programa rodando com o seu usuário consegue abrir, por isso o
Nyx recusa ferramentas que citem o arquivo. E-mails lidos vão para o modelo e podem conter
ordens de terceiros: confira o que for repetido antes de dizer "confirmo".

## Conectores extras

Cada conector é um programa rodando com o seu usuário. Instale só os de origem confiável,
fixe a versão e use `"confirmar": true` nos que enviam, compram ou alteram dados.

## Casa inteligente (Home Assistant)

O token de acesso do HA fica criptografado com DPAPI em `home_assistant.json` e nunca é impresso
nem enviado ao Claude. A Nyx só alcança os dispositivos que você liberou no painel e só chama os
serviços da lista `SERVICES`; fechaduras, alarmes, portões e o que você marcou como sensível
pedem "confirmo" (Permissões > Casa inteligente sensível). Em `http` o token trafega em texto na
rede local: não exponha o HA na internet por causa da Nyx. Detalhes em `docs/HOME_ASSISTANT.md`.

## Stremio

- O instalador do Stremio só é baixado de `https://dl.strem.io/` (link lido em
  stremio.com/downloads) e só abre se a assinatura Authenticode for válida e de *Smart Code
  OOD*; o painel pergunta antes. Arquivo com assinatura que não confere é apagado.
- O status da conta lê do Stremio Web só se há conta e os ids dos addons: nunca o e-mail, a
  chave da conta nem os links dos addons (podem levar chave de debrid).
- `assistente\stremio_addons.json` lista só os addons que já vêm no Stremio; a Nyx não traz nem
  instala addons de terceiros e não escolhe fontes por você.
- Com um serviço debrid (TorBox, por exemplo), o link do vídeo pode conter a sua chave de API.
  Ele fica em `stremio\phone\current.json` e vai para o aparelho para o qual você transmitir:
  não compartilhe esse arquivo nem o link.
- A página antiga do celular (porta 8787) não toca mais nada nem guarda código: só aponta para a
  página nova do hub. Ela só sobe se já tinha sido usada neste PC e sai na próxima versão.
- Addons de terceiros não são da Nyx nem do Stremio: instale só os que você confia.

## Transmitir para TV e celular

O servidor de vídeo do Stremio (porta 11470) não tem autenticação: quem alcança a porta pede
qualquer vídeo ou conversão a ele. Por isso a Nyx não entrega o endereço cru quando pode.

- **Links assinados** (`assistente/media_link.py`): `/m/<vence>/<escopo>/<assinatura>/<caminho>`.
  A assinatura é HMAC-SHA256 de vencimento + escopo, com uma chave derivada do token do ponto de
  entrada. Vence em 6 horas (um link com prazo maior é recusado). O escopo é um vídeo ou uma
  legenda exatos (caminho e consulta), ou a pasta de uma conversão HLS (`/hlsv2/nyx<id>/`); na
  conversão, o `mediaURL` precisa ser o vídeo para o qual o id foi feito (CRC32 confere), então o
  link não serve para o Stremio buscar outro endereço. `..` e `\` são recusados.
- **Proxy no hub** (`assistente/cast_hub.py`): confere o link e repassa a 127.0.0.1:11470 com
  Range, If-Range e HEAD; listas HLS são reescritas para continuar dentro da pasta assinada. O
  celular usa a porta 8766 (HTTPS, mesma origem da página); Chromecast, TVs DLNA e o VLC não
  aceitam o certificado do PC nem guardam cookie, então recebem o link na porta 8768 (HTTP). Na
  8768 só existe `/m/`; Host precisa ser o endereço do PC e o aparelho precisa estar na sub-rede.
  As respostas de vídeo levam `Access-Control-Allow-Origin: *` (o Chromecast pede assim); o
  link é a credencial.
- **Revogar:** **Gerar link novo** (Criar outro ponto de entrada) troca o token: todos os links de
  vídeo e todos os celulares pareados param na hora.
- **Sem o hub:** se o ponto de entrada estiver desligado ou a regra do Firewall não tiver a porta
  8768, as TVs recebem `http://<IP local>:11470/...` como antes (a resposta da Nyx diz isso em
  "SÓ SE PEDIREM" e o painel avisa). Celular navegador só funciona pelo hub.
- **Celular pareado:** o pareamento aceita o token do QR code ou um código de 6 números criado
  pelo painel (10 minutos, uso único, morre após 5 erros). O celular recebe um id e uma chave
  derivada (HMAC do token com o id); a chave não é gravada no PC, e `devices.json` não tem
  segredos. A página guarda id e chave no navegador e apaga o token do endereço. Remover o
  celular na lista fecha a página dele e recusa as próximas conexões.
- **Rotas locais** (`/cast/receivers`, `/cast/send`, `/cast/pair-code`, `/cast/drop`): só em
  127.0.0.1, com o token como Bearer, sem Origin (nenhuma página) e sem X-Forwarded-For.
- A página `/watch` não leva token, carrega `hls.js` do próprio hub (`assistente/vendor`,
  Apache-2.0, sem CDN) e tem CSP restrita.
- Descobrir aparelhos (SSDP e mDNS) só lê respostas da rede; nada é enviado a uma TV sem pedido.

## Rede

- Não publique as portas do `adb`, do Chrome (9333) ou do CDP no roteador.
- Use a depuração por Wi-Fi apenas em rede confiável e desligue quando não precisar.
- Se tiver servidor SSH na máquina: use chave em vez de senha, um usuário sem privilégio de
  administrador, restrinja a origem no firewall ou desligue o serviço.

