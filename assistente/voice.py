"""Local voices: Portuguese in Phonon (designed butler voice) when its files are present, otherwise Kokoro (af_bella),
which also speaks English. No network, no graphics card.

Each sentence goes to the voice of its language. Both produce 24 kHz mono audio.
"""
import re

import numpy as np

import kokoro_voice
import phonon_voice
import voice_effect

TAXA = 24000
OPENING = phonon_voice.PASTA / "opening.wav"     # optional sound of the wake reply, only on this PC
OPENING_VOICE_AT = 2.57                         # seconds: when the voice comes in
OPENING_LEVEL = 0.11                            # loudness of the voice the sound was balanced for

# Brand names and English words that the Portuguese voice reads as if they were Portuguese. Each one is
# respelled the way a Brazilian says it; the English voice never goes through this table.
PRONUNCIAS = {
    "google": "Gúgol", "gmail": "Jimêil", "whatsapp": "Uótsap", "youtube": "Iutiúbi",
    "facebook": "Feicebuque", "messenger": "Mêssenjer", "instagram": "Ínstagram", "tiktok": "Tiquetóqui",
    "teams": "Tims", "steam": "Stim", "spotify": "Spotifái", "netflix": "Nétflix", "discord": "Discórdi",
    "telegram": "Telegrã", "windows": "Uíndous", "chrome": "Crôm", "firefox": "Fáiarfóx",
    "outlook": "Áutluk", "android": "Andróide", "iphone": "Aifôn", "bluetooth": "Blutúf",
    "wi-fi": "Uaifai", "wifi": "Uaifai", "e-mail": "imêil", "e-mails": "imêils", "email": "imêil",
    "emails": "imêils", "online": "onláin", "offline": "oflain", "app": "épi", "apps": "épis",
    "claude": "Clôd", "nyx": "Níks", "ok": "oquei", "pc": "pê cê", "usb": "u ésse bê",
    "aliexpress": "Aliéxpress", "amazon": "Amázon", "shopee": "Chópi", "uber": "Úber", "ifood": "Aifúdi",
    "twitter": "Tuíter", "github": "Guíthab", "slack": "Eslék", "paypal": "Peipól", "zoom": "Zum",
    "linkedin": "Linkedín", "reddit": "Rédite", "twitch": "Tuítch", "download": "daunlôude",
    "link": "línqui", "links": "línquis", "site": "sáite", "sites": "sáites", "login": "lóguin",
    "chatgpt": "chéti pê tê", "gpt": "gê pê tê", "pdf": "pê dê éfe", "gps": "gê pê ésse",
}
_PRONUNCIA = re.compile(r"(?<![\w-])(" + "|".join(re.escape(p) for p in
                                                   sorted(PRONUNCIAS, key=len, reverse=True)) + r")(?![\w-])",
                        re.IGNORECASE)


def pronunciar(texto):
    """Respells English brand names so the Portuguese voice says them like a Brazilian."""
    return _PRONUNCIA.sub(lambda m: PRONUNCIAS[m.group(1).lower()], texto)


def nome():
    """Identifies the voices (ready-made phrases are cached per voice and per speed)."""
    if phonon_voice.disponivel():
        return f"phonon-{phonon_voice.VOZ.stem}-hq-{phonon_voice.DURACAO}" + voice_effect.name()
    return f"kokoro-{kokoro_voice.VOZES_POR_IDIOMA['pt-br']}-{kokoro_voice.VELOCIDADE}"


def disponivel():
    return kokoro_voice.disponivel()


def baixar():
    """Downloads whatever is missing (Kokoro, about 350 MB)."""
    kokoro_voice.baixar()


def carregar():
    kokoro_voice.carregar()       # English, and Portuguese without the Phonon files
    if phonon_voice.disponivel():
        phonon_voice.carregar()


def _canais(audio, canais):
    """Samples with 1 or 2 channels, whatever they came with."""
    audio = np.asarray(audio)
    if canais == 1:
        return audio.mean(axis=1) if audio.ndim == 2 else audio
    return audio if audio.ndim == 2 else np.stack([audio, audio], axis=1)


async def pcm(texto, lang, canais=1):
    """16-bit PCM, sentence by sentence. `lang` is "pt-br"/"en-us" or a function of the sentence."""
    def saida(audio):
        return phonon_voice.para_pcm(_canais(audio, canais))

    efeito = None                 # one per stretch of Portuguese: the room carries over between sentences
    for frase in re.split(r"(?<=[.!?])\s+", texto.strip()):
        if not re.search(r"\w", frase):
            continue
        idioma = lang(frase) if callable(lang) else lang
        if idioma == "pt-br" and phonon_voice.disponivel():
            efeito = efeito or voice_effect.Effect()
            blocos = phonon_voice.pcm(pronunciar(frase), lambda bloco, e=efeito: _canais(e.process(bloco), canais))
        else:
            if efeito:
                yield saida(efeito.flush())
                efeito = None
            blocos = kokoro_voice.pcm(frase if idioma == "en-us" else pronunciar(frase), idioma)
        mono = not efeito                                   # Kokoro gives one channel
        async for bloco in blocos:
            yield np.repeat(np.frombuffer(bloco, np.int16), canais).tobytes() if mono else bloco
    if efeito:
        yield saida(efeito.flush())


def gravar_mp3(texto, lang, destino):
    """Writes the whole utterance to MP3 (ready-made phrases and greeting)."""
    if lang == "pt-br" and phonon_voice.disponivel():
        kokoro_voice.salvar_mp3(voice_effect.render(phonon_voice.gerar(pronunciar(texto))), destino)
    else:
        kokoro_voice.gravar_mp3(texto if lang == "en-us" else pronunciar(texto), lang, destino)


def gravar_saudacao(texto, destino):
    """The Portuguese wake reply: the opening sound, when there is one, and then the voice."""
    if not (OPENING.exists() and phonon_voice.disponivel()):
        return gravar_mp3(texto, "pt-br", destino)
    import av
    fala = _canais(voice_effect.render(phonon_voice.gerar(pronunciar(texto))), 2)
    with av.open(str(OPENING)) as origem:
        som = np.concatenate([q.to_ndarray() for q in
                              origem.decode(audio=0)], axis=1).reshape(-1, 2).astype(np.float32) / 32768
    inicio = int(OPENING_VOICE_AT * TAXA)
    audio = np.zeros((max(len(som), inicio + len(fala)), 2), np.float32)
    audio[:len(som)] += som * fala.std() / OPENING_LEVEL
    audio[inicio:inicio + len(fala)] += fala
    kokoro_voice.salvar_mp3(audio / max(1, np.abs(audio).max() / 0.98), destino)
