from __future__ import annotations

import logging
from flask import Flask

from ..core.config import MercadoPagoCredentials, PixModuleConfig
from ..core.providers.base import PaymentProvider
from ..core.services import PixPaymentService
from ..core.webhook import WebhookProcessor
from ..config import load_env, load_mercado_pago_credentials, load_pix_module_config
from ..repositories import SqlAlchemyPaymentRepository
from ..routes import create_pix_blueprint
from ..models import db
from ..providers import MercadoPagoProvider
from ..utils import configure_logging

logger = logging.getLogger(__name__)



class FlaskPixPaymentModule:
    """Montador de integração Flask para módulo PIX."""

    def __init__(
        self,
        app: Flask,
        provider: PaymentProvider | None = None,
        repository: SqlAlchemyPaymentRepository | None = None,
        config: PixModuleConfig | None = None,
        credentials: MercadoPagoCredentials | None = None,
    ):
        self.app = app
        self.provider = provider
        self.repository = repository
        self.credentials = credentials
        self.config = config
        self.service = None
        self.webhook_processor = None

        if self.provider is None:
            load_env()
            self.credentials = self.credentials or load_mercado_pago_credentials()
            self.provider = MercadoPagoProvider(self.credentials)

        self.config = self.config or load_pix_module_config()

        configure_logging("mercadopago_pix", self.config.log_level)
        self.init_app(app)

    def init_app(self, app: Flask) -> None:
        logger.info("Inicializando módulo de pagamentos PIX Flask")

        # Initialize rate limiter defined in routes module (avoids circular import)
        try:
            from . import routes as _routes

            if hasattr(_routes, 'limiter'):
                _routes.limiter.init_app(app)
        except Exception:
            pass

        db.init_app(app)

        with app.app_context():
            db.create_all()
            logger.info("Tabelas de banco de dados criadas/verificadas")
            # Remove conexões ativas e limpa session para evitar ResourceWarning em testes
            try:
                db.session.remove()
            except Exception:
                pass
            try:
                db.engine.dispose()
            except Exception:
                pass

        repository = self.repository or SqlAlchemyPaymentRepository()
        self.service = PixPaymentService(
            provider=self.provider,
            repository=repository,
            min_amount=self.config.min_amount,
            max_amount=self.config.max_amount,
        )
        self.webhook_processor = WebhookProcessor(self.service, self.provider)

        app.register_blueprint(create_pix_blueprint(self.service, self.webhook_processor))
        logger.info("Blueprint de rotas registrado: /payments/pix")

    def get_service(self) -> PixPaymentService:
        if not self.service:
            raise RuntimeError("Módulo PIX não inicializado")
        return self.service

    def get_provider(self) -> PaymentProvider:
        return self.provider
