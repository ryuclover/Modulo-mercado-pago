from __future__ import annotations

import logging
from flask import Flask

from ..core.config import MercadoPagoCredentials, PixModuleConfig
from ..core.exceptions import ConfigurationError
from ..core.providers.base import OAuthProvider, PaymentProvider
from ..core.repositories.base import SellerRepository
from ..core.sellers import SellerService
from ..core.services import PixPaymentService
from ..core.webhook import WebhookProcessor
from ..flask_integration.config_loader import load_env, load_mercado_pago_credentials, load_pix_module_config
from ..flask_integration.repositories import SqlAlchemyPaymentRepository, SqlAlchemySellerRepository, TokenCipher
from ..flask_integration.routes import create_pix_blueprint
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
        seller_repository: SellerRepository | None = None,
    ):
        self.app = app
        self.provider = provider
        self.repository = repository
        self.credentials = credentials
        self.config = config
        self.seller_repository = seller_repository
        self.service = None
        self.seller_service = None
        self.webhook_processor = None

        if self.provider is None:
            load_env()
            self.credentials = self.credentials or load_mercado_pago_credentials()
            self.provider = MercadoPagoProvider(self.credentials)

        self.config = self.config or load_pix_module_config()
        if not self.config.api_key:
            raise ConfigurationError("PIX_API_KEY é obrigatória: as rotas de cobrança e de médicos não podem ficar abertas")
        if isinstance(self.provider, OAuthProvider) and self.seller_repository is None:
            self.seller_repository = self._default_seller_repository()

        configure_logging("mercadopago_pix", self.config.log_level)
        self.init_app(app)

    def init_app(self, app: Flask) -> None:
        logger.info("Inicializando módulo de pagamentos PIX Flask")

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

        # Cobrança em nome de médicos exige um provedor com OAuth (o Mercado Pago tem).
        if isinstance(self.provider, OAuthProvider):
            self.seller_service = SellerService(
                repository=self.seller_repository,
                oauth=self.provider,
                default_fee_percent=self.config.default_fee_percent,
            )

        self.service = PixPaymentService(
            provider=self.provider,
            repository=repository,
            seller_service=self.seller_service,
            min_amount=self.config.min_amount,
            max_amount=self.config.max_amount,
            timeout_minutes=self.config.timeout_minutes,
            default_payer_email=self.config.default_payer_email,
        )
        self.webhook_processor = WebhookProcessor(self.service, self.provider)

        app.register_blueprint(
            create_pix_blueprint(
                self.service,
                self.webhook_processor,
                api_key=self.config.api_key,
                seller_service=self.seller_service,
            )
        )
        logger.info("Blueprint de rotas registrado: /payments/pix")

    def _default_seller_repository(self) -> SqlAlchemySellerRepository:
        if not self.config.encryption_key:
            raise ConfigurationError("PIX_ENCRYPTION_KEY é obrigatória: os tokens dos médicos são gravados cifrados")
        return SqlAlchemySellerRepository(TokenCipher(self.config.encryption_key))

    def get_seller_service(self) -> SellerService:
        if not self.seller_service:
            raise RuntimeError("Provedor sem suporte a médicos (OAuth)")
        return self.seller_service

    def get_service(self) -> PixPaymentService:
        if not self.service:
            raise RuntimeError("Módulo PIX não inicializado")
        return self.service

    def get_provider(self) -> PaymentProvider:
        return self.provider
