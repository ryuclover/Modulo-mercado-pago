"""Ponto de entrada do pacote Mercado Pago PIX."""

from .flask_integration.module import FlaskPixPaymentModule
from .providers import MercadoPagoProvider
from .core.services import PixPaymentService
from .models import PixPayment, db
from .config import PixPaymentConfig, MercadoPagoCredentials, PixModuleConfig

PixPaymentModule = FlaskPixPaymentModule

__all__ = [
    "FlaskPixPaymentModule",
    "PixPaymentModule",
    "PixPaymentService",
    "MercadoPagoProvider",
    "PixPayment",
    "db",
    "PixPaymentConfig",
    "MercadoPagoCredentials",
    "PixModuleConfig",
]
