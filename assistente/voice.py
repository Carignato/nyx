"""Local voices (Kokoro): af_bella in Brazilian Portuguese and in English. No network, no graphics card.

Each sentence goes to the voice of its language. Both produce 24 kHz mono audio.
"""
import re

import kokoro_voice

TAXA = 24000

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
    return f"kokoro-{kokoro_voice.VOZES_POR_IDIOMA['pt-br']}-{kokoro_voice.VELOCIDADE}"


def disponivel():
    return kokoro_voice.disponivel()


def baixar():
    """Downloads whatever is missing (Kokoro, about 350 MB)."""
    kokoro_voice.baixar()


def carregar():
    kokoro_voice.carregar()


async def pcm(texto, lang):
    """16-bit PCM, sentence by sentence. `lang` is "pt-br"/"en-us" or a function of the sentence."""
    for frase in re.split(r"(?<=[.!?])\s+", texto.strip()):
        if not re.search(r"\w", frase):
            continue
        idioma = lang(frase) if callable(lang) else lang
        async for bloco in kokoro_voice.pcm(frase if idioma == "en-us" else pronunciar(frase), idioma):
            yield bloco


def gravar_mp3(texto, lang, destino):
    """Writes the whole utterance to MP3 (ready-made phrases and greeting)."""
    kokoro_voice.gravar_mp3(texto if lang == "en-us" else pronunciar(texto), lang, destino)
