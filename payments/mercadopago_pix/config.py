"""Configuração do módulo PIX (as variáveis de ambiente são lidas em flask_integration.config_loader)."""

from .core.config import MercadoPagoCredentials, PixModuleConfig

PixPaymentConfig = PixModuleConfig

__all__ = ["PixPaymentConfig", "MercadoPagoCredentials", "PixModuleConfig"]
