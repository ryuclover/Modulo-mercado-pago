from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class PaymentResponse:
    payment_id: str
    status: str
    qr_code: Optional[str] = None
    qr_code_url: Optional[str] = None
    copy_paste_code: Optional[str] = None
    metadata: Optional[dict] = None


class PaymentProvider(ABC):
    """Interface abstrata para provedores de pagamento."""

    @abstractmethod
    def create_payment(
        self,
        amount: float,
        description: str,
        payer_email: str,
        external_reference: str,
        metadata: dict | None = None,
    ) -> PaymentResponse:
        raise NotImplementedError

    @abstractmethod
    def get_payment(self, payment_id: str) -> PaymentResponse:
        raise NotImplementedError

    @abstractmethod
    def validate_webhook(self, request_body: bytes, signature: str) -> dict:
        raise NotImplementedError

    @abstractmethod
    def map_status(self, status: str) -> str:
        raise NotImplementedError
