"""Project logging: named loggers, one stream handler, no print anywhere."""

import logging

__all__ = ["get_logger", "setup_logging"]


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced logger; handlers are attached once by setup_logging."""
    return logging.getLogger(f"cyber_life.{name}")


def setup_logging(level: str = "INFO") -> None:
    """Attach a single stream handler with ISO timestamps (idempotent)."""
    root = logging.getLogger("cyber_life")
    if root.handlers:
        root.setLevel(getattr(logging, level.upper(), logging.INFO))
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
