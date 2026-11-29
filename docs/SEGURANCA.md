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

A senha não reconhece quem está falando.

## Injeção de instruções

Mensagens, páginas e telas lidas entram no contexto do modelo. Um texto malicioso pode
tentar dar ordens ao assistente. Há regras no prompt para ignorá-las, mas isso **não é uma
barreira garantida**. Não peça para ler conteúdo de origem duvidosa e não use o controle do
celular com aplicativos de banco abertos.

## Conectores extras

Cada conector é um programa rodando com o seu usuário. Instale só os de origem confiável,
fixe a versão e use `"confirmar": true` nos que enviam, compram ou alteram dados.

## Rede

- A API do Firecrawl não tem autenticação e deve escutar só em `127.0.0.1`.
- Não publique as portas do `adb`, do Chrome (9333) ou do CDP no roteador.
- Use a depuração por Wi-Fi apenas em rede confiável e desligue quando não precisar.
- Se tiver servidor SSH na máquina: use chave em vez de senha, um usuário sem privilégio de
  administrador, restrinja a origem no firewall ou desligue o serviço.

## Antes de publicar um commit

Nunca versione `.env`, `senha.json`, `conectores.json`, perfis de navegador, `*.log` ou `*.jsonl`. Eles já
estão no `.gitignore`. Confira com `git status` antes de cada envio.
