from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from .entities import PixPaymentEntity
from .exceptions import InvalidPaymentData, PaymentNotFound, PaymentProviderException
from .providers.base import PaymentProvider
from .repositories.base import PaymentRepository

logger = logging.getLogger(__name__)


class PixPaymentService:
    """Serviço de negócio independente de framework para pagamentos PIX."""

    def __init__(self, provider: PaymentProvider, repository: PaymentRepository, min_amount: float = 0.01, max_amount: float = 999999.99):
        self.provider = provider
        self.repository = repository
        self.min_amount = min_amount
        self.max_amount = max_amount

    def create_payment(
        self,
        amount: float,
        description: str,
        payer_email: str,
        external_reference: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> PixPaymentEntity:
        if amount <= 0 or amount < self.min_amount or amount > self.max_amount:
            raise InvalidPaymentData(f"Valor deve estar entre {self.min_amount} e {self.max_amount}")

        if not description or len(description) > 500:
            raise InvalidPaymentData("Descrição deve ter entre 1 e 500 caracteres")

        if not payer_email:
            raise InvalidPaymentData("Email do pagador é obrigatório")

        external_reference = external_reference or f"PIX_{uuid.uuid4().hex[:12].upper()}"

        try:
            existing = self.repository.get_by_external_reference(external_reference)
            if existing:
                raise InvalidPaymentData(f"Referência externa '{external_reference}' já existe")
        except PaymentNotFound:
            pass

        provider_response = self.provider.create_payment(
            amount=amount,
            description=description,
            payer_email=payer_email,
            external_reference=external_reference,
            metadata=metadata,
        )

        payment = PixPaymentEntity(
            id=str(uuid.uuid4()),
            external_reference=external_reference,
            payment_id=provider_response.payment_id,
            amount=amount,
            description=description,
            status=provider_response.status,
            payer_email=payer_email,
            qr_code=provider_response.qr_code,
            copy_paste_code=provider_response.copy_paste_code,
            custom_metadata=provider_response.metadata or metadata,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        return self.repository.save(payment)

    def get_payment(self, payment_id: str) -> PixPaymentEntity:
        return self.repository.get_by_id(payment_id)

    def get_payment_by_external_reference(self, external_reference: str) -> PixPaymentEntity:
        return self.repository.get_by_external_reference(external_reference)

    def list_payments(
        self,
        page: int = 1,
        per_page: int = 20,
        status: Optional[str] = None,
        email: Optional[str] = None,
    ) -> tuple[list[PixPaymentEntity], int]:
        return self.repository.list(page=page, per_page=per_page, status=status, email=email)

    def update_payment_status(self, payment_id: str, new_status: str, metadata: Optional[dict] = None) -> PixPaymentEntity:
        payment = self.repository.get_by_id(payment_id)
        payment.status = new_status

        if metadata:
            payment.custom_metadata = payment.custom_metadata or {}
            payment.custom_metadata.update(metadata)

        return self.repository.update(payment)

    def sync_payment_status(self, payment_id: str) -> PixPaymentEntity:
        payment = self.get_payment(payment_id)
        provider_response = self.provider.get_payment(payment.payment_id)

        if provider_response.status != payment.status:
            payment.status = provider_response.status
            if provider_response.metadata:
                payment.custom_metadata = provider_response.metadata

            payment = self.repository.update(payment)

        return payment
