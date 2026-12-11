"""Small public process protocol. Only the host communicates with Matrix."""

from .protocol import ConnectorError, serve

__all__ = ["ConnectorError", "serve"]
