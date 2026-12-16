from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Mapping, Optional


@dataclass
class PaymentResponse:
    payment_id: str
    status: str
    qr_code: Optional[str] = None
    qr_code_url: Optional[str] = None
    copy_paste_code: Optional[str] = None
    metadata: Optional[dict] = None


@dataclass
class OAuthTokens:
    access_token: str
    refresh_token: Optional[str]
    expires_in: Optional[int]  # segundos
    user_id: Optional[str] = None


@dataclass
class WebhookEvent:
    """Notificação já autenticada. Não traz o status: consulte o provedor."""

    type: str
    action: Optional[str]
    resource_id: Optional[str]
    raw: dict = field(default_factory=dict)


class PaymentProvider(ABC):
    """Interface abstrata para provedores de pagamento."""

    @abstractmethod
    def create_payment(
        self,
        amount: float,
        description: str,
        payer_email: str,
        payer_document: str,
        external_reference: str,
        idempotency_key: str,
        access_token: Optional[str] = None,
        application_fee: float = 0.0,
        expires_at: Optional[datetime] = None,
        payer_name: Optional[str] = None,
        metadata: dict | None = None,
    ) -> PaymentResponse:
        raise NotImplementedError

    @abstractmethod
    def get_payment(self, payment_id: str, access_token: Optional[str] = None) -> PaymentResponse:
        raise NotImplementedError

    def refund_payment(self, payment_id: str, idempotency_key: str, access_token: Optional[str] = None) -> str:
        """Reembolso total de uma cobrança aprovada. Devolve o id do reembolso no provedor."""
        raise NotImplementedError

    @abstractmethod
    def validate_webhook(self, headers: Mapping[str, str], query: Mapping[str, str], body: bytes) -> WebhookEvent:
        raise NotImplementedError

    @abstractmethod
    def map_status(self, status: str) -> str:
        raise NotImplementedError


class OAuthProvider(ABC):
    """Conexão da conta do recebedor (médico) à plataforma."""

    @abstractmethod
    def authorization_url(self, state: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def exchange_code(self, code: str) -> OAuthTokens:
        raise NotImplementedError

    @abstractmethod
    def refresh_tokens(self, refresh_token: str) -> OAuthTokens:
        raise NotImplementedError
