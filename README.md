[English](README.md) | [Português](README.pt-BR.md)

# Nyx

[![Nyx demo](docs/images/demo-en.gif)](https://github.com/Carignato/nyx/releases/download/v1.11.0/nyx-intro-en.mp4)

▶ [Watch the full video with sound (65 s, in English)](https://github.com/Carignato/nyx/releases/download/v1.11.0/nyx-intro-en.mp4)
· [Portuguese version](https://github.com/Carignato/nyx/releases/download/v1.10.0/nyx-demo.mp4)

Nyx is a voice assistant for Windows that speaks Portuguese and English. Say **"Hi Nyx"** or
**"Olá Nyx"**, ask, and it acts on your PC using the Claude Agent SDK. The wake word and speech
recognition run on your PC, and it asks for "confirm" before deleting or sending. When you cannot
find something on the screen, it circles it and points an arrow at it.

It runs commands on your machine: read [docs/SECURITY.md](docs/SECURITY.md) (in Portuguese) first.

## Install

You need Windows 10 or 11 (x64), a microphone and [Claude Code](https://claude.com/claude-code)
signed in to your account. An NVIDIA card is recommended.

Claude is the default model. You can instead pick **NVIDIA Nemotron 3.5 Super** with your own
[NVIDIA API key](https://build.nvidia.com/settings/api-keys), in the installer or later in the Panel
(no Claude account needed). NVIDIA's free use is for prototyping only, up to 40 requests a minute.

1. Download `Nyx-Installer.exe` from [Releases](https://github.com/Carignato/nyx/releases/latest).
2. Check the SHA-256 shown there and run it. The file is not signed: click **More info > Run anyway**.
3. Pick **English** or **Português** in the first window. The choice sets the installer language, the
   assistant's default language (greeting and voice) and the Nyx Panel language.
4. Open **Nyx Panel** (Start menu > Nyx), sign in, create the spoken password and start.

The installer, the panel home and connectors pages, and the face are translated. The other panel
windows and the docs are still Portuguese only.

## Connectors

![Connectors page of the Nyx panel](docs/images/connectors.png)

- **WhatsApp, Teams and Messenger:** read and send messages.
- **Gmail:** check, read and send e-mail.
- **Android phone:** control it from the PC.
- **Stremio:** find films and series by voice and cast them.
- **Steam:** open games and screens.
- **Home Assistant:** lights, plugs, TV and gates.
- **Obscura:** reads web pages.
- **Any MCP server:** add your own.

Details (in Portuguese): [connectors](docs/CONNECTORS.md), [configuration](docs/CONFIGURATION.md),
[development](docs/DEVELOPMENT.md).

Third-party code keeps its own license: [hls.js](assistente/vendor/hls.js-LICENSE.txt) is Apache-2.0.

## License

[MIT](LICENSE) for Nyx's own code. Third-party parts keep their own licenses (hls.js, icons, voice models); service names and logos belong to their owners.

## Credits

Background music under the voice ("Clean Soul"): Kevin MacLeod ([incompetech.com](https://incompetech.com)), licensed under [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). Set `"background_music": 0` in `config.json` to turn it off.

Portuguese voice: the [Phonon](https://huggingface.co/gradium/phonon-40m-pt) text-to-speech model by Gradium (built on Kyutai Pocket TTS) and a voice made with it ship in `assistente/phonon/`, under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/): **non-commercial use only**. See `assistente/phonon/NOTICE.md`. The rest of the project is MIT.
