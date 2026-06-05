"""Centralized logging configuration for BrowserOSCLI.

All logs go to stderr so they never pollute stdout (critical for --json mode).
"""

from __future__ import annotations

import logging
import sys

LOGGER_NAME = "browseros_cli"


def setup_logging(*, debug: bool = False) -> None:
    """Configure the 'browseros_cli' logger hierarchy.

    - debug=True:  DEBUG  level — verbose request/response, transport internals
    - debug=False: WARNING level — errors and important lifecycle events only
    """
    level = logging.DEBUG if debug else logging.WARNING
    root = logging.getLogger(LOGGER_NAME)
    root.setLevel(level)

    # Avoid adding duplicate handlers on repeated calls
    if root.handlers:
        return

    handler = logging.StreamHandler(sys.stderr)
    handler.setLevel(level)
    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)-5s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    handler.setFormatter(formatter)
    root.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the browseros_cli namespace."""
    return logging.getLogger(f"{LOGGER_NAME}.{name}")
