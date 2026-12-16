from __future__ import annotations

from abc import ABC, abstractmethod

from ..entities import PixPaymentEntity, SellerEntity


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
    def get_by_provider_payment_id(self, provider_payment_id: str) -> PixPaymentEntity:
        """Busca pelo id do pagamento no provedor (usado pelo webhook)."""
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


class SellerRepository(ABC):
    """Interface de repositório para médicos (recebedores)."""

    @abstractmethod
    def save(self, seller: SellerEntity) -> SellerEntity:
        raise NotImplementedError

    @abstractmethod
    def get_by_id(self, seller_id: str) -> SellerEntity:
        """Levanta SellerNotFound."""
        raise NotImplementedError

    @abstractmethod
    def get_by_external_id(self, external_id: str) -> SellerEntity:
        """Levanta SellerNotFound."""
        raise NotImplementedError

    @abstractmethod
    def get_by_oauth_state(self, state: str) -> SellerEntity:
        """Levanta SellerNotFound."""
        raise NotImplementedError

    @abstractmethod
    def list(self) -> list[SellerEntity]:
        raise NotImplementedError

    @abstractmethod
    def update(self, seller: SellerEntity) -> SellerEntity:
        raise NotImplementedError
