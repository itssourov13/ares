"""
ARES — Autonomous Recon & Exploitation System
==============================================

An AI-powered, modular, offensive penetration testing orchestration
framework that combines AI reasoning with existing security tools.

Copyright (c) 2026 ARES Team
License: MIT
"""

from __future__ import annotations

__version__ = "1.0.0"
__author__ = "ARES Team"
__license__ = "MIT"

import logging
from typing import Final

# Core version info
VERSION: Final[str] = __version__
MAJOR: Final[int] = 1
MINOR: Final[int] = 0
PATCH: Final[int] = 0

# Project identifiers
PROJECT_NAME: Final[str] = "ARES"
PROJECT_DESCRIPTION: Final[str] = "Autonomous Recon & Exploitation System"
PROJECT_URL: Final[str] = "https://github.com/hackerai/ares"

# Configure the root logger once
_logger = logging.getLogger("ares")
_logger.addHandler(logging.NullHandler())


def get_version() -> str:
    """Return the current ARES version string."""
    return VERSION


__all__ = [
    "VERSION",
    "MAJOR",
    "MINOR",
    "PATCH",
    "PROJECT_NAME",
    "PROJECT_DESCRIPTION",
    "PROJECT_URL",
    "get_version",
]
