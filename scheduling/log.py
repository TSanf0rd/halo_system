"""Structured logging configuration for the scheduling pipeline.

Provides idempotent logging setup so that multiple calls to
:func:`setup_logging` do not duplicate handlers.
"""

from __future__ import annotations

import logging
import sys

_HANDLER_ATTR = "_scheduling_log_handler"


def setup_logging(level: str = "INFO") -> None:
    """Configure the root logger for the scheduling pipeline.

    Uses a sentinel attribute on the root logger to prevent duplicate
    handler registration across multiple calls.

    Args:
        level: Logging level string (e.g. ``"INFO"``, ``"DEBUG"``).
    """
    root = logging.getLogger()

    if getattr(root, _HANDLER_ATTR, False):
        root.setLevel(level)
        return

    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s  %(name)-25s  %(levelname)-8s  %(message)s",
            datefmt="%H:%M:%S",
        )
    )

    root.addHandler(handler)
    root.setLevel(level)
    setattr(root, _HANDLER_ATTR, True)


def get_logger(name: str) -> logging.Logger:
    """Return a logger namespaced under ``scheduling``.

    Args:
        name: Logger name suffix (typically ``__name__``).

    Returns:
        A :class:`logging.Logger` instance.
    """
    return logging.getLogger(f"scheduling.{name}")
