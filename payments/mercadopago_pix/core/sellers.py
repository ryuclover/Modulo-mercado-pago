from __future__ import annotations

import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from .entities import SellerEntity
from .exceptions import InvalidPaymentData, SellerAlreadyExists, SellerNotFound
from .providers.base import OAuthProvider, OAuthTokens
from .repositories.base import SellerRepository

logger = logging.getLogger(__name__)

MAX_FEE_PERCENT = 50.0


@dataclass
class ChargeAuth:
    """O que é preciso para cobrar em nome de um médico."""

    access_token: str
    fee_percent: float


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def validate_fee_percent(value: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    if value < 0 or value > MAX_FEE_PERCENT:
        raise InvalidPaymentData(f"Percentual da taxa deve estar entre 0 e {MAX_FEE_PERCENT:g}")
    return round(float(value), 2)


class SellerService:
    """Cadastro de médicos, conexão OAuth e percentual da plataforma."""

    def __init__(
        self,
        repository: SellerRepository,
        oauth: OAuthProvider,
        default_fee_percent: float = 3.0,
        refresh_margin: timedelta = timedelta(days=7),
    ):
        self.repository = repository
        self.oauth = oauth
        self.default_fee_percent = default_fee_percent
        self.refresh_margin = refresh_margin

    # -- cadastro ---------------------------------------------------------

    def create(
        self, name: str, fee_percent: Optional[float] = None, external_id: Optional[str] = None
    ) -> tuple[SellerEntity, str]:
        """Cria o médico (ainda sem conta conectada) e devolve o link de autorização."""
        name = (name or "").strip()
        if not name:
            raise InvalidPaymentData("Nome do médico é obrigatório")

        external_id = (external_id or "").strip() or None
        if external_id:
            try:
                existing = self.repository.get_by_external_id(external_id)
            except SellerNotFound:
                pass
            else:
                raise SellerAlreadyExists(external_id, existing.id)

        seller = SellerEntity(
            id=str(uuid.uuid4()),
            name=name,
            external_id=external_id,
            fee_percent=validate_fee_percent(fee_percent),
            oauth_state=secrets.token_urlsafe(24),
            created_at=_now(),
            updated_at=_now(),
        )
        seller = self.repository.save(seller)
        return seller, self.oauth.authorization_url(seller.oauth_state)

    def authorization_url(self, seller_id: str) -> str:
        """Novo link (para conectar de novo ou trocar de conta). Invalida o anterior."""
        seller = self.repository.get_by_id(seller_id)
        seller.oauth_state = secrets.token_urlsafe(24)
        self.repository.update(seller)
        return self.oauth.authorization_url(seller.oauth_state)

    def complete_authorization(self, code: str, state: str) -> SellerEntity:
        if not code or not state:
            raise InvalidPaymentData("Parâmetros code e state são obrigatórios")
        try:
            seller = self.repository.get_by_oauth_state(state)
        except SellerNotFound:
            raise InvalidPaymentData("Link de autorização inválido ou já utilizado")

        tokens = self.oauth.exchange_code(code)
        self._apply_tokens(seller, tokens)
        seller.oauth_state = None  # uso único
        logger.info("Médico %s conectou a conta Mercado Pago", seller.id)
        return self.repository.update(seller)

    def disconnect(self, seller_id: str) -> SellerEntity:
        """Esquece os tokens do médico e desativa o recebimento; o cadastro e a taxa ficam.

        O Mercado Pago não tem revogação por API: a autorização some de vez quando o
        médico remove o app em "Aplicações conectadas" na conta dele.
        """
        seller = self.repository.get_by_id(seller_id)
        seller.access_token = None
        seller.refresh_token = None
        seller.token_expires_at = None
        seller.mp_user_id = None
        seller.oauth_state = None
        seller.active = False
        logger.info("Médico %s desconectou a conta Mercado Pago", seller.id)
        return self.repository.update(seller)

    def get(self, seller_id: str) -> SellerEntity:
        return self.repository.get_by_id(seller_id)

    def get_by_external_id(self, external_id: str) -> SellerEntity:
        return self.repository.get_by_external_id(str(external_id))

    def list(self) -> list[SellerEntity]:
        return self.repository.list()

    def update(self, seller_id: str, changes: dict) -> SellerEntity:
        """Aceita name, fee_percent (None = voltar ao padrão) e active."""
        seller = self.repository.get_by_id(seller_id)
        if "name" in changes:
            name = (changes["name"] or "").strip()
            if not name:
                raise InvalidPaymentData("Nome do médico é obrigatório")
            seller.name = name
        if "fee_percent" in changes:
            seller.fee_percent = validate_fee_percent(changes["fee_percent"])
        if "active" in changes:
            seller.active = bool(changes["active"])
        return self.repository.update(seller)

    # -- cobrança ---------------------------------------------------------

    def effective_fee_percent(self, seller: SellerEntity) -> float:
        return seller.fee_percent if seller.fee_percent is not None else self.default_fee_percent

    def credentials_for_charge(self, seller_id: str) -> ChargeAuth:
        seller = self.repository.get_by_id(seller_id)
        if not seller.active:
            raise InvalidPaymentData("Médico inativo")
        return ChargeAuth(self.access_token_for(seller_id), self.effective_fee_percent(seller))

    def access_token_for(self, seller_id: str) -> str:
        """Token válido do médico, renovando se estiver perto de vencer."""
        seller = self.repository.get_by_id(seller_id)
        if not seller.connected:
            raise InvalidPaymentData("Médico ainda não conectou a conta do Mercado Pago")

        if seller.token_expires_at and _aware(seller.token_expires_at) - _now() <= self.refresh_margin:
            if not seller.refresh_token:
                raise InvalidPaymentData("Token do médico expirou; é preciso conectar a conta de novo")
            tokens = self.oauth.refresh_tokens(seller.refresh_token)
            self._apply_tokens(seller, tokens)
            seller = self.repository.update(seller)
            logger.info("Token do médico %s renovado", seller.id)

        return seller.access_token

    @staticmethod
    def _apply_tokens(seller: SellerEntity, tokens: OAuthTokens) -> None:
        seller.access_token = tokens.access_token
        # o refresh token é de uso único: sempre troca pelo novo quando vier
        seller.refresh_token = tokens.refresh_token or seller.refresh_token
        seller.token_expires_at = _now() + timedelta(seconds=tokens.expires_in) if tokens.expires_in else None
        if tokens.user_id:
            seller.mp_user_id = str(tokens.user_id)
