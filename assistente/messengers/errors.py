class ErroConector(Exception):
    """Error with a message meant to be read by the assistant/user."""


class PerfilEmUso(ErroConector):
    """Another process (MCP server, configurator, CLI) is already using this service's profile."""
