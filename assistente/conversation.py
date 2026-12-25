"""Conversation mode: your speech becomes text on the PC, goes to Claude, and the answer is spoken.

Network used: only the text goes to Claude (Anthropic). The voices (Kokoro, in Portuguese and in
English) run on the PC, and the microphone audio never leaves it.
It is opened by nyx.py and ends by itself, freeing the memory.
"""
import system_certs  # noqa: F401  (first: makes HTTPS trust the Windows certificate store)
import legacy_names  # noqa: F401  (moves files saved under the old Portuguese names)
import array
import asyncio
import ctypes
import functools
import json
import logging
import os
import queue
import random
import re
import sys
import sysconfig
import threading
import time
import unicodedata
import winsound
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from browser import Navegador
import agent_session
import ai_engine
import face
from phone import Celular
from messages import Mensagens, descrever_envio, servico_da_ferramenta
from gmail import SENDING_ACTIONS, Gmail
import connectors
import config
import english
import game_intro
import game_mode
import password
import model_settings
import screen
import home_assistant
import steam
import subagents
import tasks
from stremio import Stremio
import stremio as stremio_tool
import state
import timings
import web
from timings import marcar
from terminal import Terminal
import voice as vozes
import profile
import permissions
from background_music import music
from flow import FluxoLocal, tocar_fluxo
from nyx import GREETING_EN, RESPOSTA, TAXA, VOLUME_MINIMO, tocar

PASTA = Path(__file__).resolve().parent
PASTA_WHISPER = PASTA / "whisper"
PALAVRAS_EN = set("the a an is are was were be to of and in on for with that this it you i my me we do does did not no yes can could would should have has had what how why when where who which your our they there here just like so but if or at by from as about will then than them too very really right now okay ok hello hi hey thanks thank please sorry want need let lets going gonna know think mean said say tell give get got make made good great nice well sure".split())
PALAVRAS_PT = set("o a os as um uma de do da dos das em no na nos nas para por com que e é eu você voce meu minha me se não nao sim está esta são sao foi ser ter tem tenho como mais mas ou já ja isso isto esse essa aqui ali pra pro então entao muito bem obrigado oi olá ola tá ta né ne vai vou fazer faz pode quero preciso".split())


def eh_ingles(texto):
    """English text (most words recognized)? Mixed goes to the Portuguese voice."""
    palavras = re.findall(r"[a-zà-ú']+", texto.lower())
    en = sum(p in PALAVRAS_EN for p in palavras)
    pt = sum(p in PALAVRAS_PT for p in palavras)
    return en >= 2 and en > pt * 1.5


PEDE_INGLES = re.compile(
    r"(only (in )?english|english only|in english only|speak (only )?english|talk (only )?in english|"
    r"(fale|fala|falar|responda|responde|responder|converse|conversa|conversar|fale so|so fale|apenas|somente) .*ingles|"
    r"(vamos|bora|quero|quer) (praticar|treinar|falar|conversar).*ingles|pratic\w+ (o )?ingles|practice english)")
PEDE_PORTUGUES = re.compile(
    r"(back to portuguese|speak portuguese|only portuguese|in portuguese now|"
    r"(fale|fala|falar|volte|volta|voltar|responda|responde|converse) .*portugues|portugues (agora|de novo|normal))")
ACENTOS_PT = re.compile(r"[ãõçáéíóúâêôà]", re.I)


# Goodbyes and greetings that look foreign to the text check but are Portuguese here.
MARCAS_PT_EXTRA = {"tchau", "xau", "chau", "ciao", "oi", "ola", "valeu", "obrigada", "obrigado"}


def tem_cara_de_portugues(frase):
    palavras = re.findall(r"[a-zà-ú']+", frase.lower())
    return (bool(ACENTOS_PT.search(frase)) or sum(p in PALAVRAS_PT for p in palavras) >= 1
            or any(p in MARCAS_PT_EXTRA for p in palavras))


def idioma_do(texto):
    return "en-us" if eh_ingles(texto) else "pt-br"


def looks_portuguese(sentence):
    """In an English conversation, program texts still in Portuguese keep the Portuguese voice."""
    words = re.findall(r"[a-zà-ú']+", sentence.lower())
    en = sum(w in PALAVRAS_EN for w in words)
    pt = sum(w in PALAVRAS_PT for w in words)
    return (pt >= 2 and pt > en) or (en == 0 and bool(ACENTOS_PT.search(sentence)) and pt >= 1)
NOME_VOZ = vozes.nome()      # ready-made phrases are cached per voice
CONHECER = "--conhecer" in sys.argv      # "Faça a Nyx te conhecer" interview
FIM_ENTREVISTA = config.com_tratamento(
    "Tudo bem, paramos por aqui. Obrigada por me contar. Quando quiser continuar, abra o "
    "Faça a Nyx te conhecer no Painel do Nyx")
# Request level -> (model, effort). Opus costs more: only when the user asks.
# The conversation opens at NORMAL: Haiku with medium effort. DISCUSSAO (opinions, ideas,
# planning) goes to Sonnet for a real critical view, with medium effort so the voice starts soon.
# CONVERSA (free chat, no tool intent) goes to Sonnet with low effort: a warmer, more developed
# answer without the thinking delay. Commands stay on Haiku.
NIVEIS = {"RAPIDO": ("haiku", "medium"), "NORMAL": ("haiku", "medium"),
          "CONVERSA": ("sonnet", "low"), "DISCUSSAO": ("sonnet", "medium"),
          "DIFICIL": ("sonnet", "high"), "MAXIMO": ("opus", "high")}
PEDE_DISCUSSAO = re.compile(
    r"\b(o que (que )?(voce )?(acha|pensa|recomenda|sugere|faria)|voce acha|(na )?sua opiniao|"
    r"vale a pena|compensa|faz sentido|(estou|to|tava|estava|ando) pensando|pensei em|"
    r"tive uma ideia|minha ideia|que tal|devo|deveria|seria melhor|qual (e )?(o |a )?melhor|"
    r"melhor (opcao|caminho|jeito|forma|abordagem)|arquitetura|infraestrutura|abordagem|"
    r"estrategia|decid\w*|escolh\w*|compar\w*|alternativa\w*|pros e contras|discut\w*|"
    r"por que (voce|eu|a gente)|e se (eu|a gente)|concord\w*|discord\w*|"
    # A decision announced as done ("vou reescrever isso em Electron") deserves a second look.
    r"(vou|quero|queria|pretendo|penso em) (reescrever|refazer|migrar|trocar|mudar|substituir|"
    r"montar|comprar|adicionar|colocar|usar))\b")
# Chosen by keywords: instant and costs no tokens.
PEDE_MAXIMO = re.compile(r"\b(opus|pense bem|pensa bem|com calma)\b")
PEDE_DIFICIL = re.compile(r"\b(program(e|ar|acao)|codigo|script|bug|depur\w*|debug\w*|"
                          r"corrij\w*|conserta\w*|analis\w*|investig\w*|planej\w*|refator\w*|"
                          r"desenvolv\w*|implement\w*)\b")
PEDE_RAPIDO = re.compile(r"^(quanto e|quanto sao|abr[aei]\w*|"
                         r"paus[ae]\w*|cli(ca|que)\w*|fech[ae]\w*|volt[ae]\w*|entr[ae]\w*|"
                         r"pesquis[ae]\w*|toqu?[ae]\w*)\b|\bhaiku\b")
# A bare greeting is quick; a greeting followed by a story ("bom dia, dormi mal...") is chat.
PEDE_SAUDACAO = re.compile(r"^(oi|ola|e ai|bom dia|boa tarde|boa noite)\b")
# Tool intent anywhere in the utterance: keeps commands on Haiku and short.
PEDE_ACAO = re.compile(
    r"\b(abr[aei]\w*|fech[ae]\w*|toc[ao]|toque|toca[rm]?|coloc[ae]\w*|bot[ae]|botar|pon(ha|he)|"
    r"mand[ae]\w*|envi[ae]\w*|respond[ae]\w*|lig[au]e?|ligar|deslig\w*|pesquis\w*|procur[ae]\w*|"
    r"busc[ae]\w*|pause|pausa[r]?|continu[ae] (o|a|no|na)|volume|aument\w*|diminu\w*|abaix\w*|"
    r"cri[ae]|criar|apag\w*|exclu\w*|delet\w*|instal\w*|baix[ae]\w*|salv[ae]\w*|cancel\w*|"
    r"agend\w*|transmit\w*|legenda\w*|minimiz\w*|maximiz\w*|copi[ae]\w*|"
    r"mensage\w*|e ?mail\w*|gmail|whatsapp|zap|telegram|stremio|steam|chrome|navegador|pasta|"
    r"arquivo\w*|site|pagina|tv|celular|lei?a|ler|rod[ae]|rodar|execut\w*|mostr[ae]\w*|"
    # Quick lookups also stay short.
    r"previsao|clima|temperatura|cotacao|dolar|placar|noticia\w*)\b")
ESFORCOS = {"low": "baixo", "medium": "médio", "high": "alto", "xhigh": "extra alto",
            "max": "máximo"}
# Order matters: "extra alto" must be tested before "alto".
PALAVRAS_ESFORCO = (("xhigh", r"extra alto|muito alto|x ?high"), ("max", r"maximo|max"),
                    ("high", r"alto|alta|high"),
                    ("medium", r"medio|media|mediano|intermediario|moderado|medium|normal"),
                    ("low", r"baixo|baixa|minimo|low|leve"),
                    ("auto", r"automatico|auto|padrao"))
# If the utterance has only these words, it is an adjustment command and does not go to Claude.
SO_AJUSTE = set("""mude muda mudar troque troca trocar coloque coloca colocar bote bota use usa
    usar defina define deixe deixa ajuste ajusta altere altera aumente aumenta aumentar diminua
    diminui diminuir reduza reduz reduzir volte volta voltar o a de do da seu para pra no na em
    com um pouco mais menos nivel esforco modo agora ai por favor quero queria que voce
    pode poderia qual e esta atual extra muito alto high x xhigh maximo max medio medium normal
    baixo minimo low leve automatico auto padrao alta media mediano intermediario moderado
    baixa versao""".split()) | set(config.NOMES)
# How Whisper tends to write the model names spoken in Portuguese.
APELIDOS = (
    ("haiku", re.compile(r"\b([hr]{0,2}a[iy] ?[ouiy]? ?[ck]u|[hr]?ai ?k[oa]i?|haico|"
                         r"high ?[ck]u|hi ?ku|reiku|heiku)\b")),
    ("sonnet", re.compile(r"\b(sonn?ett?[eio]?|so ?net[ei]?|sonit[ei]?|sonato|solet[eio]?)\b")),
    ("opus", re.compile(r"\b(h?opu[sz]|opos|opis|o pus|oppus)\b")),
)
MODELOS = {"haiku": "Haiku", "sonnet": "Sonnet", "opus": "Opus"}
SO_MODELO = set("""haiku sonnet opus modelo modelos usando usa esta voce qual automatico pro
    ao pelo esse este entao""".split())
CURTA_PARA_IDIOMA = 2.0         # seconds; shorter audio never changes the language
MARGEM_IDIOMA = 2.0               # the other language must be this many times more likely
LIMITE_CONTEXTO = 60000           # tokens; above this the session starts over, carrying a summary
# The parts of the instructions, in order: who she is and how she talks, then execution.
PERSONA = ("personality", "conversation", "initiative", "technical_partner", "speech_style")
# A separate light session writes the summary: asked inside the conversation itself, the
# persona took the request for an injection and refused it.
REGRAS_RESUMO = """Você recebe a transcrição de uma conversa falada entre um usuário e a
assistente de voz dele, Nyx. Escreva as anotações que a Nyx vai precisar para continuar a
conversa sem perder o fio. Só fatos da transcrição, sem inventar. No máximo 12 linhas, neste
formato (omita a linha que não tiver conteúdo):
Assunto atual: ...
Objetivo dele: ...
Decisões e motivos: ...
Alternativas descartadas: ...
Em aberto: ...
Pedidos ainda não feitos: ..."""
BLOCO = 1600                      # 0,1 s
# Seconds of silence that end an utterance. The user changes it in listening.json ("pause_seconds").
PAUSE_SECONDS = 1.8
LISTENING_FILE = Path(os.environ.get("NYX_LISTENING")
                      or Path(os.environ["LOCALAPPDATA"]) / "Nyx" / "listening.json")
ADIANTAR = 3                      # with this much silence (0.3 s) the transcription already starts
ESPERA_CONVERSA = 180             # seconds without speech for her until the microphone is cut
MUTED_MINUTES = 30                # the unlocked conversation waits this long with the microphone cut
FOLLOW_UP_SECONDS = 8             # after she speaks, the next utterance needs no name
QUESTION_FOLLOW_UP_SECONDS = 20   # the same when she asked something
# Ctrl+Alt+M turns the cut microphone back on (Ctrl+Alt+X already means "stop").
TECLAS_MICROFONE = (0x11, 0x12, 0x4D)
ESPERA_CONFIRMACAO = 15
ESPERA_SENHA = 10
TENTATIVAS_SENHA = 3
DESPEDIDAS = {"tchau", "ate mais", "encerrar", "encerrar conversa", "pode encerrar",
              *(f"{d} {n}" for d in ("tchau", "ate mais") for n in config.NOMES)}
# The question voice_rules.md makes Claude ask before writing down a request (normalized text).
PERGUNTA_ANOTAR = ("quer que eu anote o pedido", "want me to write down the request")
CONFIRMACOES = {"confirmo", "sim confirmo", "eu confirmo", "confirmado"}
# A bare "sim" or "não" often opens a longer sentence: waits a bit more than for "confirmo".
SHORT_ANSWERS = {"sim", "nao", "ok", "pode", "isso", "yes", "no"}
# An utterance that stops on one of these words is not finished yet.
DANGLING_WORDS = set("""e ou mas que porque pra para de do da no na em com o a um uma os as se
    quando como entao tipo ai por pelo pela ao meu minha seu sua and or but because so the an
    to of in on with if when my your um uh""".split())
