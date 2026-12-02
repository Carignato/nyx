from .base import Conector
from .erros import ErroConector, PerfilEmUso
from .facebook import Facebook
from .navegador import Navegador, pasta_dados
from .teams import Teams
from .whatsapp import WhatsApp

SERVICOS = ("whatsapp", "teams", "facebook")


def criar_mensageiros(nav: Navegador) -> dict[str, Conector]:
    return {c.nome: c for c in (WhatsApp(nav), Teams(nav), Facebook(nav))}


__all__ = ["Conector", "ErroConector", "PerfilEmUso", "Navegador", "SERVICOS", "criar_mensageiros", "pasta_dados"]
