"""Ponto de entrada do pacote Mercado Pago PIX."""

from .flask_integration.module import FlaskPixPaymentModule
from .providers import MercadoPagoProvider
from .core.sellers import SellerService
from .core.services import PixPaymentService
from .models import PixPayment, PixSeller, db
from .config import PixPaymentConfig, MercadoPagoCredentials, PixModuleConfig

PixPaymentModule = FlaskPixPaymentModule

__all__ = [
    "FlaskPixPaymentModule",
    "PixPaymentModule",
    "PixPaymentService",
    "MercadoPagoProvider",
    "SellerService",
    "PixPayment",
    "PixSeller",
    "db",
    "PixPaymentConfig",
    "MercadoPagoCredentials",
    "PixModuleConfig",
]
