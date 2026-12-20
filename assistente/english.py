"""Conversation opened with "Hi Nyx": English greeting, fixed phrases and spoken answers.

The language lasts for that call only; nothing is written to config.json.
"""
import config

# "yes" alone is not enough, just as a bare "sim" is not in Portuguese.
CONFIRMATIONS = {"confirm", "i confirm", "yes confirm", "yes i confirm", "confirmed"}
GOODBYES = {"bye", "bye bye", "goodbye", "good bye", "see you", "see you later",
            *(f"{word} {name}" for word in ("bye", "goodbye", "good bye") for name in config.NOMES)}

_TITLES = {"senhor": "sir", "senhora": "ma'am", "chefe": "boss", "doutor": "doctor",
           "doutora": "doctor"}


def _title(treatment):
    """" sir" for "senhor"; any other word (a name, for instance) is kept as it is."""
    treatment = config.TRATAMENTO if treatment is None else treatment
    return f" {_TITLES.get(treatment.lower(), treatment)}" if treatment else ""


def greeting(treatment=None):
    return f"Hi{_title(treatment)}, how can I help?"


def waking(treatment=None):
    return f"One moment{_title(treatment)}, I am waking up."


def unlocked():
    return f"Access granted. How can I help{_title(None)}?"


def goodbye():
    return f"See you later{_title(None)}."


def standby():
    return f"I am going back to standby{_title(None)}."


def yes():
    return f"Yes{_title(None)}?"


ASK_PASSWORD = "Say the password."
WRONG_PASSWORD = "Wrong password, please try again after the beep."
AUTHORIZED = "You are authorized."
DENIED = "I will not do it."
ONE_MOMENT = "One moment."
# Light, varied phrases: before the first tool and after an action that worked (cached on disk).
ON_IT = (ONE_MOMENT, "On it.", "Just a sec.")
DONE = ("Done.", "All set.", "There you go.")
MUTING = ("I am turning off the microphone for your privacy. To turn it back on, double click "
          "the face or press Control Alt M.")
UNMUTED = "The microphone is on."
CONFIRM_REQUEST = "Can I do it? Say confirm."
REASONS = {"excluir": "this will delete something",
           "celular": "this may send, pay or install something on the phone",
           "conector": "this connector asks for confirmation",
           "mensagem": "this sends a message in your name",
           "email": "this sends an email in your name",
           "casa": "this changes something in your home that you marked as sensitive",
           "tela": "this will type, click or open windows on your screen",
           "programa": "this changes my own program"}


def permission_request(reason, action):
    """The action stays as the tool described it (in Portuguese), in a sentence of its own."""
    return f"I need your permission, because {REASONS.get(reason, REASONS['programa'])}. {action}."


# Every ready-made English phrase: cached on disk and always read by the English voice.
def ready_phrases():
    return (ASK_PASSWORD, WRONG_PASSWORD, AUTHORIZED, DENIED, *ON_IT, MUTING, UNMUTED,
            *DONE, unlocked(), goodbye(), standby(), yes())
