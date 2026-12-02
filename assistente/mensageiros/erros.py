class ErroConector(Exception):
    """Erro com mensagem pensada para ser lida pelo assistente/usuário."""


class PerfilEmUso(ErroConector):
    """Outro processo (servidor MCP, configurador, CLI) já está usando o perfil deste serviço."""
