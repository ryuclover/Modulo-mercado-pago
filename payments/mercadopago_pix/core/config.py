from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class MercadoPagoCredentials:
    """Credenciais do app Mercado Pago (marketplace).

    ``access_token`` é a conta da própria plataforma: só é usada em cobranças sem
    ``seller_id`` (ex.: testes). Com ``seller_id`` a cobrança usa o token OAuth do médico.
    """

    webhook_secret: str
    access_token: str = ""
    base_url: str = "https://api.mercadopago.com/v1"
    notification_url: Optional[str] = None
    client_id: str = ""
    client_secret: str = ""
    redirect_uri: str = ""
    auth_url: str = "https://auth.mercadopago.com.br/authorization"
    oauth_url: str = "https://api.mercadopago.com/oauth/token"


@dataclass
class PixModuleConfig:
    """Configuração do módulo PIX."""

    min_amount: float = 0.01
    max_amount: float = 999999.99
    log_level: str = "INFO"
    timeout_minutes: int = 30
    # Percentual da plataforma quando o médico não tem um próprio.
    default_fee_percent: float = 3.0
    # Usado quando o paciente não tem e-mail cadastrado (o Mercado Pago exige um).
    default_payer_email: Optional[str] = None
    # Chave exigida no header X-API-Key das rotas administrativas/de cobrança.
    api_key: Optional[str] = None
    # Chave Fernet para cifrar tokens dos médicos no banco.
    encryption_key: Optional[str] = None
