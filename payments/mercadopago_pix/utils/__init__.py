"""Utilitários para o módulo de pagamentos PIX."""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


def configure_logging(name: str, level: str = "INFO") -> logging.Logger:
    """Configura logging para o módulo.

    Args:
        name: Nome do logger
        level: Nível de logging (DEBUG, INFO, WARNING, ERROR)

    Returns:
        Logger configurado
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    if not logger.handlers:
        handler = logging.StreamHandler()
        try:
            from pythonjsonlogger import jsonlogger

            class RequestIDFilter(logging.Filter):
                def filter(self, record: logging.LogRecord) -> bool:
                    try:
                        from flask import g

                        record.request_id = getattr(g, "request_id", None)
                    except Exception:
                        record.request_id = None
                    # redact potential sensitive keys in message? leave message as-is
                    return True

            fmt = jsonlogger.JsonFormatter(
                fmt="%(asctime)s %(levelname)s %(name)s %(message)s %(request_id)s",
            )
            handler.setFormatter(fmt)
            handler.addFilter(RequestIDFilter())
        except Exception:
            formatter = logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
            handler.setFormatter(formatter)

        logger.addHandler(handler)

    return logger


def validate_email(email: str) -> bool:
    """Valida formato de email simples.

    Args:
        email: Email a validar

    Returns:
        True se válido
    """
    import re

    pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    return bool(re.match(pattern, email))


def format_currency(value: float) -> str:
    """Formata valor como moeda brasileira.

    Args:
        value: Valor a formatar

    Returns:
        String formatada (ex: R$ 100,00)
    """
    return f"R$ {value:,.2f}".replace(",", "#").replace(".", ",").replace("#", ".")
