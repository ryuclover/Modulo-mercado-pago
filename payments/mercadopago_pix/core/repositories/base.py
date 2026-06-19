from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional, Tuple

from ..entities import PixPaymentEntity


class PaymentRepository(ABC):
    """Interface de repositório para pagamentos PIX."""

    @abstractmethod
    def save(self, payment: PixPaymentEntity) -> PixPaymentEntity:
        raise NotImplementedError

    @abstractmethod
    def get_by_id(self, payment_id: str) -> PixPaymentEntity:
        raise NotImplementedError

    @abstractmethod
    def get_by_external_reference(self, external_reference: str) -> PixPaymentEntity:
        raise NotImplementedError

    @abstractmethod
    def list(
        self,
        page: int = 1,
        per_page: int = 20,
        status: str | None = None,
        email: str | None = None,
    ) -> tuple[list[PixPaymentEntity], int]:
        raise NotImplementedError

    @abstractmethod
    def update(self, payment: PixPaymentEntity) -> PixPaymentEntity:
        raise NotImplementedError
