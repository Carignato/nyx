[English](README.md) | [Português](README.pt-BR.md)

# Nyx

Nyx is a voice assistant for Windows that speaks Portuguese and English. Say **"Hi Nyx"** or
**"Olá Nyx"**, ask, and it acts on your PC using the Claude Agent SDK. The wake word and speech
recognition run on your PC, and it asks for "confirm" before deleting or sending. When you cannot
find something on the screen, it circles it and points an arrow at it.

It runs commands on your machine: read [docs/SECURITY.md](docs/SECURITY.md) (in Portuguese) first.

## Install

You need Windows 10 or 11 (x64), a microphone and [Claude Code](https://claude.com/claude-code)
signed in to your account. An NVIDIA card is recommended.

1. Download `Nyx-Installer.exe` from [Releases](https://github.com/Carignato/nyx/releases/latest).
2. Check the SHA-256 shown there and run it. The file is not signed: click **More info > Run anyway**.
3. Open **Painel do Nyx** (Start menu > Nyx), sign in, create the spoken password and start.

The installer and the app screens are in Portuguese.

## Connectors

![Connectors page of the Nyx panel](docs/images/connectors.png)

- **WhatsApp, Teams and Messenger:** read and send messages.
- **Gmail:** check, read and send e-mail.
- **Android phone:** control it from the PC.
- **Stremio:** find films and series by voice and cast them.
- **Steam:** open games and screens.
- **Home Assistant:** lights, plugs, TV and gates.
- **Obscura and Firecrawl:** read and search the web.
- **Any MCP server:** add your own.

Details (in Portuguese): [connectors](docs/CONNECTORS.md), [configuration](docs/CONFIGURATION.md),
[development](docs/DEVELOPMENT.md).

Third-party code keeps its own license: `firecrawl/obscura.patch` is AGPL-3.0, and
[hls.js](assistente/vendor/hls.js-LICENSE.txt) is Apache-2.0.
