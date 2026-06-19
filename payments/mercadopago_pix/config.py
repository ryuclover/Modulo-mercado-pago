"""Configuração de integração para o módulo de pagamentos PIX."""

import os
from typing import Optional

from .core.config import MercadoPagoCredentials, PixModuleConfig


class PixPaymentConfig(PixModuleConfig):
    MERCADO_PAGO_ACCESS_TOKEN: str = os.getenv("MERCADO_PAGO_ACCESS_TOKEN", "")
    MERCADO_PAGO_WEBHOOK_SECRET: str = os.getenv("MERCADO_PAGO_WEBHOOK_SECRET", "")
    APP_URL: str = os.getenv("APP_URL", "http://localhost:5000")
    WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", f"{APP_URL}/payments/pix/webhook")

    @staticmethod
    def validate() -> tuple[bool, Optional[str]]:
        if not PixPaymentConfig.MERCADO_PAGO_ACCESS_TOKEN:
            return False, "MERCADO_PAGO_ACCESS_TOKEN não configurada"

        if not PixPaymentConfig.MERCADO_PAGO_WEBHOOK_SECRET:
            return False, "MERCADO_PAGO_WEBHOOK_SECRET não configurada"

        return True, None


def load_mercado_pago_credentials() -> MercadoPagoCredentials:
    return MercadoPagoCredentials(
        access_token=PixPaymentConfig.MERCADO_PAGO_ACCESS_TOKEN,
        webhook_secret=PixPaymentConfig.MERCADO_PAGO_WEBHOOK_SECRET,
        base_url=os.getenv("MERCADO_PAGO_BASE_URL", "https://api.mercadopago.com/v1"),
        notification_url=os.getenv("MERCADO_PAGO_NOTIFICATION_URL", None),
    )
