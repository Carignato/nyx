[English](README.md) | [Português](README.pt-BR.md)

# Nyx

[![Demonstração da Nyx](docs/images/demo.gif)](https://github.com/Carignato/nyx/releases/download/v1.10.0/nyx-demo.mp4)

▶ [Assista ao vídeo completo com som (65 s)](https://github.com/Carignato/nyx/releases/download/v1.10.0/nyx-demo.mp4)
· [Versão em inglês](https://github.com/Carignato/nyx/releases/download/v1.11.0/nyx-intro-en.mp4)

A Nyx é uma assistente de voz para Windows que fala português e inglês. Diga **"Olá Nyx"** ou
**"Hi Nyx"**, faça o pedido e ela age no seu PC usando o Claude Agent SDK. O chamado e o
reconhecimento de fala rodam no seu PC, e ela pede "confirmo" antes de excluir ou enviar. Quando
você não acha algo na tela, ela contorna o item e aponta com uma seta.

Ela executa comandos na sua máquina: leia antes [docs/SECURITY.md](docs/SECURITY.md).

## Instalar

É preciso Windows 10 ou 11 (x64), microfone e o [Claude Code](https://claude.com/claude-code) com a
sua conta conectada. Placa NVIDIA é recomendada.

O Claude é o modelo padrão. Você pode escolher o **NVIDIA Nemotron 3.5 Super** com a sua própria
[chave da NVIDIA](https://build.nvidia.com/settings/api-keys), no instalador ou depois no Painel
(sem conta do Claude). O uso gratuito da NVIDIA é só para protótipo, até 40 pedidos por minuto.

1. Baixe o `Nyx-Installer.exe` em [Releases](https://github.com/Carignato/nyx/releases/latest).
2. Confira o SHA-256 mostrado lá e execute. O arquivo não é assinado: clique em
   **Mais informações > Executar assim mesmo**.
3. Escolha **English** ou **Português** na primeira janela. A escolha define o idioma do instalador, o
   idioma padrão da assistente (saudação e voz) e o do Painel.
4. Abra o **Painel do Nyx** (menu Iniciar > Nyx), entre na conta, crie a senha falada e inicie.

## Conectores

![Página Conectores do Painel do Nyx](docs/images/connectors.png)

- **WhatsApp, Teams e Messenger:** ler e enviar mensagens.
- **Gmail:** ver, ler e enviar e-mail.
- **Celular Android:** controlar pelo PC.
- **Stremio:** achar filmes e séries por voz e transmitir.
- **Steam:** abrir jogos e telas.
- **Home Assistant:** luzes, tomadas, TV e portões.
- **Obscura:** ler páginas da web.
- **Qualquer servidor MCP:** ligue o seu.

Detalhes: [conectores](docs/CONNECTORS.md), [configuração](docs/CONFIGURATION.md),
[desenvolvimento](docs/DEVELOPMENT.md).

Código de terceiros segue a licença própria: o [hls.js](assistente/vendor/hls.js-LICENSE.txt) é Apache-2.0.

## Licença

[MIT](LICENSE) para o código da Nyx. Partes de terceiros mantêm as próprias licenças (hls.js, ícones, modelos de voz); nomes e logos dos serviços são dos donos.

## Créditos

Música de fundo sob a voz ("Clean Soul"): Kevin MacLeod ([incompetech.com](https://incompetech.com)), licença [Creative Commons Atribuição 4.0](https://creativecommons.org/licenses/by/4.0/deed.pt-br). Use `"background_music": 0` no `config.json` para desligar.

Voz em português: o modelo de voz [Phonon](https://huggingface.co/gradium/phonon-40m-pt), da Gradium (baseado no Pocket TTS da Kyutai), e uma voz feita com ele vão em `assistente/phonon/`, sob [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/): **só para uso não comercial**. Veja `assistente/phonon/NOTICE.md`. O resto do projeto é MIT.
