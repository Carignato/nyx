<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/English-1f6feb?style=for-the-badge" alt="English"></a>
  <a href="README.pt-BR.md"><img src="https://img.shields.io/badge/Portugu%C3%AAs-555555?style=for-the-badge" alt="Português"></a>
</p>

<p align="center"><img src="assets/logo.png" width="260" alt="Nyx logo"></p>

# Nyx

Nyx is a voice assistant for Windows that speaks Portuguese and English. You say **"Hi Nyx"**
(English) or **"Olá Nyx"** (Portuguese), speak your
request, and it acts on the computer using the Claude Agent SDK. With **connectors**, it also
reads the web, controls an Android phone, reads and sends messages and handles your Gmail.

![Guide to what you can say (in Portuguese)](guide/guide.png)

**Before using it, read [docs/SECURITY.md](docs/SECURITY.md) (in Portuguese).** The assistant
runs commands on your machine.

## What it does

- Listens for the wake phrase offline (Vosk) and transcribes speech on your own PC (Whisper).
- Asks for a spoken password on every call (optional, recommended).
- Runs PowerShell commands and controls Chrome and Steam.
- Asks for "confirmo" ("I confirm") before deleting or sending.
- Shows a **face** on the screen (the jaguar from the logo) that sleeps, wakes up, listens,
  thinks and talks along with it.

## Installation

Requirements: Windows 10 or 11 (x64), a microphone and [Claude Code](https://claude.com/claude-code)
signed in to your account. An NVIDIA card is recommended for Whisper.

The installer and the app screens are in Portuguese.

1. Download `Nyx-Installer.exe` from the **Releases** page.
2. Double-click it and follow the screens. The file is not signed: check the SHA-256 from the
   Release and, if it matches, click **More info > Run anyway** (**Mais informações > Executar
   assim mesmo** on a Portuguese Windows).
3. When it finishes, use the **Painel do Nyx** (Nyx Panel, Start menu > Nyx) to sign in to
   your account, create the spoken password and start the assistant.

Prefer to install by hand? See [docs/CONFIGURATION.md](docs/CONFIGURATION.md) (in Portuguese).

## What to say

The wake phrase picks the language of that conversation. "Nyx" is pronounced "niks". If you
created a password, say it after the greeting, the same one in both languages.

| I want to | In English | In Portuguese |
|---|---|---|
| Call it | "Hi Nyx" | "Olá Nyx" |
| Open a website | "Open the website [name]" | "Abre o site [nome]" |
| Send a message | "Send a WhatsApp to [contact]: [text]", then "confirm" | "Manda no WhatsApp para [contato]: [texto]", depois "confirmo" |
| Check email | "Do I have new email?" | "Tenho e-mail novo?" |
| Stop | "Stop" | "Pare" (or "Pare Nyx" while it is talking) |
| Authorize | "Confirm" | "Confirmo" |
| End the conversation | "Bye Nyx" | "Tchau Nyx" |

In an English conversation, a few built-in commands (time, tokens, model, pause, game mode) are
still recognized and answered in Portuguese only. The image at the top has the longer list of
commands, in Portuguese.

## Talk from your phone

Use your phone's browser as Nyx's microphone and speaker. It is off until you turn it on, and it
works only inside your [Tailscale](https://tailscale.com) network.

Open the **Nyx panel** and click **Falar pelo celular** (the panel is in Portuguese). The window
checks each step by itself and shows a button for what is missing:

1. Tailscale installed on the PC (**Baixar**) and signed in (**Entrar**).
2. **HTTPS Certificates** enabled in your Tailscale admin console (**Abrir a página**).
3. **Serve** enabled: if it is not, clicking **Ligar** (turn on) shows a **Liberar** button with the
   page Tailscale reports.
4. Tailscale on the phone, signed in to the same account.
5. A spoken password. It is required: without it the call cannot be turned on.

Then click **Ligar**, open **QR code e link** and point the phone camera at the code. On the phone,
pick **Olá** (Portuguese) or **Hi** (English), tap **Falar / Talk**, allow the microphone and say
your spoken password as usual. **Desligar** turns it off. Check **Ligar sozinho junto com o
Windows** to keep it on after a restart (off by default). `start-call.cmd` and `stop-call.cmd` in
the `assistente` folder do the same from a terminal.

The link holds the pairing key: do not share it. **Gerar link novo** replaces the key and the old
link stops working. The server listens on the PC only, is published with `tailscale serve` (never
`funnel`), accepts one call at a time, and keeps the password and "confirm" rules. Anything that
opens a window on the PC (such as the Claude Code agent) still has to be answered on the PC. A long
silence ends the call.

## Voices

Both voices run on your PC, with no internet and without sending the text to anyone:

- **Brazilian Portuguese**: Kokoro's female voice `af_bella`. It has a slight foreign accent,
  but it is much faster than online voices (such as Microsoft's, which depend on your
  connection).
- **English**: the same voice.

The installer downloads the model (about 350 MB).

## Privacy

| Data | Where it goes |
|---|---|
| Microphone audio | Stays on the PC |
| Request text, screens, pages and connector results | Anthropic |
| Spoken voice | Stays on the PC: the voices are local |
| What you tell in the "Faça a Nyx te conhecer" (get to know me) interview | `about_me.md` on the PC; the text goes to Anthropic along with the conversations |
| Spoken password | Stays on the PC |

## Learn more

These documents are in Portuguese.

- [Connectors](docs/CONNECTORS.md): Obscura, Firecrawl, phone, messages, Gmail and how to
  plug in any MCP connector.
- [Configuration and use](docs/CONFIGURATION.md): panel and shortcuts, voice, form of
  address, the face, manual installation.
- [Development](docs/DEVELOPMENT.md): building the installer, structure, tests and
  limitations.
- [Architecture](docs/ARCHITECTURE.md) and [Security](docs/SECURITY.md).

## Third-party licenses

`firecrawl/obscura.patch` modifies Firecrawl code and follows its license (AGPL-3.0).
Obscura (Apache-2.0), scrcpy (Apache-2.0), the Vosk and Whisper models and the Python
packages have their own licenses and are not redistributed here.
