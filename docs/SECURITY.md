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

## Ligação pelo celular

Vem desligada. Quem tiver o link de pareamento, estiver na sua rede Tailscale e souber a senha
falada controla o PC por voz. Não compartilhe o link nem o QR code.

- A senha falada é obrigatória: sem ela o servidor não liga, e se for apagada ele recusa ligações.
- Para trocar a chave: Painel > Falar pelo celular > **Gerar link novo**.
- O link não aparece na janela principal nem nos logs, e as ferramentas da Nyx são proibidas de
  pedi-lo (`panel_api.py call-link`) ou de ler `call_token.json`. Usar `panel_api.py` pelas
  ferramentas pede "confirmo", como qualquer mudança no programa.
- Nunca publique o servidor com `tailscale funnel`. Com um Funnel ligado, a Nyx não liga.
- **Ligar sozinho junto com o Windows** vem desmarcado. Desligue quando não for usar.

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

## Rede

- A API do Firecrawl não tem autenticação e deve escutar só em `127.0.0.1`.
- Não publique as portas do `adb`, do Chrome (9333) ou do CDP no roteador.
- Use a depuração por Wi-Fi apenas em rede confiável e desligue quando não precisar.
- Se tiver servidor SSH na máquina: use chave em vez de senha, um usuário sem privilégio de
  administrador, restrinja a origem no firewall ou desligue o serviço.

