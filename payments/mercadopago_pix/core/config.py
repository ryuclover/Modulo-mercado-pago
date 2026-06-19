from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class MercadoPagoCredentials:
    """Credenciais do Mercado Pago."""

    access_token: str
    webhook_secret: str
    base_url: str = "https://api.mercadopago.com/v1"
    notification_url: Optional[str] = None


@dataclass
class PixModuleConfig:
    """Configuração para o módulo PIX de domínio."""

    min_amount: float = 0.01
    max_amount: float = 999999.99
    log_level: str = "INFO"