_NOME = config.CHAMADOS[0]
FRASES_PARAR = [f"pare {_NOME}", f"para {_NOME}", f"{_NOME} pare", f"{_NOME} para",
                f"chega {_NOME}", f"{_NOME} chega", "pare", "para", "chega", _NOME, "[unk]"]
# Only "pare <name>" and "chega <name>": "para" and the reversed order caused false cuts.
PARAR = re.compile(rf"\b(pare|chega) ({config.alternativas(config.CHAMADOS)})\b")
# Only these actions ask for confirmation: deleting (or destroying) something and touching this program.
EXCLUI = re.compile(r"""(?ix)
    (?<![\w-])(rm|rmdir|rd|del|erase|ri|clc|shred|unlink|truncate|diskpart|sdelete|
        mkfs(\.\w+)?|clear-content|clear-recyclebin|format-volume|clear-disk|
        remove-[a-z]+|rp)(?![\w-])
  | (?<![\w-])-delete\b | \bformat(\.com)?\s+[a-z]: | \bdd\s[^|;&]*of=
  | \bgit\b[^|;&]*\s(clean|restore|reset\s+--hard|checkout\s+(--|\.)|stash\s+(drop|clear)|
        branch\s[^|;&]*-d|push\s[^|;&]*(--force|--delete|-f\b))
  | \b(reg|schtasks|sc|vssadmin|wmic|net|winget|choco|pip|npm)(\.exe)?\b[^|;&]*
        [\s/](delete|uninstall)\b
  | \bdocker\b[^|;&]*\s(rm|rmi|prune|down)\b
  | \b(uninstall|purge)\b | --unregister | \brobocopy\b.*/(mir|purge) | \brsync\b.*--delete
  | \bcipher\s+/w | rmtree | os\.remove | \.unlink\( | removedirs | rmsync | unlinksync
  | \.delete\( | \]::delete | deletefile | deletedirectory
  | \bdrop\s+(table|database|schema) | \bdelete\s+from\b
  | \s-e(nc|ncodedcommand)?\s+[a-z0-9+/=]{16,}      # encoded command: unreadable
""")
DIZ_QUE_EXCLUI = re.compile(r"(?i)\b(exclu|apag|delet|remov|desinstal)\w*")
# Description that declares deletion ("sem apagar arquivos" or "apagar o texto" do not count).
DECLARA_EXCLUSAO = re.compile(r"(?i)^\s*(exclu|delet|desinstal)\w*")
# Browser script that aims at a delete button or item (the Delete key does not count).
CLIQUE_QUE_EXCLUI = re.compile(
    r"(?i)(get_by_\w+|locator|click)\([^\n]*?(exclu|apag|delet|remov|desinstal)")
PROTEGIDOS = re.compile(
    r"(?i)nyx\.py|conversation\.py|voice_rules|persona[\\/]|password\.py|permissions\.py|legacy_names|set-password"
    r"|connectors\.(py|json|cmd)|permissions\.json|call_(server|conversation)\.py|cast_hub\.py|media_link\.py|panel_api"
    r"|ai_engine|nvidia_proxy"
    r"|\\Nyx\\")
# Commands that type, click or force a window to the front over what the owner is looking at.
MEXE_NA_TELA = re.compile(
    r"(?i)sendkeys|setforegroundwindow|appactivate|switchtothiswindow|bringwindowtotop"
    r"|setcursorpos|mouse_event|keybd_event|sendinput|\bsetfocus\b|wscript\.shell")
DIAS = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira",
        "sábado", "domingo")
# Short phrases are kept on disk and play without waiting for the voice service.
DESPEDIDA = config.com_tratamento("Até mais")
EM_ESPERA = config.com_tratamento("Vou voltar a ficar em espera")
MICROFONE_CORTADO = ("Vou cortar o microfone por privacidade. Para voltar, clique duas vezes "
                     "na carinha ou aperte Control Alt M.")
MICROFONE_LIGADO = "Microfone ligado."
POIS_NAO = config.com_tratamento("Pois não")
ESCUTO_TUDO = "Certo. Até o fim da conversa respondo mesmo sem ouvir meu nome."
SO_COM_NOME = "Certo. Fora da resposta logo depois da minha fala, só respondo quando ouvir meu nome."
PAUSANDO = ("Modo pausa. Paro de ouvir o microfone. Para voltar, clique com o botão direito "
            "na carinha e escolha Retomar a escuta.")
LIBERADO = config.liberado()
# Light, varied phrases: before the first tool, and the ones persona/speech_style.md offers
# after an action that worked. Cached on disk, so they cost no synthesis time.
UM_MOMENTO = ("Um momento.", "Só um instante.", "Deixa comigo.", "Já faço.")
FEITO = ("Feito.", "Prontinho.", "Tá feito.", "Pronto.")
FRASES_PRONTAS = ("Diga a senha.", "Senha incorreta, tente falar novamente após o bipe.", LIBERADO,
                  *FEITO, *UM_MOMENTO, face.SHOWN, "Está autorizado.", "Não vou fazer.",
                  DESPEDIDA, EM_ESPERA, MICROFONE_CORTADO, MICROFONE_LIGADO, POIS_NAO,
                  "De nada.", "Esforço baixo.", "Esforço médio.", "Esforço alto.",
                  "Esforço extra alto.", "Esforço máximo.", "Esforço automático.",
                  "Modelo Haiku.", "Modelo Sonnet.", "Modelo Opus.", "Modelo automático.")
PASTA_FRASES = PASTA / "phrases"
# Questions about progress: answered by the program, instantly and with no tokens.
PEDE_SITUACAO = re.compile(
    r"\b(o que( que)?( e que)?( voce)? (esta|ta) (fazendo|acontecendo)|que que (voce )?(esta|ta) fazendo|"
    r"travou|travado|ja (terminou|acabou|fez|foi|conseguiu)|terminou|falta muito|vai demorar|"
    r"(esta|ta) ai|(esta|ta) me ouvindo|como (esta|ta) indo|status|em que pe)\b")
PEDE_MODO_JOGO = re.compile(r"\b(modo|moto|matus) (de )?(jogo|jogos|game|gamer|yogo|iogo)\b")
# Pause: stops listening to the microphone until "Retomar a escuta" on the face's menu.
PEDE_PAUSA = re.compile(r"\bmodo (de )?pausa\b|\bpaus\w* (a )?escuta\b|\bpaus\w* o microfone\b"
                        r"|\bpar\w* de (me )?(escutar|ouvir)\b|\bdeslig\w* o microfone\b")
PEDE_CARINHA = re.compile(r"\b(mostr\w*|abr[aei]\w*|reabr\w*|volt[ae]\w*|tra[gz]\w*|exib\w*|"
                          r"aparec\w*|cade|perdi|sumiu)\b.*\bcarinha\b|\bcarinha\b.*\b(sumiu|"
                          r"desapareceu|volt[ae]\w*)\b")
NAO_E_MOSTRAR = re.compile(r"\b(nao|fech\w*|escond\w*|tir[ae]\w*|mud\w*|troc\w*|cor|olhos?|"
                           r"tamanho)\b")
SAIDA_PAUSA = 3                   # exit code: nyx.py goes to "pausada"
REGRAS_ATENDENTE = """Você atende o usuário por voz enquanto outro agente executa o pedido dele.
Cada mensagem traz entre colchetes o pedido em andamento e o que o agente faz agora.
Pergunta: responda em uma frase curta, no idioma do usuário (português do Brasil ou
inglês), sem markdown. Não invente
progresso além do que está nos colchetes.
Pedido novo de ação, ou correção do pedido em andamento: responda só PEDIDO.
Ruído, frase sem sentido ou conversa que não é com você: responda só IGNORAR."""
# Orders to stop.
FORTES = {"pare", "chega", "stop", "silencio", "cancela", "cancele", "calado"}
PALAVRAS_PARAR = FORTES | {"para", "parar", "cala"}
APOIO_PARAR = (set("ai agora por favor ja de falar pode isso a boca".split())
               | {palavra for n in config.NOMES for palavra in n.split()})
# How Whisper tends to write the name said over the voice ("para Nyx" becomes "para mix").
VARIANTES_NOME = ({palavra for n in config.NOMES for palavra in n.split()}
                  | set("onyx onix mix vix mics nyks niques claudio claude cloud nick".split()))
JANELA_PARAR = 2.0                # seconds of audio analyzed at a time
# Words that only call her ("Nyx", "ei Nyx"): answered locally with "Pois não".
SO_CHAMADO = set("ei oi ola hey hi alo e ai".split())
# Turn the name requirement off or on for the rest of the conversation.
PEDE_ESCUTAR_TUDO = re.compile(r"\b(escut\w*|ouv\w*|respond\w*) (a )?tudo\b"
                               r"|\bsem (precisar )?(eu )?(falar|dizer|chamar)( (o|pelo) (seu )?nome)?\b")
PEDE_SO_COM_NOME = re.compile(r"\bso (com|quando|se) (eu )?(o )?(seu )?(nome|falar|disser|chamar)\b"
                              r"|\b(escut\w*|ouv\w*|respond\w*) so (com|quando|se)\b")
FANTASMAS = ("amara org", "legendas pela comunidade", "inscreva se no canal")


def normalizar(texto):
    sem_acento = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", sem_acento))


# Goodbye words as Whisper writes them ("xau" often comes out as "Ciao" or "chau").
PALAVRAS_DESPEDIDA = {"tchau", "xau", "chau", "ciao", "tchaw", "adeus", "bye", "goodbye"}
# Short filler around a goodbye ("tá, tchau", "então tchau", "ok, tchau, Nyx").
ENCHIMENTO_DESPEDIDA = {"ta", "entao", "ok", "bom", "ai", "beleza", "ne", "la", "certo", "pronto",
                        "bem", "tudo"}
# "Ciao, desliga": only counts together with a goodbye word.
DESLIGA_DESPEDIDA = {"desliga", "desligar", "des", "liga"}
MAX_PALAVRAS_DESPEDIDA = 5


def e_despedida(texto):
    """Goodbye, even when Whisper hears the wrong name ("tchau Lix", "tchau Nix").

    Accepts the Nyx name in any position and a little filler ("tá, tchau", "Nyx, ciao"), up to
    five words. Anything else in the sentence ("eu falei tchau Nyx", "não quero dizer tchau")
    is a normal request, not the end of the conversation.
    """
    palavras = normalizar(texto).split()
    if " ".join(palavras) in DESPEDIDAS | english.GOODBYES:
        return True
    if not palavras or len(palavras) > MAX_PALAVRAS_DESPEDIDA:
        return False
    frase = " ".join(palavras).replace("ate mais", "tchau").replace("ate logo", "tchau")
    frase = frase.replace("good bye", "goodbye")
    resto = [p for p in frase.split() if p not in config.NOMES and p not in ENCHIMENTO_DESPEDIDA]
    if not resto or not any(p in PALAVRAS_DESPEDIDA for p in resto):
        return False
    return all(p in PALAVRAS_DESPEDIDA or p in DESLIGA_DESPEDIDA for p in resto)


def limpar_para_voz(texto):
    texto = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", texto)
    texto = re.sub(r"https?://\S+", "um link", texto)
    # If the voice itself said the name, it could trigger "pare <name>".
    texto = re.sub(rf"(?i)(?<![\w-])({re.escape(config.NOME)})(?![\w-])",
                   "assistente", texto)
    # The voice makes a long pause at the comma of the vocative ("até mais... senhor").
    if config.TRATAMENTO:
        texto = re.sub(rf"(?i),\s*({re.escape(config.TRATAMENTO)})\b", r" \1", texto)
    return re.sub(r"[*`#_|>]+", " ", texto).strip()


def listening_setting(key, default, low, high):
    """Number from listening.json, clamped; read at every use so an edit applies at once."""
    try:
        value = float(json.loads(LISTENING_FILE.read_text(encoding="utf-8-sig"))[key])
        return min(max(value, low), high)
    except (OSError, ValueError, KeyError, TypeError):
        return default


def pause_setting():
    """Base pause in seconds."""
    return listening_setting("pause_seconds", PAUSE_SECONDS, 0.8, 5.0)


def require_name_setting():
    """listening.json "require_name": false lets every utterance through, as before."""
    try:
        return json.loads(LISTENING_FILE.read_text(encoding="utf-8-sig")).get("require_name") is not False
    except (OSError, ValueError, AttributeError):
        return True


def cita_o_nome(texto):
    """Does the utterance call her? Accepts how Whisper tends to write "Nyx" ("Nix", "Onyx")."""
    return bool(set(normalizar(texto).split()) & VARIANTES_NOME)


def so_chamou(texto):
    """Only the name, maybe with "ei"/"oi": "Nyx?", "Ei, Nix"."""
    palavras = set(normalizar(texto).split())
    return bool(palavras & VARIANTES_NOME) and palavras <= VARIANTES_NOME | SO_CHAMADO


def tela_bloqueada():
    """True when Windows is locked (the input desktop is the secure one)."""
    user32 = ctypes.windll.user32
    user32.OpenInputDesktop.restype = ctypes.c_void_p
    mesa = user32.OpenInputDesktop(0, False, 0x0100)      # DESKTOP_SWITCHDESKTOP
    if not mesa:
        return True
    user32.CloseDesktop(ctypes.c_void_p(mesa))
    return False


