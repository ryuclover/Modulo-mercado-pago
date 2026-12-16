from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

from ..core.config import MercadoPagoCredentials, PixModuleConfig


def load_env(path: Path | str | None = None) -> None:
    if path is None:
        path = Path(__file__).resolve().parent.parent.parent.parent / ".env"
    load_dotenv(Path(path))


def load_mercado_pago_credentials() -> MercadoPagoCredentials:
    return MercadoPagoCredentials(
        access_token=os.getenv("MERCADO_PAGO_ACCESS_TOKEN", ""),
        webhook_secret=os.getenv("MERCADO_PAGO_WEBHOOK_SECRET", ""),
        base_url=os.getenv("MERCADO_PAGO_BASE_URL", "https://api.mercadopago.com/v1"),
        notification_url=os.getenv("MERCADO_PAGO_NOTIFICATION_URL"),
        client_id=os.getenv("MERCADO_PAGO_CLIENT_ID", ""),
        client_secret=os.getenv("MERCADO_PAGO_CLIENT_SECRET", ""),
        redirect_uri=os.getenv("MERCADO_PAGO_REDIRECT_URI", ""),
    )


def load_pix_module_config() -> PixModuleConfig:
    return PixModuleConfig(
        min_amount=float(os.getenv("PIX_MIN_AMOUNT", "0.01")),
        max_amount=float(os.getenv("PIX_MAX_AMOUNT", "999999.99")),
        log_level=os.getenv("PIX_LOG_LEVEL", "INFO"),
        timeout_minutes=int(os.getenv("PIX_TIMEOUT_MINUTES", "30")),
        default_fee_percent=float(os.getenv("PIX_DEFAULT_FEE_PERCENT", "3.0")),
        default_payer_email=os.getenv("PIX_DEFAULT_PAYER_EMAIL") or None,
        api_key=os.getenv("PIX_API_KEY") or None,
        encryption_key=os.getenv("PIX_ENCRYPTION_KEY") or None,
    )
