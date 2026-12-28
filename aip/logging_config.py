"""Bounded structured logging for the audit platform (Milestone 7).

Rules:
* Log identifiers and classifications only — never document text,
  evidence snippets, API keys, URLs with credentials, or e-mail
  addresses (Crossref mailto).
* Expected conditions (network failures, not-found DOIs) are WARNING;
  unexpected failures are ERROR.
"""

from __future__ import annotations

import logging

_LOGGERS_CONFIGURED = False


def get_logger(name: str) -> logging.Logger:
    global _LOGGERS_CONFIGURED
    if not _LOGGERS_CONFIGURED:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
        _LOGGERS_CONFIGURED = True
    return logging.getLogger(name)