def pause_blocks(text, in_english, base):
    """Silent blocks (0.1 s) that end the utterance, judged by what was transcribed so far.

    `text` is None when there is no early transcription to judge by.
    """
    seconds = base
    if text:
        words = normalizar(text)
        ending = text.rstrip()
        if words in CONFIRMACOES | english.CONFIRMATIONS or e_despedida(text) or e_ordem_de_parar(text):
            seconds = 0.7
        elif words in SHORT_ANSWERS:
            seconds = 1.0
        elif ending.endswith(("?", "!")):
            seconds = base - 0.5
        # Whisper may close an unfinished sentence with a period: the last word counts first.
        elif ending.endswith(("...", "…", ",")) or set(words.split()[-1:]) & DANGLING_WORDS:
            seconds = base + 0.7
        elif ending.endswith("."):
            seconds = base - 0.5
        elif in_english:          # in English you think the sentence through
            seconds = base + 0.7
    return round(seconds * TAXA / BLOCO)


class Microfone:
    silence_seconds = PAUSE_SECONDS   # silence that ended the last utterance
    parcial = None                    # function that starts transcribing before the end
    adiantado = None                  # Future of that transcription, if it is still valid
    idioma = None                     # function that returns "pt"/"en" for the last transcribed utterance

    def __init__(self):
        import sounddevice as sd
        self.copia = None             # fila do Interruptor
        self.fila = queue.Queue(maxsize=100)
        self.volumes = deque(maxlen=100)
        self.fluxo = None
        self.ligar()

    def ligar(self):
        """Opens the microphone (again, after `cortar`)."""
        import sounddevice as sd
        if self.fluxo is not None:
            return
        try:
            fluxo = sd.RawInputStream(samplerate=TAXA, blocksize=BLOCO, dtype="int16",
                                      channels=1, callback=self._capturar)
        except sd.PortAudioError:
            sd._terminate()           # the devices may have changed while it was closed
            sd._initialize()
            fluxo = sd.RawInputStream(samplerate=TAXA, blocksize=BLOCO, dtype="int16",
                                      channels=1, callback=self._capturar)
        fluxo.start()
        self.fluxo = fluxo

    def cortar(self):
        """Closes the microphone device: nothing is captured until `ligar`."""
        if self.fluxo is not None:
            self.fluxo.close()
            self.fluxo = None
        for fila in (self.fila, self.copia):
            if fila is not None:
                with fila.mutex:
                    fila.queue.clear()

    def _capturar(self, dados, quadros, tempo, status):
        for fila in (self.fila, self.copia):
            try:
                if fila is not None:
                    fila.put_nowait(bytes(dados))
            except queue.Full:
                pass

    def gravar(self, espera, mudo=None, fim=None):
        """Returns the PCM of an utterance, or None if nobody speaks within `espera` seconds.

        `mudo()` discards the sound (the voice itself playing); `fim()` ends the listening
        when no speech is in progress. `espera` None listens with no deadline.
        """
        with self.fila.mutex:          # discard what played before
            self.fila.queue.clear()
        anteriores, fala = deque(maxlen=5), []
        self.adiantado = None
        seguidos = silencio = blocos = 0
        base = pause_setting()
        shortest = round(min(0.7, base) * TAXA / BLOCO)
        while True:
            if not fala and fim and fim():
                return None
            bloco = self.fila.get(timeout=5)
            if mudo and mudo():
                fala = []
                anteriores.clear()
                seguidos = silencio = 0
                continue
            amostras = array.array("h", bloco)[::4]
            rms = (sum(a * a for a in amostras) / len(amostras)) ** 0.5
            self.volumes.append(rms)
            ruido = sorted(self.volumes)[len(self.volumes) // 5]
            com_som = rms > max(VOLUME_MINIMO, ruido * 2.5)
            if not fala:
                blocos += 1
                anteriores.append(bloco)
                seguidos = seguidos + 1 if com_som else 0
                if seguidos >= 2:
                    fala = list(anteriores)
                elif espera is not None and blocos * BLOCO / TAXA >= espera:
                    return None
            else:
                fala.append(bloco)
                silencio = 0 if com_som else silencio + 1
                if com_som:
                    self.adiantado = None       # you kept talking: the early transcription is no longer valid
                elif silencio == ADIANTAR and self.parcial:
                    self.adiantado = self.parcial(b"".join(fala))
                ended = False
                if silencio >= shortest:
                    text = None
                    if self.adiantado:
                        try:    # the early transcription says how the sentence stands
                            text = self.adiantado.result(timeout=2)
                        except Exception:
                            pass
                    english = bool(self.idioma) and self.idioma() == "en"
                    ended = silencio >= pause_blocks(text, english, base)
                if ended or len(fala) * BLOCO / TAXA >= 60:
                    if not ended:
                        self.adiantado = None
                    self.silence_seconds = silencio * BLOCO / TAXA
                    return b"".join(fala)


def preparar_dlls():
    """NVIDIA DLLs installed by pip."""
    base = Path(sysconfig.get_paths()["purelib"]) / "nvidia"
    for pasta in base.glob("*/bin"):
        os.add_dll_directory(str(pasta))
        os.environ["PATH"] = f"{pasta}{os.pathsep}{os.environ['PATH']}"


@functools.cache
def modelo_vosk():
    from vosk import Model, SetLogLevel
    SetLogLevel(-1)
    return Model(str(PASTA / "model"))


class Transcritor:
    """Local Whisper. Uses the graphics card and falls back to the CPU if it cannot."""

    def __init__(self):
        self.pronto = threading.Event()
        self.trava = threading.Lock()
        self.modelo = None
        self.idioma = "pt"            # language of the last utterance (pt or en)
        self.preferred = "pt"         # language assumed when the detection is in doubt
        self.fila_adiantada = ThreadPoolExecutor(max_workers=1)
        threading.Thread(target=self._carregar, daemon=True).start()

    def adiantar(self, pcm):
        return self.fila_adiantada.submit(self.texto, pcm)

    def _carregar(self):
        try:
            preparar_dlls()
            import numpy as np
            from faster_whisper import WhisperModel
            try:
                modelo = WhisperModel("large-v3-turbo", device="cuda",
                                      compute_type="int8_float16",
                                      download_root=str(PASTA_WHISPER), local_files_only=True)
                list(modelo.transcribe(np.zeros(TAXA, dtype=np.float32), language="pt")[0])
                logging.info("Whisper na placa de vídeo")
            except Exception as erro:
                logging.warning("Sem GPU (%r); usando CPU", erro)
                modelo = WhisperModel("small", device="cpu", compute_type="int8",
                                      download_root=str(PASTA_WHISPER), local_files_only=True)
            self.modelo = modelo
        except Exception:
            logging.exception("Falha ao carregar o Whisper")
        finally:
            self.pronto.set()

    def _idioma(self, audio):
        """pt or en. Short or doubtful speech stays in the preferred language."""
        try:
            # Very short speech ("xau", "ciao") is often detected as English by mistake: stay.
            if len(audio) / 16000 < CURTA_PARA_IDIOMA:
                raise ValueError("short utterance")
            _, _, todas = self.modelo.detect_language(audio)
            prob = dict(todas)
            other = "pt" if self.preferred == "en" else "en"
            idioma = (other if prob.get(other, 0) > MARGEM_IDIOMA * prob.get(self.preferred, 0)
                      else self.preferred)
        except Exception:
            idioma = self.preferred
        self.idioma = idioma
        return idioma

    def texto(self, pcm, rapido=False):
        import numpy as np
        self.pronto.wait()
        if self.modelo is None:
            raise RuntimeError("Whisper indisponível")
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768
        extras = ({"beam_size": 1, "temperature": 0.0} if rapido else
                  {"beam_size": 5,
                   "hotwords": f"{config.NOME}, Haiku, Sonnet, Opus, tokens"})
        with self.trava:
            idioma = "pt" if rapido else self._idioma(audio)
            trechos, _ = self.modelo.transcribe(audio, language=idioma, vad_filter=True,
                                                condition_on_previous_text=False, **extras)
            texto = " ".join(t.text.strip() for t in trechos
                             if not (t.no_speech_prob > 0.6 and t.avg_logprob < -1)).strip()
        if any(f in normalizar(texto) for f in FANTASMAS):
            return ""
        return texto


class Voz:
    """Speaks the text in blocks: the first sentence right away, whatever piles up later goes together.

    Joining sentences keeps the intonation natural and avoids pauses between them.
    """

    def __init__(self):
        self.textos = asyncio.Queue()
        self.audios = asyncio.Queue(maxsize=1)
        self.geracao = 0              # changes when told to be quiet
        self.fim_da_fala = None
        self.silence_seconds = PAUSE_SECONDS
        self.modo = None              # "en": English only, until the user asks for Portuguese
        self.usuario_en = False       # the user's last utterance was in English
        self.dizendo = ""
        self.ditos = deque(maxlen=4)  # (end, text) of the utterances just played
        self.tarefas = [asyncio.create_task(self._sintetizador()),
                        asyncio.create_task(self._tocador())]

    def idioma_da_frase(self, frase):
        """Voice language for this sentence: real English comes out with English phonemes."""
        if self.modo == "en":
            return "pt-br" if looks_portuguese(frase) else "en-us"
        if eh_ingles(frase):
            return "en-us"
        if self.usuario_en and not tem_cara_de_portugues(frase):
            return "en-us"
        return "pt-br"

    def falar(self, texto):
        texto = limpar_para_voz(texto)
        if not re.search(r"\w", texto):
            return
        logging.info("Claude: %s", texto)
        marcar("texto", texto=texto[:120])
        self.textos.put_nowait((self.geracao, texto))

    def dito_recente(self):
        """What the voice is saying or has just said (to ignore its own echo)."""
        limite = time.time() - JANELA_PARAR - 0.5
        return " ".join([t for fim, t in self.ditos if fim > limite] + [self.dizendo])

    def tocando(self):
        """Is the voice's own sound coming out now (or did it just come out)?"""
        return bool(self.dizendo) or bool(self.ditos and time.time() - self.ditos[-1][0] < 0.4)

    def calar(self):
        """Stops the current sound and discards everything that was in the queue."""
        self.geracao += 1

    async def _gravar(self, texto, destino):
        try:
            lang = "en-us" if texto in english.ready_phrases() else idioma_do(texto)
            await asyncio.to_thread(vozes.gravar_mp3, texto, lang, destino)
            return destino
        except Exception:
            logging.exception("Falha ao gravar frase pronta")
            return None

    def _pronta(self, texto):
        """Path on disk if it is a ready-made phrase, otherwise None."""
        for frase in (*FRASES_PRONTAS, *english.ready_phrases()):
            if normalizar(frase) == normalizar(texto):
                return PASTA_FRASES / f"{NOME_VOZ}-{normalizar(frase).replace(' ', '-')}.mp3"
        return None

    async def preparar(self):
        """Loads the voices once: the preload (before the wake call) and the call share it."""
        if getattr(self, "_preparo", None) is None:
            self._preparo = asyncio.ensure_future(self._preparar())
        await asyncio.shield(self._preparo)

    async def _preparar(self):
        PASTA_FRASES.mkdir(exist_ok=True)
        if not vozes.disponivel():
            logging.warning("Vozes locais ausentes: baixando")
            await asyncio.to_thread(vozes.baixar)
        await asyncio.to_thread(vozes.carregar)
        await asyncio.to_thread(music.load)
        for antigo in PASTA_FRASES.glob("*.mp3"):               # phrases of voices that no longer exist
            if not antigo.name.startswith(NOME_VOZ + "-"):
                antigo.unlink(missing_ok=True)
        await asyncio.gather(*(self._gravar(f, self._pronta(f))
                               for f in (*FRASES_PRONTAS, *english.ready_phrases())
                               if not self._pronta(f).exists()))

    async def _sintetizador(self):
        while True:
            itens = [await self.textos.get()]
            # Short blocks: they generate fast and do not stall the voice on long answers.
            while not self.textos.empty() and sum(len(t) for _, t in itens) < 250:
                itens.append(self.textos.get_nowait())
            texto = " ".join(t for g, t in itens if g == self.geracao)
            audio = None              # ready-made phrase file, or FluxoLocal
            inicio = time.time()
            if texto:
                pronta = self._pronta(texto)
                if pronta and pronta.exists():
                    audio = pronta
                else:
                    fluxo = FluxoLocal(texto, self.idioma_da_frase)
                    # If told to be quiet, abandons the generation instead of waiting for the voice.
                    while not fluxo.chegou.is_set() and itens[-1][0] == self.geracao:
                        await asyncio.sleep(0.02)
                    if fluxo.ok:
                        audio = fluxo
                    else:
                        fluxo.tarefa.cancel()
                marcar("voz_pronta", levou=round(time.time() - inicio, 2),
                       gravada=isinstance(audio, Path), letras=len(texto))
            await self.audios.put((itens[-1][0], texto, audio, len(itens)))

    async def _tocador(self):
        while True:
            geracao, texto, audio, quantos = await self.audios.get()
            try:
                if texto and geracao == self.geracao:
                    if audio:
                        if self.fim_da_fala:
                            logging.info("Atraso até a voz: %.1f s (mais %.1f s de silêncio)",
                                         time.time() - self.fim_da_fala,
                                         self.silence_seconds)
                            self.fim_da_fala = None
                        marcar("som_inicio")
                        self.dizendo = texto
                        tocador = tocar if isinstance(audio, Path) else tocar_fluxo
                        music.start()
                        try:
                            await asyncio.to_thread(tocador, audio,
                                                    lambda: geracao != self.geracao)
                        except Exception as erro:
                            logging.error("Falha ao tocar a voz: %r", erro)
                            winsound.Beep(300, 400)
                        finally:
                            music.stop()
                        self.ditos.append((time.time(), texto))
                        self.dizendo = ""
                        marcar("som_fim")
                    else:
                        winsound.Beep(300, 400)
            finally:
                if isinstance(audio, FluxoLocal):
                    audio.tarefa.cancel()
                for _ in range(quantos):
                    self.textos.task_done()

    async def terminar(self):
        await self.textos.join()
        await asyncio.sleep(0.3)      # lets the echo die out


def e_ordem_de_parar(texto):
    """Is the whole utterance an order to stop? ("pare", "chega, Nyx", "para ai")."""
    palavras = normalizar(texto).split()
    return (0 < len(palavras) <= 5 and set(palavras) <= PALAVRAS_PARAR | APOIO_PARAR
            and bool(set(palavras) & PALAVRAS_PARAR))


def e_pare(texto):
    """Only "pare" or "parar" end the interview; Whisper misunderstands "chega" and "para"."""
    return bool({"pare", "parar"} & set(normalizar(texto).split()))


def mandou_parar(ouvido, dito):
    """Procura a ordem no que o microfone captou enquanto a voz dizia `dito`."""
    palavras = normalizar(ouvido).split()
    ditas = set(normalizar(dito).split())
    if FORTES & set(palavras) - ditas:
        return True
    for palavra in palavras:      # stuck together: "paramix"
        if palavra[:4] in ("para", "pare") and palavra[4:] in VARIANTES_NOME:
            return True
    for posicao, palavra in enumerate(palavras):
        # "para" is too common: it only counts alone or followed by "claude", "ai", "agora".
        if palavra in ("para", "parar") and (
                len(palavras) == 1
                or palavras[posicao + 1:posicao + 2] in [["ai"], ["agora"], *([n] for n in VARIANTES_NOME)]):
            if not (len(palavras) == 1 and palavra in ditas):
                return True
    return False


class Interruptor:
    """While Claude speaks or works, waits for an order to stop or Ctrl+Alt+X.

    Two ears: Vosk ("pare Nyx", immediate) and Whisper, which transcribes the
    last seconds and ignores the words the voice itself is saying.
    """

    def __init__(self, mic=None, transcritor=None, voz=None):
        from vosk import KaldiRecognizer
        self.rec = KaldiRecognizer(modelo_vosk(), TAXA,
                                   json.dumps(FRASES_PARAR, ensure_ascii=False))
        self.transcritor, self.voz = transcritor, voz
        self.fila = queue.Queue(maxsize=100)
        self.recentes = deque(maxlen=int(JANELA_PARAR * TAXA / BLOCO))
        self.ativo = threading.Event()
        self.disparou = threading.Event()
        self.ouvido_parar = ""        # last utterance that ordered a stop (the interview only ends with "pare")
        self.reiniciar = False
        if mic:
            mic.copia = self.fila
        threading.Thread(target=self._vigiar, daemon=True).start()
        if transcritor:
            threading.Thread(target=self._transcrever, daemon=True).start()

    def ligar(self):
        with self.fila.mutex:
            self.fila.queue.clear()
        self.reiniciar = True
        self.ativo.set()

    def desligar(self):
        self.ativo.clear()

    def _disparar(self, origem):
        if self.ativo.is_set() and not self.disparou.is_set():
            logging.info("Interrompido por %s", origem)
            marcar("interrompido", origem=origem)
            self.disparou.set()

    def ouviu_parar(self, bloco):
        if self.rec.AcceptWaveform(bloco):
            texto = json.loads(self.rec.Result())["text"]
        else:
            texto = json.loads(self.rec.PartialResult())["partial"]
        achou = bool(PARAR.search(texto))
        if achou:
            self.ouvido_parar = texto
        return achou

    def _vigiar(self):
        tecla = ctypes.windll.user32.GetAsyncKeyState
        while True:
            try:
                bloco = self.fila.get(timeout=0.05)
            except queue.Empty:
                bloco = None
            if not self.ativo.is_set() or self.disparou.is_set():
                self.recentes.clear()
                continue
            if self.reiniciar:
                self.rec.Reset()
                self.recentes.clear()
                self.reiniciar = False
            if state.comando("parar"):          # click on the face while it speaks
                self._disparar("mouse")
            elif all(tecla(k) & 0x8000 for k in (0x11, 0x12, 0x58)):
                self._disparar("atalho")
            elif bloco:
                self.recentes.append(bloco)
                if self.ouviu_parar(bloco):
                    self._disparar("voz")

    def conferir(self, pcm, dito):
        """True if the audio stretch contains an order to stop."""
        ouvido = self.transcritor.texto(pcm, rapido=True)
        if ouvido and mandou_parar(ouvido, dito):
            logging.info("Ouvi %r por cima da fala", ouvido)
            self.ouvido_parar = ouvido
            return True
        if ouvido:                      # to find out why a "pare" was not picked up
            logging.info("Por cima ouvi %r (não é ordem de parar)", ouvido)
            marcar("ouvido_por_cima", texto=ouvido[:120])
        return False

    def _transcrever(self):
        while True:
            time.sleep(0.4)
            if not self.ativo.is_set() or self.disparou.is_set():
                continue
            blocos = list(self.recentes)
            if len(blocos) < 4:
                continue
            # Only uses the graphics card if there was sound in this stretch.
            if max(max(array.array("h", b), default=0) for b in blocos) < VOLUME_MINIMO * 4:
                continue
            try:
                dito = self.voz.dito_recente() if self.voz else ""
                if self.conferir(b"".join(blocos), dito):
                    self._disparar("voz")
            except Exception as erro:
                logging.warning("Falha ao procurar ordem de parar: %r", erro)
                time.sleep(2)


# Files holding passwords or sessions: no tool may read, change or send them.
PROTECTED_FILES = ("password.json", "gmail.json", "ai_engine.json", "messengers/profiles", "call_token", "call_key",
                   "call-link", "chat_secret", "chat-window")


def touches_protected_file(tool_input):
    text = str(tool_input).lower().replace("\\\\", "/").replace("\\", "/")
    return any(name in text for name in PROTECTED_FILES)


def motivo_confirmacao(ferramenta, dados):
    """Returns "excluir", "programa" or None when the action is allowed."""
    comando = str(dados.get("command", ""))
    if comando:
        if (EXCLUI.search(comando)
                or DECLARA_EXCLUSAO.search(str(dados.get("description", "")))):
            return "excluir"
        if PROTEGIDOS.search(comando):
            return "programa"
        return "tela" if MEXE_NA_TELA.search(comando) else None
    if ferramenta.endswith("__steam"):
        return "excluir" if dados.get("acao") == "desinstalar" else None
    if ferramenta.endswith("navegador"):
        alvo = str(dados.get("alvo", ""))
        if dados.get("acao") == "script":
            tudo = f"{alvo}\n{dados.get('texto', '')}"
            codigo = str(dados.get("texto", ""))
            if (DECLARA_EXCLUSAO.search(alvo) or EXCLUI.search(codigo)
                    or CLIQUE_QUE_EXCLUI.search(codigo)):
                return "excluir"
            return "programa" if PROTEGIDOS.search(tudo) else None
        clica = dados.get("acao") in ("clicar", "tecla")
        return "excluir" if clica and DIZ_QUE_EXCLUI.search(alvo) else None
    if re.search(r"(?i)delete|remove|uninstall|destroy|drop|trash|excluir|apagar",
                 ferramenta):
        return "excluir"
    if ferramenta in ("Write", "Edit", "NotebookEdit"):
        alvo = dados.get("file_path") or dados.get("notebook_path")
        if not alvo:
            return None
        alvo = (Path.home() / alvo).resolve()
        esvazia = (ferramenta == "Write" and not str(dados.get("content", "")).strip()
                   and alvo.exists() and alvo.stat().st_size > 0)
        if esvazia or dados.get("edit_mode") == "delete":
            return "excluir"
        # Without this, malicious text could order removal of the confirmation itself.
        if alvo.is_relative_to(PASTA) and alvo.suffix.lower() in (".py", ".md", ".pth", ".cmd"):
            return "programa"
    return None


def descrever(ferramenta, dados, motivo, acao_falada=None, in_english=False):
    """Confirmation request in natural language. The full command stays only in the log."""
    porque = {"excluir": "isto vai excluir algo",
              "celular": "isto pode enviar, pagar ou instalar algo no celular",
              "conector": "este conector pede confirmação",
              "mensagem": "isto envia uma mensagem em seu nome",
              "email": "isto envia um e-mail em seu nome",
              "casa": "isto mexe em algo da casa que você marcou como sensível",
              "tela": "isto vai digitar, clicar ou abrir janelas na sua tela",
              }.get(motivo, "isto mexe no meu próprio programa")
    def request(action):
        action = action.rstrip(". ")
        if in_english:
            return english.permission_request(motivo, action).rstrip(".")
        return f"Preciso da sua autorização, porque {porque}: {action}"

    if acao_falada:
        return request(acao_falada)
    alvo = dados.get("file_path") or dados.get("notebook_path")
    if dados.get("command"):
        acao = str(dados.get("description") or "executar um comando sem descrição")
    elif ferramenta.endswith("__steam"):
        acao = f"desinstalar o jogo {dados.get('alvo', '')}"
    elif ferramenta.endswith("navegador") and dados.get("acao") == "script":
        acao = str(dados.get("alvo") or "executar um script sem descrição no navegador")
    elif ferramenta.endswith("navegador"):
        acao = f"clicar em {alvo_clicado}" if (alvo_clicado := dados.get("alvo")) else "clicar"
    elif alvo:
        acao = f"alterar o arquivo {Path(alvo).name}"
    else:
        acao = f"usar a ferramenta {ferramenta.replace('_', ' ')}"
    return request(acao)


def pergunta_situacao(texto):
    pedido = normalizar(texto)
    return len(pedido.split()) <= 12 and bool(PEDE_SITUACAO.search(pedido))


def atividade_de(ferramenta, dados):
    """What the tool is doing, in words to speak."""
    if dados.get("command"):
        frase = str(dados.get("description") or "rodando um comando")
    elif ferramenta == "mcp__email__gmail":
        frase = {"search": "procurando e-mails", "read": "lendo o e-mail"}.get(
            dados.get("action"), "mandando o e-mail")
    elif servico_da_ferramenta(ferramenta):
        frase = {"conversas": "olhando as conversas", "ler": "lendo as mensagens",
                 "enviar": "mandando a mensagem"}.get(dados.get("acao"), "olhando as mensagens")
    elif ferramenta.endswith("navegador"):
        acao, alvo = dados.get("acao"), str(dados.get("alvo") or "")
        frase = alvo if acao == "script" and alvo else {
            "abrir": "abrindo uma página", "clicar": f"clicando em {alvo}",
            "escrever": "escrevendo no navegador", "ver": "lendo a página",
        }.get(acao, "mexendo no navegador")
    else:
        frase = {"Read": "lendo um arquivo", "Write": "gravando um arquivo",
                 "Edit": "alterando um arquivo", "Glob": "procurando arquivos",
                 "Grep": "procurando em arquivos", "WebSearch": "pesquisando na internet",
                 "WebFetch": "lendo uma página da internet",
                 "mcp__steam__steam": "usando a Steam",
                 "mcp__web__web": "consultando a internet",
                 "mcp__celular__celular": "mexendo no celular",
                 "mcp__ajuste__ajuste": "ajustando o modelo",
                 "mcp__tarefas__tarefas": "atualizando a lista de tarefas",
                 "mcp__stremio__stremio": "procurando no Stremio",
                 "mcp__home__home": "mexendo na casa",
                 "mcp__screen__screen": "olhando a tela",
                 }.get(ferramenta, "usando uma ferramenta")
    return frase[:120].rstrip(". ")


def pede_pausa(texto):
    pedido = normalizar(texto)
    return len(pedido.split()) <= 10 and bool(PEDE_PAUSA.search(pedido))


def pede_modo_jogo(texto):
    """Any sentence that says "modo jogo" / "modo gamer", wherever it is in the phrase."""
    return bool(PEDE_MODO_JOGO.search(normalizar(texto)))


def asks_for_face(texto):
    """"Eu perdi a carinha", "mostra a carinha de novo": handled here, without Claude."""
    pedido = normalizar(texto)
    return (len(pedido.split()) <= 14 and bool(PEDE_CARINHA.search(pedido))
            and not NAO_E_MOSTRAR.search(pedido))


def com_data(texto, nota=""):
    """Adds date and time to the request, so Claude does not need a tool."""
    agora = datetime.now()
    return (f"[Agora: {DIAS[agora.weekday()]}, {agora:%d/%m/%Y %H:%M}. {nota}"
            f"Informação automática.]\n{texto}")


# Added to the instructions when NVIDIA answers instead of Claude.
REGRAS_NVIDIA = """

Nesta configuração a ferramenta WebSearch não existe: para pesquisar, use a ferramenta navegador
(abrir https://www.bing.com/search?q=termos e depois ver). Se a resposta não estiver no texto,
leia um dos resultados com a ferramenta web (ler). Você só lê texto e não vê imagens: na ferramenta screen use
find e point, nunca look."""


def nome_nemotron():
    """How the current NVIDIA model is said aloud."""
    modelo = ai_engine.load()["model"]
    return "Nemotron 3.5 Super" if modelo == ai_engine.DEFAULT_MODEL else modelo.split("/")[-1]


def so_um_modelo():
    return (f"Estou usando o {nome_nemotron()}, da NVIDIA. Para voltar ao Claude, "
            "use o Painel do Nyx.")


def regras_da_conversa():
    """System prompt of the normal conversation: persona/*.md, then voice_rules.md (execution)."""
    partes = [(PASTA / "persona" / f"{nome}.md").read_text(encoding="utf-8").strip()
              for nome in PERSONA]
    partes.append((PASTA / "voice_rules.md").read_text(encoding="utf-8").strip())
    texto = "\n\n".join(partes) + "\n"
    # The "when to delegate" section only exists while the subagents switch is on.
    texto = re.sub(r"<!--DELEGACAO-->(.*?)<!--/DELEGACAO-->",
                   (lambda m: m.group(1)) if subagents.enabled() else "", texto, flags=re.S)
    return (texto
            ).replace("{PASTA}", str(PASTA)).replace("{PEDIDOS}", str(permissions.PEDIDOS)
            ).replace("{IDENTIDADE}", config.identidade()
            ).replace("{SOBRE_MIM}", profile.para_a_conversa()) + permissions.para_a_conversa() \
        + (REGRAS_NVIDIA if ai_engine.is_nvidia() else "")


def escolher_nivel(texto, anterior):
    pedido = nomes_de_modelo(normalizar(texto))
    if "sonnet" in pedido.split():
        return "NORMAL"
    if PEDE_MAXIMO.search(pedido):
        return "MAXIMO"
    if PEDE_DIFICIL.search(pedido):
        return "DIFICIL"
    if PEDE_DISCUSSAO.search(pedido):
        return "DISCUSSAO"
    palavras = [p for p in pedido.split() if p not in config.NOMES]
    if PEDE_RAPIDO.search(pedido) or (PEDE_SAUDACAO.search(pedido) and len(palavras) <= 4):
        return "RAPIDO"
    # "Faz isso", "tente de novo": continues the hard task.
    if anterior in ("DIFICIL", "MAXIMO") and len(pedido.split()) <= 6:
        return anterior
    # A discussion goes on without the keywords ("mas aí o banco fica onde?").
    if anterior == "DISCUSSAO":
        return anterior
    if PEDE_ACAO.search(pedido):
        return "NORMAL"
    # Free chat: a few words without tool intent, or any reply inside an ongoing chat
    # ("sério?", "e aí?"). Very short loose phrases ("valeu", "beleza") stay quick.
    if len(palavras) >= 4 or (anterior == "CONVERSA" and palavras):
        return "CONVERSA"
    return "NORMAL"


def nomes_de_modelo(pedido):
    """Replaces the spoken variants with the right name. Receives already normalized text."""
    for nome, padrao in APELIDOS:
        pedido = padrao.sub(nome, pedido)
    return pedido


def sem_numeros(palavras):
    """Version numbers ("sonnet 5.5") do not make the utterance a different request."""
    return {p for p in palavras if not p.isdigit()}


def pedido_de_modelo(texto):
    """Returns (model, "auto", "qual" or None, whether the utterance is only this adjustment)."""
    pedido = nomes_de_modelo(normalizar(texto))
    palavras = set(pedido.split())
    so_ajuste = sem_numeros(palavras) <= SO_AJUSTE | SO_MODELO
    for nome in MODELOS:
        if nome in palavras:
            return nome, so_ajuste
    if "modelo" in palavras and so_ajuste:
        if palavras & {"automatico", "auto", "padrao"}:
            return "auto", True
        if "qual" in palavras:
            return "qual", True
    return None, False


def pedido_de_esforco(texto, atual):
    """Returns (effort or None, whether the utterance is only the adjustment). "auto" goes back to automatic choice."""
    pedido = nomes_de_modelo(normalizar(texto))
    palavras = pedido.split()
    if "esforco" not in palavras:
        return None, False
    so_ajuste = sem_numeros(palavras) <= SO_AJUSTE | SO_MODELO
    depois = pedido[pedido.index("esforco"):]
    # In sentences with a task, the level must come together with the word "esforço".
    onde = pedido if so_ajuste else depois[:30]
    for nivel, padrao in PALAVRAS_ESFORCO:
        if re.search(rf"\b({padrao})\b", onde):
            return nivel, so_ajuste
    passo = (1 if re.search(r"\b(aument\w*|mais)\b", pedido)
             else -1 if re.search(r"\b(diminu\w*|reduz\w*|menos)\b", pedido) else 0)
    if passo and so_ajuste:
        ordem = list(ESFORCOS)
        return ordem[max(0, min(len(ordem) - 1, ordem.index(atual) + passo))], True
    return None, so_ajuste


CAMPOS_USO = (("inputTokens", "de entrada"), ("cacheCreationInputTokens", "gravados em cache"),
              ("cacheReadInputTokens", "lidos do cache"), ("outputTokens", "de resposta"))


def pergunta_de_tokens(texto):
    pedido = normalizar(texto)
    if re.search(r"\b(notepad|bloco de notas|arquivo|escrev\w*|escrit\w*|coloc\w*|coloqu\w*|"
                 r"anot\w*|salv\w*|digit\w*|copi\w*|cole)\b", pedido):
        return False              # and it is an action: Claude needs to receive the request
    return bool(re.search(r"\b(tokens?|toquens?|tokes|tolkens?|toukens?)\b", pedido)
                and re.search(r"\b(quant\w*|gast\w*|consum\w*|usou|usei|usad\w*|total)\b", pedido))


def somar_uso(*grupos):
    """Soma usos no formato {modelo: {campo: n}}."""
    total = {}
    for grupo in grupos:
        for modelo, uso in (grupo or {}).items():
            destino = total.setdefault(modelo, dict.fromkeys((c for c, _ in CAMPOS_USO), 0))
            for campo, _ in CAMPOS_USO:
                destino[campo] += uso.get(campo) or 0
    return total


def frase_de_tokens(uso, por_modelo=False):
    def numero(n):
        return f"{n:,}".replace(",", ".")

    if not uso:
        return "Nenhum token gasto nesta conversa ainda."
    somas = [sum(m[campo] for m in uso.values()) for campo, _ in CAMPOS_USO]
    entrada, gravados, lidos, resposta = somas
    frase = (f"Nesta conversa foram {numero(entrada + gravados + resposta)} tokens novos: "
             f"{numero(entrada)} de entrada, {numero(gravados)} gravados em cache e "
             f"{numero(resposta)} de resposta. Fora isso, {numero(lidos)} foram relidos do "
             f"cache, que custam bem menos. Total: {numero(sum(somas))}.")
    if por_modelo:
        for modelo, m in uso.items():
            nome = next((v for k, v in MODELOS.items() if k in modelo), modelo)
            frase += f" {nome}: {numero(sum(m.values()))}."
    return frase


def resposta_local(texto):
    """Answers what does not need Claude (zero tokens). None if it does."""
    pedido = normalizar(texto)
    agora = datetime.now()
    if pedido in ("que horas sao", "que horas sao agora", "me diga as horas", "que hora e"):
        return f"São {agora.hour} horas e {agora.minute} minutos."
    if pedido in ("que dia e hoje", "qual a data de hoje", "qual e a data de hoje"):
        return f"Hoje é {DIAS[agora.weekday()]}, {agora:%d/%m/%Y}."
    if pedido in ("obrigado", "muito obrigado", "obrigada", "valeu", *(f"obrigado {n}" for n in config.NOMES)):
        return "De nada."
    return None


class Conversa:
    def __init__(self, voz, mic, transcritor, interruptor):
        self.voz, self.mic, self.transcritor = voz, mic, transcritor
        self.interruptor = interruptor
        self.trava = asyncio.Lock()
        self.gerando = False
        self.negado = False
        self.nivel = "NORMAL"
        self.aplicado = NIVEIS["NORMAL"]
        self.cliente = None           # live SDK client, for the `ajuste` tool
        self.esforco_fixo = None      # chosen by voice; lasts until the end of the conversation
        self.modelo_fixo = None
        self.locais = []              # answers given without Claude, not yet reported to it
        self.terminal = Terminal()    # a single PowerShell for the whole conversation
        self.mensagens = Mensagens()  # WhatsApp/Teams/Facebook; one browser per conversation
        self.email = Gmail()          # IMAP/SMTP; the app password is only decrypted here
        self.uso_sessao = {}          # accumulated in the current Claude session
        self.uso_anterior = {}        # from sessions already swapped in this conversation
        self.uso_atendente = {}
        self.confirmar = set()        # extra connectors that ask for confirmation
        self.atendente = None         # light session that chats while a request is running
        self.tarefa = None            # request in progress
        self.pedido, self.pedido_inicio = "", 0.0
        self.atividade, self.atividade_desde = "pensando", 0.0
        self.pedidos = []             # requests made during another one, in order
        self.esperando_resposta = False   # Claude asked something this session has to hear back
        self.confirmacao = None       # (Future, time) while waiting for the "confirmo"
        self.fim_ultima = 0.0
        self.saudar = None            # who plays the greeting; None = this process
        self.pausar = False           # "modo pausa": nyx.py stops listening after this conversation
        self.inicio_ultima = 0.0      # when the last utterance started
        self.janela = (0.0, 0.0)      # an utterance starting inside it needs no name
        self.perguntou = False        # her last answer ended in a question
        self.escuta_tudo = None       # True/False said by voice; None = listening.json
        self.ultima_variada = None    # last phrase picked by variar()
        self.fio = ""                 # summary of the thread, handed to the next session
        self.trocar_sessao = False    # the context grew too much: swap after the summary
        self.trechos = deque(maxlen=40)   # what was said in this session, for the summary
        self.uso_resumo = {}

    def in_english(self):
        return getattr(self.voz, "modo", None) == "en"

    def variar(self, frases):
        """One of the phrases, never the same as the last one picked."""
        escolha = random.choice([f for f in frases if f != self.ultima_variada] or frases)
        self.ultima_variada = escolha
        return escolha

    def say(self, portuguese, in_english):
        """The fixed phrase in the language of this conversation."""
        return in_english if self.in_english() else portuguese

    def confirmed(self, reply):
        accepted = CONFIRMACOES | english.CONFIRMATIONS if self.in_english() else CONFIRMACOES
        return normalizar(reply or "") in accepted

    def start_language(self, language):
        """"Hi Nyx": English for this conversation only; nothing is saved."""
        if language == "en":
            self.voz.modo = "en"
            self.transcritor.preferred = "en"

    def uso_total(self):
        return somar_uso(self.uso_anterior, self.uso_sessao, self.uso_atendente,
                         self.uso_resumo)

    def nota_de_voz(self, pedido=""):
        """Tells Claude when the user asks to speak English only (and when they go back)."""
        pedido = normalizar(pedido)
        if re.match(r"(como|qual|o que|quem|quando|onde|por que|porque|que )", pedido):
            pedido = ""          # a question about languages does not switch the mode
        if PEDE_PORTUGUES.search(pedido):
            self.voz.modo = None
        elif PEDE_INGLES.search(pedido):
            self.voz.modo = "en"
        self.transcritor.preferred = "en" if self.voz.modo == "en" else "pt"
        self.voz.usuario_en = self.transcritor.idioma == "en"
        if self.voz.modo == "en":
            return "Modo inglês: responda somente em inglês simples e natural, até pedirem português. "
        return ""

    def recado(self, pergunta):
        """What Claude did not see: answers given by the program and token usage."""
        notas, self.locais = self.locais, []
        if re.search(r"\bto(u|l)?(k|qu)\w*", normalizar(pergunta)):
            notas = notas + [frase_de_tokens(self.uso_total())]
        if not notas:
            return ""
        return "\n[O programa já disse ao usuário: " + " ".join(notas[-4:]) + "]"

    def comando_de_ajuste(self, texto):
        """Model and/or effort switch by voice. None if the utterance is not only that."""
        modelo, so_modelo = pedido_de_modelo(texto)
        partes = []
        if so_modelo and modelo and ai_engine.is_nvidia():
            partes.append(so_um_modelo())
        elif so_modelo and modelo == "qual":
            partes.append(f"Modelo {MODELOS[self.modelo_fixo or self.aplicado[0]]}.")
        elif so_modelo:
            self.modelo_fixo = None if modelo == "auto" else modelo
            partes.append("Modelo automático." if modelo == "auto"
                          else f"Modelo {MODELOS[modelo]}.")
        esforco = self.comando_de_esforco(texto)
        if esforco:
            partes.append(esforco)
        return " ".join(partes) or None

    def comando_de_esforco(self, texto):
        """Handles "mude o esforço para alto". Returns the answer, or None if it is not that."""
        esforco, so_ajuste = pedido_de_esforco(texto, self.esforco_fixo or self.aplicado[1])
        if not so_ajuste:
            return None
        if esforco is None:
            return f"Esforço {ESFORCOS[self.esforco_fixo or self.aplicado[1]]}."
        self.esforco_fixo = None if esforco == "auto" else esforco
        if esforco == "auto":
            return "Esforço automático."
        return f"Esforço {ESFORCOS[esforco]}."

    async def definir_ajuste(self, modelo, esforco):
        """Called by the `ajuste` tool: sets model and/or effort now. Returns what changed."""
        partes = []
        if modelo and ai_engine.is_nvidia():
            if not esforco or esforco == "current":
                return so_um_modelo()
            modelo = None
        if modelo == "current" or esforco == "current":
            atual = self.aplicado
            return (f"Modelo {MODELOS[self.modelo_fixo or atual[0]]}, esforço "
                    f"{ESFORCOS[self.esforco_fixo or atual[1]]}.")
        if modelo:
            self.modelo_fixo = None if modelo == "auto" else modelo
            partes.append("Modelo automático" if modelo == "auto"
                          else f"Modelo {MODELOS[modelo]}")
        if esforco:
            self.esforco_fixo = None if esforco == "auto" else esforco
            partes.append("Esforço automático" if esforco == "auto"
                          else f"Esforço {ESFORCOS[esforco]}")
        novo_modelo = self.modelo_fixo or self.aplicado[0]
        novo_esforco = self.esforco_fixo or self.aplicado[1]
        if self.cliente is not None and (novo_modelo, novo_esforco) != self.aplicado:
            await self.aplicar(self.cliente, novo_modelo, novo_esforco)
        return ", ".join(partes) + ". Vale já e continua até o fim da conversa."

    async def aplicar(self, cliente, modelo, esforco):
        try:
            await cliente.set_model(modelo)
            # The SDK does not expose the effort switch; uses the CLI control command.
            await cliente._query._send_control_request(
                {"subtype": "apply_flag_settings", "settings": {"effortLevel": esforco}})
            self.aplicado = (modelo, esforco)
            ajustes = await cliente._query._send_control_request({"subtype": "get_settings"})
            logging.info("Em uso: %s", {k: ajustes.get("applied", {}).get(k)
                                        for k in ("model", "effort")})
        except Exception as erro:
            logging.warning("Não troquei modelo ou esforço: %r", erro)

    async def ajustar(self, cliente, texto):
        """Switches model and effort as requested."""
        nivel = escolher_nivel(texto, self.nivel)
        modelo, esforco = NIVEIS[nivel]
        self.nivel = nivel
        # A request inside the sentence itself applies only to it; otherwise, the one set by voice.
        no_pedido = pedido_de_esforco(texto, esforco)[0]
        if no_pedido == "auto":
            no_pedido = None
        esforco = no_pedido or self.esforco_fixo or esforco
        escolhido = pedido_de_modelo(texto)[0] or self.modelo_fixo
        if escolhido in MODELOS:
            modelo = escolhido
        elif modelo == "haiku" and esforco in ("high", "xhigh", "max"):
            modelo = "sonnet"
        logging.info("Nível %s: %s, esforço %s", nivel, modelo, esforco)
        marcar("modelo", modelo=modelo, esforco=esforco,
               trocou=(modelo, esforco) != self.aplicado)
        if (modelo, esforco) == self.aplicado:
            return
        await self.aplicar(cliente, modelo, esforco)

    def abrir_janela(self, pergunta=False):
        """She just spoke: for a few seconds the answer needs no name."""
        segundos = QUESTION_FOLLOW_UP_SECONDS if pergunta else FOLLOW_UP_SECONDS
        agora = time.time()
        # Speech that began a moment before (while her echo died out) still counts.
        self.janela = (agora - 1.0, agora + listening_setting(
            "question_follow_up_seconds" if pergunta else "follow_up_seconds", segundos, 0, 120))

    def para_mim(self, texto):
        """Is this utterance for her? Filtered here, before Claude or any command sees it."""
        if CONHECER or not (require_name_setting() if self.escuta_tudo is None
                            else not self.escuta_tudo):
            return True
        abriu, fecha = self.janela
        if abriu <= self.inicio_ultima <= fecha or cita_o_nome(texto):
            return True
        if e_ordem_de_parar(texto):           # "pare" always works
            return True
        espera = self.confirmacao             # the "confirmo" she asked for
        return bool(self.esperando_resposta or (espera and not espera[0].done()))

    async def ouvir(self, espera, ocupado=False, bip=True):
        if ocupado:                   # no beep; ignores its own voice; stops if the request ends
            tarefa = self.tarefa
            pcm = await asyncio.to_thread(self.mic.gravar, None, mudo=self.voz.tocando,
                                          fim=tarefa.done)
        else:
            if bip:
                winsound.Beep(880, 120)   # "you may speak" signal
            pcm = await asyncio.to_thread(self.mic.gravar, espera)
        if pcm is None:
            return None
        self.fim_ultima = time.time()
        self.inicio_ultima = self.fim_ultima - len(pcm) / 2 / TAXA
        if self.voz and not ocupado:
            self.voz.fim_da_fala = self.fim_ultima
            self.voz.silence_seconds = self.mic.silence_seconds
        marcar("fala_durante" if ocupado else "fala_fim",
               audio=round(len(pcm) / 2 / TAXA, 1), silencio_antes=getattr(self.mic, "silence_seconds", None))
        adiantado = getattr(self.mic, "adiantado", None)
        if adiantado:
            texto = await asyncio.wrap_future(adiantado)
        else:
            texto = await asyncio.to_thread(self.transcritor.texto, pcm)
        return texto

    @staticmethod
    def registrar_fala(texto):
        """Logs an utterance accepted as meant for her (ignored ones never reach the logs)."""
        logging.info("Você: %s", texto)
        marcar("transcrito", texto=texto)

    async def ouvir_confirmacao(self):
        """Waits for the next utterance, delivered by the main loop. None if the deadline passes."""
        resposta = asyncio.get_running_loop().create_future()
        winsound.Beep(880, 120)
        self.confirmacao = (resposta, time.time())
        try:
            return await asyncio.wait_for(resposta, ESPERA_CONFIRMACAO)
        except asyncio.TimeoutError:
            return None
        finally:
            self.confirmacao = None

    def anotar(self, atividade):
        self.atividade, self.atividade_desde = atividade, time.time()

    async def registrar_fim(self, entrada, id_uso, contexto):
        self.anotar("pensando no próximo passo")
        marcar("ferramenta_fim", nome=entrada["tool_name"],
               falhou=entrada.get("hook_event_name") == "PostToolUseFailure")
        return {}

    async def autorizar(self, entrada, id_uso, contexto):
        """Runs before EVERY tool. Only asks when there is a deletion."""
        ferramenta, dados = entrada["tool_name"], entrada.get("tool_input", {})
        marcar("ferramenta_pedida", nome=ferramenta, entrada=str(dados)[:200])
        if subagents.blocks_background(ferramenta, dados):
            logging.info("Subagente em segundo plano negado")
            return {"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": "Segundo plano não funciona por voz. Chame de "
                                            "novo sem run_in_background e espere o resultado."}}
        acao_falada = None
        partes = ferramenta.split("__")
        if len(partes) > 2 and partes[0] == "mcp" and partes[1] in self.confirmar:
            motivo = "conector"
            acao_falada = f"usar {partes[2].replace('_', ' ')} do conector {partes[1]}"
        elif ferramenta == "mcp__celular__celular":
            try:                      # reads the screen to judge the item that will be tapped
                await self.celular.preparar(dados)
            except Exception as erro:
                logging.warning("Não li a tela do celular: %r", erro)
            motivo = self.celular.motivo(dados)
            acao_falada = self.celular.descrever(dados) if motivo else None
        elif servico_da_ferramenta(ferramenta):
            # Reading is free; sending repeats the recipient and text and waits for "confirmo".
            motivo = "mensagem" if dados.get("acao") == "enviar" else None
            acao_falada = descrever_envio(ferramenta, dados) if motivo else None
        elif ferramenta == "mcp__home__home":
            # Reading is free; sensitive devices (locks, alarms, gates) wait for "confirmo".
            motivo = home_assistant.motivo(dados)
            acao_falada = home_assistant.descrever(dados) if motivo else None
        elif ferramenta == "mcp__email__gmail":
            motivo = "email" if dados.get("action") in SENDING_ACTIONS else None
            if motivo:
                try:                  # find out who a reply goes to, so it can be spoken
                    await self.email.prepare(dados)
                except Exception as error:
                    logging.warning("Could not read the original email: %r", error)
                acao_falada = self.email.describe(dados)
        else:
            motivo = motivo_confirmacao(ferramenta, dados)
        regra = permissions.decisao(motivo) if motivo else None   # the user's table in the Painel
        if regra == permissions.LIBERAR:
            motivo = None
        elif regra == permissions.BLOQUEAR:
            logging.info("Bloqueado pelas permissões: %s", ferramenta)
            self.negado = True
            return {"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": "O dono bloqueou esta ação nas permissões. "
                                            "Diga em uma frase que está bloqueada."}}
        if touches_protected_file(dados):     # passwords and sessions are off limits
            return {"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": "Arquivo protegido: guarda uma senha ou sessão."}}
        if self.interruptor.disparou.is_set():      # after "pare" nothing else runs
            return {"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": "O usuário mandou parar."}}
        self.anotar(atividade_de(ferramenta, dados))
        permitido = motivo is None
        if permitido:
            logging.info("Liberado: %s %.300r", ferramenta, dados)
        if not permitido:
            async with self.trava:
                await asyncio.sleep(0.3)
                logging.info("Pedido: %s %r", ferramenta, dados)
                parou = self.interruptor.disparou
                if not parou.is_set():
                    self.voz.falar(descrever(ferramenta, dados, motivo, acao_falada,
                                             self.in_english())
                                   + ". " + self.say("Posso fazer? Diga confirmo.",
                                                     english.CONFIRM_REQUEST))
                    await self.voz.terminar()
                if not parou.is_set():          # interrupt the request and deny
                    self.interruptor.desligar()
                    marcar("confirmacao_inicio")
                    self.anotar("esperando você dizer confirmo")
                    resposta = await self.ouvir_confirmacao()
                    marcar("confirmacao_fim")
                    self.anotar(atividade_de(ferramenta, dados))
                    permitido = self.confirmed(resposta)
                    self.interruptor.ligar()
                    self.voz.falar(self.say("Está autorizado.", english.AUTHORIZED) if permitido
                                   else self.say("Não vou fazer.", english.DENIED))
                    # "Não vou fazer" already closes the subject: silences the rest of the answer.
                    self.negado = not permitido
                logging.info("%s: %s", ferramenta, "autorizado" if permitido else "negado")
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "allow" if permitido else "deny",
            "permissionDecisionReason": "ok" if permitido else "O usuário não confirmou por voz."}}

    def opcoes(self):
        from claude_agent_sdk import ClaudeAgentOptions, HookMatcher
        self.navegador = Navegador()
        self.celular = Celular()
        # One per conversation, not per session: a renewed session keeps the open title,
        # the listed sources and the languages asked.
        self.stremio = getattr(self, "stremio", None) or Stremio()
        if CONHECER:
            # Interview: no terminal, browser or files; only the note-taking tool.
            return ClaudeAgentOptions(
                model=NIVEIS["NORMAL"][0],
                effort=NIVEIS["NORMAL"][1],
                cwd=str(Path.home()),
                system_prompt=(PASTA / "interview_rules.md").read_text(encoding="utf-8")
                              .replace("{IDENTIDADE}", config.identidade())
                              .replace("{SOBRE_MIM}", profile.para_a_conversa()),
                tools=[], skills=[], setting_sources=[], strict_mcp_config=True,
                mcp_servers={"perfil": profile.servidor()},
                allowed_tools=["mcp__perfil__anotar"],
                extra_args={"no-session-persistence": None},
                env={"ENABLE_TOOL_SEARCH": "false", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
                     **ai_engine.sdk_env()},
                permission_mode="default",
                include_partial_messages=True,
            )
        extras, self.confirmar, _ = connectors.carregar()
        if stremio_tool.disponivel():
            extras["stremio"] = self.stremio.servidor()
        mensagens = self.mensagens.servidor()
        if mensagens:
            extras["mensagens"] = mensagens
        if screen.available():
            extras["screen"] = screen.Screen().servidor()
        if home_assistant.configurado():
            extras["home"] = home_assistant.servidor()
        email_server = self.email.server()
        if email_server:
            extras["email"] = email_server
        nvidia = ai_engine.is_nvidia()      # WebSearch runs on Anthropic's servers only
        return ClaudeAgentOptions(
            model=NIVEIS["NORMAL"][0],
            effort=NIVEIS["NORMAL"][1],
            cwd=str(Path.home()),
            # Own instructions in place of Claude Code's, and only the tools in use.
            system_prompt=regras_da_conversa(),
            tools=["Read", "Write", "Edit", "Glob", "Grep", "WebFetch"]
                  + ([] if nvidia else ["WebSearch"])
                  + (["Agent"] if subagents.enabled() else []),
            agents=subagents.definitions() if subagents.enabled() else None,
            skills=[],
            # The conversation is not saved to disk: when it ends, it is gone.
            extra_args={"no-session-persistence": None},
            setting_sources=[],       # no plugins or saved permissions
            strict_mcp_config=True,
            mcp_servers={"nav": self.navegador.servidor(), "ps": self.terminal.servidor(),
                         "steam": steam.servidor(), "web": web.servidor(),
                         "ajuste": model_settings.servidor(self),
                         "tarefas": tasks.servidor(),
                         "celular": self.celular.servidor(), **extras},
            # Loads the tools at once: avoids an extra round trip before using them.
            env={"ENABLE_TOOL_SEARCH": "false",
                 "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
                 **({"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"} if subagents.enabled() else {}),
                 "BASH_MAX_OUTPUT_LENGTH": "6000",
                 "MAX_MCP_OUTPUT_TOKENS": "3000",
                 **ai_engine.sdk_env()},
            permission_mode="default",
            max_buffer_size=8 * 1024 * 1024,    # screenshots from the screen tool pass 1 MB
            disallowed_tools=["AskUserQuestion"],
            include_partial_messages=True,
            hooks={"PreToolUse": [HookMatcher(hooks=[self.autorizar], timeout=180,
                                              on_failure="block")],
                   "PostToolUse": [HookMatcher(hooks=[self.registrar_fim])],
                   "PostToolUseFailure": [HookMatcher(hooks=[self.registrar_fim])]},
        )

    async def falar_interrompivel(self, frase):
        parou = self.interruptor.disparou
        parou.clear()
        self.interruptor.ligar()
        self.voz.falar(frase)
        fim = asyncio.create_task(self.voz.terminar())
        while not fim.done():
            if parou.is_set():
                self.voz.calar()
            await asyncio.wait([fim], timeout=0.05)
        self.interruptor.desligar()

    async def game_mode_intro(self, work):
        """Song while `work` runs, then the announcement; "pare" cuts it. False if it could not play."""
        stop = self.interruptor.disparou
        stop.clear()
        await self.voz.terminar()
        self.interruptor.ligar()
        try:
            await game_intro.play(stop.is_set, work)
            return True
        except Exception:
            logging.exception("Game mode intro failed")
            return False
        finally:
            self.interruptor.desligar()

    async def _vigiar(self, cliente):
        while not self.interruptor.disparou.is_set():
            await asyncio.sleep(0.05)
        self.voz.calar()
        self.navegador.parar()
        self.stremio.parar()
        self.mensagens.parar()
        self.email.stop()
        if self.terminal.trava.locked():
            self.terminal.fechar()
        if self.gerando:
            await cliente.interrupt()

    def dizer(self, parte):
        """Speaks a piece of Claude's answer; "IGNORAR" (not meant for her) stays silent."""
        if normalizar(parte) == "ignorar":
            logging.info("Claude achou que a fala não era para ela")
            return False
        self.voz.falar(parte)
        return True

    async def responder(self, cliente, pergunta):
        from claude_agent_sdk import ResultMessage
        from claude_agent_sdk.types import StreamEvent
        parou = self.interruptor.disparou
        parou.clear()
        self.negado = False
        self.cliente = cliente
        await self.ajustar(cliente, pergunta)
        marcar("enviado")
        await cliente.query(self.passar_fio() + com_data(pergunta, self.nota_de_voz(pergunta))
                            + self.recado(pergunta))
        self.gerando = True
        self.interruptor.ligar()
        vigia = asyncio.create_task(self._vigiar(cliente))
        pendente, comecou, falou = "", False, False
        dito = ""
        async for msg in cliente.receive_response():
            if (isinstance(msg, StreamEvent) and msg.parent_tool_use_id is None
                    and not parou.is_set() and not self.negado):
                evento = msg.event
                if evento.get("type") == "message_start":
                    marcar("claude_comecou")
                elif evento.get("type") == "content_block_start":
                    tipo = evento["content_block"].get("type")
                    marcar("bloco", tipo=tipo)
                    # It will act on the PC and has not said anything yet: says it heard.
                    if tipo == "tool_use" and not falou:
                        em_ingles = self.transcritor.idioma == "en" or self.voz.modo == "en"
                        self.voz.falar(self.variar(english.ON_IT if em_ingles else UM_MOMENTO))
                        falou = True
                if evento.get("type") == "content_block_delta":
                    trecho = evento["delta"].get("text", "")
                    pendente += trecho
                    dito += trecho
                    # Speaks each sentence as soon as it is complete.
                    partes = re.split(r"(?<=[.!?])\s+|\n+", pendente)
                    pendente = partes.pop()
                    if not comecou and not partes:
                        virgula = pendente.find(", ", 60)
                        if virgula > 0:
                            partes = [pendente[:virgula + 1]]
                            pendente = pendente[virgula + 2:]
                    comecou = comecou or bool(partes)
                    for parte in partes:
                        falou = self.dizer(parte) or falou
                elif evento.get("type") == "content_block_stop" and pendente:
                    falou = self.dizer(pendente) or falou
                    pendente = ""
            elif isinstance(msg, ResultMessage) and msg.usage:
                u = msg.usage
                marcar("resposta_fim", api_ms=msg.duration_api_ms, total_ms=msg.duration_ms,
                       chamadas=msg.num_turns, uso={k: u.get(k) for k in (
                           "input_tokens", "cache_creation_input_tokens",
                           "cache_read_input_tokens", "output_tokens")})
                logging.info("Tokens: novos %s, cache gravado %s, cache lido %s, saída %s",
                             u.get("input_tokens"), u.get("cache_creation_input_tokens"),
                             u.get("cache_read_input_tokens"), u.get("output_tokens"))
            if isinstance(msg, ResultMessage) and msg.model_usage:
                self.uso_sessao = msg.model_usage
            if isinstance(msg, ResultMessage) and msg.is_error and not parou.is_set():
                logging.error("Erro do Claude: %s %s", msg.subtype, msg.result)
                self.voz.falar(self.frase_de_erro())
        self.gerando = False
        feito = normalizar(dito)
        self.esperando_resposta = (not parou.is_set()
                                   and any(p in feito for p in PERGUNTA_ANOTAR))
        self.perguntou = not parou.is_set() and dito.rstrip().endswith("?")
        if normalizar(dito) != "ignorar":
            self.trechos.append(f"Usuário: {pergunta}\nNyx: {dito.strip() or '(agiu sem falar)'}")
        await self.voz.terminar()
        self.interruptor.desligar()
        if parou.is_set():
            await vigia
        else:
            vigia.cancel()
            if not self.esperando_resposta:
                # Still inside the task: the user can already talk while the summary is written.
                await self.resumir_se_cheio(cliente)

    def frase_de_erro(self):
        if not ai_engine.is_nvidia():
            return "O Claude retornou um erro. Veja o log."
        import nvidia_proxy
        return ai_engine.error_text(nvidia_proxy.last_status or 502, self.in_english())

    async def resumir_se_cheio(self, cliente):
        """Near the context limit: keeps a summary of the thread and asks for a fresh session."""
        try:
            uso = (await cliente.get_context_usage()).get("totalTokens", 0)
        except Exception as erro:
            logging.warning("Não li o uso do contexto: %r", erro)
            return
        if uso <= LIMITE_CONTEXTO:
            return
        logging.info("Contexto em %s tokens: resumindo o fio antes da sessão nova", uso)
        self.fio = (await self.resumir(self.trechos)).strip()[:3000]
        self.trechos.clear()
        self.trocar_sessao = True

    async def resumir(self, trechos):
        """Summary of the exchanges, written by a light session with no tools."""
        from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, ResultMessage
        if not trechos:
            return ""
        resumidor = ClaudeSDKClient(ClaudeAgentOptions(
            model="haiku", effort="low", system_prompt=REGRAS_RESUMO, tools=[], skills=[],
            setting_sources=[], strict_mcp_config=True,
            extra_args={"no-session-persistence": None},
            env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", **ai_engine.sdk_env()}))
        resumo = ""
        try:
            await resumidor.connect()

            async def pedir():
                nonlocal resumo
                await resumidor.query("\n\n".join(trechos))
                async for msg in resumidor.receive_response():
                    if isinstance(msg, ResultMessage):
                        resumo = "" if msg.is_error else (msg.result or "")
                        self.uso_resumo = somar_uso(self.uso_resumo, msg.model_usage or {})
            await asyncio.wait_for(pedir(), 40)
        except Exception as erro:
            logging.warning("Sem resumo do fio: %r", erro)
        finally:
            try:
                await resumidor.disconnect()
            except Exception:
                pass
        return resumo

    def passar_fio(self):
        """The summary written by the previous session, once, at the start of the new one."""
        fio, self.fio = self.fio, ""
        if not fio:
            return ""
        self.trechos.append("Anotações de antes: " + fio)     # carried into the next summary
        return ("[Informação automática: o histórico desta conversa foi compactado. Anotações "
                "do que veio antes, para continuar sem perder o fio (não comente sobre elas):\n"
                + fio + "]\n")

    async def sessao_inicial(self):
        """The session opened before the wake call, when still good; else a new one."""
        preparo, self.preparo = getattr(self, "preparo", None), None
        if preparo:
            cliente = await preparo.cliente()
            if cliente:
                self.reusou_sessao = True
                return cliente
        return await self._nova_sessao()

    async def avisar_pronta(self, vozes):
        """nyx.log: time from the wake call until the Claude session and the voices are ready."""
        gatilho = getattr(self, "gatilho", None)
        if not gatilho:
            return
        try:
            await vozes
        except Exception:
            return
        registrar_no_nyx_log(f"Pronta para ouvir {time.time() - gatilho:.1f} s após o gatilho "
                             f"(sessão pré-aberta: {'sim' if getattr(self, 'reusou_sessao', False) else 'não'})")

    async def _nova_sessao(self):
        from claude_agent_sdk import ClaudeSDKClient
        cliente = ClaudeSDKClient(self.opcoes())
        await cliente.connect()
        self.nivel, self.aplicado = "NORMAL", NIVEIS["NORMAL"]
        self.uso_anterior, self.uso_sessao = somar_uso(self.uso_anterior, self.uso_sessao), {}
        return cliente

    def ocupado(self):
        return bool(self.tarefa and not self.tarefa.done())

    def iniciar(self, cliente, pedido):
        """Hands the request to the agent and goes back to listening without waiting."""
        self.pedido, self.pedido_inicio = pedido, time.time()
        self.anotar("pensando")
        self.tarefa = asyncio.create_task(self.responder(cliente, pedido))

    def situacao(self):
        if not self.ocupado():
            return "Não estou fazendo nada agora."
        agora = time.time()
        return (f"Ainda estou trabalhando, há {int(agora - self.pedido_inicio)} segundos. "
                f"Agora: {self.atividade}, há {int(agora - self.atividade_desde)} segundos.")

    async def concluir(self, cliente):
        """Closes the request that finished and starts the next one in the queue."""
        if not (self.tarefa and self.tarefa.done()):
            return cliente
        self.tarefa.result()          # a request error goes up to the general handler
        self.tarefa = None
        self.abrir_janela(self.perguntou or self.esperando_resposta)
        if self.interruptor.disparou.is_set():
            self.pedidos.clear()
        if self.esperando_resposta:
            # The "sim"/"não" has to reach this same session: no new session or queued request yet.
            return cliente
        if self.trocar_sessao:        # resumir_se_cheio() already kept the thread
            self.trocar_sessao = False
            logging.info("Começando sessão nova (com resumo: %s)", bool(self.fio))
            await cliente.disconnect()
            cliente = await self._nova_sessao()
        if self.pedidos:
            self.iniciar(cliente, self.pedidos.pop(0))
        return cliente

    async def _perguntar_atendente(self, texto):
        from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, ResultMessage
        if self.atendente is None:
            novo = ClaudeSDKClient(ClaudeAgentOptions(
                model="haiku", effort="low", system_prompt=REGRAS_ATENDENTE, tools=[],
                skills=[], setting_sources=[], strict_mcp_config=True,
                extra_args={"no-session-persistence": None},
                env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", **ai_engine.sdk_env()}))
            await novo.connect()
            self.atendente = novo
        await self.atendente.query(f"[Pedido: {self.pedido[:300]}. {self.situacao()}]\n{texto}")
        resposta = ""
        async for msg in self.atendente.receive_response():
            if isinstance(msg, ResultMessage):
                resposta = "" if msg.is_error else (msg.result or "")
                self.uso_atendente = msg.model_usage or self.uso_atendente
        return resposta.strip()

    async def atender(self, texto):
        """Chat that arrived in the middle of a request and is not a known command."""
        try:
            resposta = await asyncio.wait_for(self._perguntar_atendente(texto), 30)
        except Exception as erro:
            logging.warning("Atendente falhou: %r", erro)
            self.atendente = None
            resposta = ""
        if not resposta:
            self.voz.falar(self.situacao())
        elif normalizar(resposta) == "pedido":
            self.pedidos.append(texto)
            self.voz.falar("Anotado, faço em seguida.")
        elif normalizar(resposta) != "ignorar":
            self.voz.falar(resposta)

    def ajuste_de_atencao(self, texto):
        """"Nyx" alone, and turning the name requirement off or on. None if it is not that."""
        if so_chamou(texto):
            return self.say(POIS_NAO, english.yes())
        pedido = normalizar(texto)
        if len(pedido.split()) > 12:
            return None
        if PEDE_SO_COM_NOME.search(pedido):
            self.escuta_tudo = False
            return SO_COM_NOME
        if PEDE_ESCUTAR_TUDO.search(pedido):
            self.escuta_tudo = True
            return ESCUTO_TUDO
        return None

    async def cortar_microfone(self):
        """After a long silence: closes the microphone and keeps the conversation.

        Ctrl+Alt+M or the face turn it back on without the wake call or the password. False when
        the conversation ended instead: Windows was locked or the cut lasted too long.
        """
        self.voz.falar(self.say(MICROFONE_CORTADO, english.MUTING))
        await self.voz.terminar()
        self.mic.cortar()
        state.definir("mudo")
        logging.info("Microfone cortado por inatividade")
        tecla = ctypes.windll.user32.GetAsyncKeyState
        limite = time.time() + 60 * listening_setting("muted_minutes", MUTED_MINUTES, 1, 240)
        while True:
            if state.comando("microfone"):
                origem = "carinha"
                break
            if all(tecla(k) & 0x8000 for k in TECLAS_MICROFONE):
                origem = "atalho"
                break
            if time.time() > limite or tela_bloqueada():
                # Somebody else could turn it back on: the next time asks for "Olá Nyx" and the password.
                logging.info("Conversa encerrada com o microfone cortado (%s)",
                             "tela bloqueada" if time.time() <= limite else "tempo esgotado")
                return False
            await asyncio.sleep(0.05)
        await asyncio.to_thread(self.mic.ligar)
        logging.info("Microfone ligado de novo (%s)", origem)
        state.definir("ouvindo")
        self.voz.falar(self.say(MICROFONE_LIGADO, english.UNMUTED))
        await self.voz.terminar()
        self.abrir_janela(pergunta=True)
        return True

    def resposta_sem_claude(self, texto):
        if asks_for_face(texto):
            return face.show()
        if pergunta_de_tokens(texto):
            return frase_de_tokens(self.uso_total(), "modelo" in normalizar(texto))
        return self.comando_de_ajuste(texto) or resposta_local(texto)

    async def open_agent(self, task):
        """Claude Code with the nyx-agent: always asks out loud first. Returns what happened."""
        # It is about changing this program: the "programa" row of the table, never released.
        if permissions.decisao("programa") == permissions.BLOQUEAR:
            result = "Isso está bloqueado nas permissões."
        else:
            result = agent_session.problem()
        if not result:
            about = f" com a tarefa: {task}" if task else ""
            self.voz.falar(f"Vou abrir o Claude Code com o agente da Nyx{about}. "
                           "Posso fazer? Diga confirmo.")
            await self.voz.terminar()
            reply = await self.ouvir(ESPERA_CONFIRMACAO)
            if reply:
                self.registrar_fala(reply)
            result = (agent_session.open_session(task) if self.confirmed(reply)
                      else self.say("Não vou fazer.", english.DENIED))
        logging.info("Agente da Nyx: %s", result)
        self.voz.falar(result)
        await self.voz.terminar()
        return result

    async def durante_tarefa(self, texto):
        """Handles an utterance heard while a request is running. True ends the conversation."""
        despedida = e_despedida(texto)
        espera = self.confirmacao
        if espera and not espera[0].done() and self.fim_ultima >= espera[1]:
            if pergunta_situacao(texto):
                self.voz.falar("Estou esperando você dizer confirmo.")
                return False
            espera[0].set_result(texto)         # only "confirmo" releases
            if not (despedida or e_ordem_de_parar(texto)):
                return False
        if despedida or e_ordem_de_parar(texto):
            self.interruptor.disparou.set()
            self.pedidos.clear()
            return despedida
        if pergunta_situacao(texto):
            self.voz.falar(self.situacao())
            return False
        if agent_session.requested_task(texto) is not None:
            self.voz.falar("Estou no meio de uma tarefa. Peça o agente quando ela acabar.")
            return False
        if pede_pausa(texto):
            self.voz.falar("Estou no meio de uma tarefa. Peça a pausa quando ela acabar.")
            return False
        if pede_modo_jogo(texto):    # fecharia o navegador no meio da tarefa
            self.voz.falar("Estou no meio de uma tarefa. Peça o modo jogo quando ela acabar.")
            return False
        local = self.resposta_sem_claude(texto)
        if local:
            self.locais.append(local)
            self.voz.falar(local)
        else:
            await self.atender(texto)
        return False

    async def pedir_senha(self):
        """Opens the conversation only with the password. What is said here goes neither to Claude nor to the log."""
        if not password.configurada():
            return True
        aviso = self.say("Diga a senha.", english.ASK_PASSWORD)
        # The password is checked exactly as in Portuguese, whatever the wake call was.
        self.transcritor.preferred = "pt"
        await asyncio.to_thread(self.transcritor.pronto.wait)    # ask only when it can be checked at once
        for _ in range(TENTATIVAS_SENHA):
            self.voz.falar(aviso)
            await self.voz.terminar()
            winsound.Beep(880, 120)
            pcm = await asyncio.to_thread(self.mic.gravar, ESPERA_SENHA)
            if pcm is None:
                break
            self.mic.adiantado = None
            dito = await asyncio.to_thread(self.transcritor.texto, pcm)
            if await asyncio.to_thread(password.confere, dito):
                logging.info("Senha aceita")
                self.voz.falar(self.say(LIBERADO, english.unlocked()))
                await self.voz.terminar()
                self.transcritor.preferred = "en" if self.in_english() else "pt"
                return True
            logging.info("Senha recusada")
            aviso = self.say("Senha incorreta, tente falar novamente após o bipe.",
                             english.WRONG_PASSWORD)
        self.voz.falar(self.say(EM_ESPERA, english.standby()))
        await self.voz.terminar()
        return False

    async def rodar(self):
        preparo = asyncio.create_task(self.voz.preparar())
        # Connects while the greeting plays.
        saudacao = asyncio.create_task(asyncio.to_thread(
            self.saudar or (lambda: tocar(GREETING_EN if self.in_english() else RESPOSTA))))
        # In the interview there is no terminal or messaging: nothing to warm up.
        # Whisper loads first: the terminal and the messaging browser would compete with it for the CPU and
        # the disk, and the password cannot be checked until Whisper is ready.
        async def depois_do_whisper(coro):
            await asyncio.to_thread(self.transcritor.pronto.wait)
            await coro
        aquecer = asyncio.create_task(asyncio.sleep(0) if CONHECER
                                      else depois_do_whisper(self.terminal.executar("$null")))
        aquecer_mensagens = asyncio.create_task(asyncio.sleep(0) if CONHECER
                                                else depois_do_whisper(self.mensagens.aquecer()))
        cliente = await self.sessao_inicial()
        asyncio.create_task(self.avisar_pronta(preparo))
        try:
            await saudacao
            await asyncio.sleep(0.3)
            if not CONHECER and not await self.pedir_senha():
                return
            marcar("pronto_para_ouvir")
            if CONHECER:
                self.iniciar(cliente, "Comece a entrevista agora.")
            ultima_fala = time.time()
            self.abrir_janela(pergunta=True)        # "o que deseja?"
            heard = []      # what was said, for "passa isso para o agente"
            bip = True
            while True:
                if self.tarefa and self.tarefa.done():
                    cliente = await self.concluir(cliente)
                    ultima_fala = time.time()
                    bip = True
                if (CONHECER and not self.ocupado() and self.interruptor.disparou.is_set()
                        and e_pare(self.interruptor.ouvido_parar)):
                    # "pare" over the speech: in the interview this ends it for good.
                    self.voz.falar(FIM_ENTREVISTA)
                    break
                if self.ocupado():
                    texto = await self.ouvir(None, ocupado=True)
                else:
                    # Noise, and talk that is not for her, do not renew the deadline.
                    espera = listening_setting("mute_after_seconds", ESPERA_CONVERSA, 30, 3600)
                    resta = espera - (time.time() - ultima_fala)
                    texto = await self.ouvir(resta, bip=bip) if resta > 0 else None
                    if texto is None:
                        if CONHECER:
                            self.voz.falar(EM_ESPERA)
                            break
                        if not await self.cortar_microfone():
                            break
                        ultima_fala = time.time()
                        bip = True
                        continue
                bip = False
                if not texto:
                    continue
                # First: a request that just ended opens the follow-up window.
                cliente = await self.concluir(cliente)
                if not self.para_mim(texto):
                    # Not even the text goes to the log: it may be a conversation with someone else.
                    logging.info("Fala sem o nome, ignorada (%d palavras)", len(texto.split()))
                    marcar("ignorada")
                    if not self.ocupado():
                        state.definir("ouvindo")
                    continue
                self.registrar_fala(texto)
                bip = True
                if self.ocupado():
                    if await self.durante_tarefa(texto):
                        await asyncio.wait([self.tarefa], timeout=10)
                        self.voz.falar(self.say(DESPEDIDA, english.goodbye()))
                        break
                    continue
                if e_ordem_de_parar(texto):
                    if CONHECER and e_pare(texto):      # "pare" ou "parar" encerra a entrevista
                        self.voz.falar(FIM_ENTREVISTA)
                        break
                    logging.info("Ordem de parar sem nada em andamento")
                    continue
                if e_despedida(texto):
                    self.voz.falar(self.say(DESPEDIDA, english.goodbye()))
                    break
                # Before the other commands: the task may mention pause, the face and so on.
                task = None if CONHECER else agent_session.requested_task(texto)
                if task is None:
                    heard = (heard + [texto])[-5:]
                else:
                    task = agent_session.with_context(task, heard)
                    self.locais.append(await self.open_agent(task))
                    ultima_fala = time.time()
                    self.abrir_janela()
                    continue
                if pede_pausa(texto) and not CONHECER:
                    self.pausar = True
                    self.voz.falar(PAUSANDO)
                    break
                if pede_modo_jogo(texto):
                    state.definir("trabalhando", "jogo")     # gamepad on the face
                    closing = asyncio.create_task(asyncio.to_thread(game_mode.ativar))
                    # The song only plays on this PC: not in calls from the phone or in the text chat.
                    if Path(sys.argv[0]).name == "conversation.py" and game_intro.available():
                        intro = await self.game_mode_intro(closing)
                        local = await closing
                        if intro:
                            self.locais.append(local)
                            ultima_fala = time.time()
                            self.abrir_janela(False)
                            continue
                    else:
                        local = await closing
                else:
                    local = self.ajuste_de_atencao(texto) or self.resposta_sem_claude(texto)
                if local:
                    self.locais.append(local)
                    await self.falar_interrompivel(local)
                    ultima_fala = time.time()
                    self.abrir_janela(local in (POIS_NAO, english.yes()))
                    continue
                self.iniciar(cliente, texto)
                self.abrir_janela()     # a correction right after the request needs no name
            await self.voz.terminar()
        finally:
            preparo.cancel()
            aquecer.cancel()
            aquecer_mensagens.cancel()
            if self.ocupado():
                self.tarefa.cancel()
            logging.info("%s", frase_de_tokens(self.uso_total(), True))
            if self.atendente:
                await self.atendente.disconnect()
            await cliente.disconnect()
            self.terminal.fechar()
            await self.mensagens.fechar()
            await self.email.close()


def precarregar():
    """Loads libraries before the wake call. Does not open the microphone or use the graphics card."""
    preparar_dlls()
    import av, claude_agent_sdk, faster_whisper, numpy, sounddevice  # noqa: F401
    modelo_vosk()


DADOS = Path(os.environ.get("LOCALAPPDATA", "")) / "Nyx"
# Files in DADOS that change all the time and do not go into the session.
# (devices.json changes on every cast and phone ping: it made the chat renew on each message.)
FORA_DA_MARCA = {"state.txt", "command.txt", "face.ini", "devices.json", "tasks.json",
                 "chat_secret.json", "call_cert.json", "call_cert.pem", "call_key.pem"}


def marca_dos_dados():
    """What the session options are built from (rules, profile, connectors, accounts). A change
    after the preload means the pre-opened session is stale."""
    itens = []
    for pasta, padrao in ((DADOS, "*"), (DADOS / "messengers" / "profiles", "*.connected"),
                          (PASTA, "*.md"), (PASTA / "persona", "*.md")):
        try:
            for arquivo in pasta.glob(padrao):
                if arquivo.is_file() and arquivo.name not in FORA_DA_MARCA \
                        and arquivo.suffix != ".log":
                    itens.append((str(arquivo), arquivo.stat().st_mtime_ns))
        except OSError:
            pass
    return sorted(itens)


def sessao_viva(cliente):
    processo = getattr(getattr(cliente, "_transport", None), "_process", None)
    return processo is None or getattr(processo, "returncode", None) is None


def registrar_no_nyx_log(texto):
    """One line in nyx.log (nyx.py opens it in append mode, so both processes can write)."""
    agora = datetime.now()
    try:
        with (PASTA / "nyx.log").open("a", encoding="utf-8") as log:
            log.write(f"{agora:%Y-%m-%d %H:%M:%S},{agora.microsecond // 1000:03d} {texto}\n")
    except OSError:
        pass


class Preparo:
    """Before the wake call (conversation.py --espera): loads the Kokoro voices and opens the
    Claude session with the tools, so the call only reuses them. Anything that failed or went
    stale is redone at the call, as before."""

    def __init__(self):
        self.voz = Voz()
        self.conversa = Conversa(self.voz, None, None, None)   # microphone and Whisper come at the call
        self.marca = marca_dos_dados()
        self.vozes = asyncio.create_task(self.voz.preparar())
        self.sessao = asyncio.create_task(self.conversa._nova_sessao())
        self.vozes.add_done_callback(lambda t: t.cancelled() or not t.exception() or logging.warning(
            "Pré-carga das vozes falhou: %r", t.exception()))

    async def cliente(self):
        try:
            cliente = await self.sessao          # still connecting: waiting beats starting over
        except Exception as erro:
            logging.warning("Sessão pré-aberta falhou: %r", erro)
            return None
        if marca_dos_dados() == self.marca and sessao_viva(cliente):
            return cliente
        logging.info("Sessão pré-aberta descartada (dados mudaram ou o processo caiu)")
        try:
            await asyncio.wait_for(cliente.disconnect(), 5)
        except Exception:
            pass
        return None

    async def fechar(self):
        """nyx.py closed without a call: ends the Claude process cleanly."""
        try:
            cliente = await asyncio.wait_for(self.sessao, 30)
            await asyncio.wait_for(cliente.disconnect(), 5)
        except Exception:
            pass


async def esperar_chamado():
    """--espera: preloads, then waits for "ir <language> [time]" from nyx.py."""
    preparo = Preparo()
    ordem = (await asyncio.to_thread(sys.stdin.readline)).split()
    if ordem[:1] != ["ir"]:
        await preparo.fechar()
        return None
    language = ordem[1] if len(ordem) > 1 else "pt"
    try:
        gatilho = float(ordem[2]) if len(ordem) > 2 else None
    except ValueError:
        gatilho = None
    import sounddevice
    sounddevice._terminate()      # rereads the devices: they may have changed while waiting
    sounddevice._initialize()
    timings.ativo = True
    marcar("conversa")
    return await principal(sys.stdin.readline, language, preparo, gatilho)


async def principal(saudar=None, language="pt", preparo=None, gatilho=None):
    voz = preparo.voz if preparo else Voz()
    try:
        mic = Microfone()
        transcritor = Transcritor()
        mic.parcial = transcritor.adiantar
        mic.idioma = lambda: transcritor.idioma
        interruptor = Interruptor(mic, transcritor, voz)
        if preparo:
            conversa = preparo.conversa
            conversa.mic, conversa.transcritor, conversa.interruptor = mic, transcritor, interruptor
            conversa.preparo = preparo
        else:
            conversa = Conversa(voz, mic, transcritor, interruptor)
        conversa.gatilho = gatilho
        conversa.saudar = saudar
        conversa.start_language(language)
        await conversa.rodar()
        return conversa.pausar
    except Exception:
        logging.exception("Erro na conversa")
        voz.falar("Tive um erro e vou encerrar a conversa.")
        await voz.terminar()
        sys.exit(1)


if __name__ == "__main__":
    saudar = None
    language = "pt"                   # "en" when the wake call was "Hi Nyx"
    logging.basicConfig(filename=PASTA / "conversation.log", filemode="w", level=logging.INFO,
                        encoding="utf-8", format="%(asctime)s %(message)s")
    if "--espera" in sys.argv:        # opened by nyx.py before the wake call
        precarregar()
        try:                          # installations from before "Hi Nyx" lack these two files
            import configure
            if vozes.disponivel():
                configure.write_english_greetings(only_missing=True)
        except Exception as error:
            print("English greetings not written:", error, file=sys.stderr)
        pausar = asyncio.run(esperar_chamado())
        if pausar is None:
            sys.exit(0)               # nyx.py closed
        sys.exit(SAIDA_PAUSA if pausar else 0)
    if CONHECER:                      # opened by the "Faça a Nyx te conhecer" button
        precarregar()
        saudar = lambda: None         # without the wake-call greeting: the interview opens by speaking
    timings.ativo = True
    marcar("conversa")
    if asyncio.run(principal(saudar, language)):
        sys.exit(SAIDA_PAUSA)
