"""HTTP layer public surface: ``create_app`` is all other parts need."""

from .app import create_app

__all__ = ["create_app"]
