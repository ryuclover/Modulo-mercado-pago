from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from .entities import PixPaymentEntity
from .exceptions import InvalidPaymentData, PaymentException, PaymentNotFound
from .providers.base import PaymentProvider
from .repositories.base import PaymentRepository
from .sellers import SellerService
from .validators import compute_fee, normalize_cpf

logger = logging.getLogger(__name__)

# Um status nunca "volta" (ex.: webhook atrasado dizendo pending depois de approved).
_STATUS_RANK = {
    "pending": 0,
    "processing": 0,
    "authorized": 1,
    "approved": 2,
    "rejected": 2,
    "cancelled": 2,
    "disputed": 2,
    "refunded": 3,
    "chargeback": 3,
}


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class PixPaymentService:
    """Serviço de negócio independente de framework para pagamentos PIX."""

    def __init__(
        self,
        provider: PaymentProvider,
        repository: PaymentRepository,
        seller_service: Optional[SellerService] = None,
        min_amount: float = 0.01,
        max_amount: float = 999999.99,
        timeout_minutes: int = 30,
        default_payer_email: Optional[str] = None,
    ):
        self.provider = provider
        self.repository = repository
        self.seller_service = seller_service
        self.min_amount = min_amount
        self.max_amount = max_amount
        self.timeout_minutes = timeout_minutes
        self.default_payer_email = default_payer_email

    def create_payment(
        self,
        amount: float,
        description: str,
        payer_cpf: str,
        payer_email: Optional[str] = None,
        payer_name: Optional[str] = None,
        external_reference: Optional[str] = None,
        seller_id: Optional[str] = None,
        metadata: Optional[dict] = None,
        seller_external_id: Optional[str] = None,
    ) -> PixPaymentEntity:
        if seller_external_id and not seller_id:
            if self.seller_service is None:
                raise InvalidPaymentData("Cobrança com médico não está habilitada neste módulo")
            seller_id = self.seller_service.get_by_external_id(seller_external_id).id

        if amount <= 0 or amount < self.min_amount or amount > self.max_amount:
            raise InvalidPaymentData(f"Valor deve estar entre {self.min_amount} e {self.max_amount}")

        if not description or len(description) > 500:
            raise InvalidPaymentData("Descrição deve ter entre 1 e 500 caracteres")

        cpf = normalize_cpf(payer_cpf)

        payer_email = payer_email or self.default_payer_email
        if not payer_email:
            raise InvalidPaymentData("Email do pagador é obrigatório")

        external_reference = external_reference or f"PIX_{uuid.uuid4().hex[:12].upper()}"

        existing = self._find_by_reference(external_reference)
        if existing:
            if self._is_same_open_charge(existing, amount, seller_id):
                logger.info("Cobrança %s já existe e segue aberta; reaproveitando", external_reference)
                return existing
            raise InvalidPaymentData(f"Referência externa '{external_reference}' já existe")

        access_token, fee_percent = self._charge_auth(seller_id)
        fee_amount = compute_fee(amount, fee_percent)
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=self.timeout_minutes)

        # Chave estável: se o totem repetir a chamada (ou o banco falhar depois do
        # provedor aceitar), o Mercado Pago devolve a mesma cobrança em vez de duplicar.
        idempotency_key = str(uuid.uuid5(uuid.NAMESPACE_URL, f"pix:{seller_id or 'platform'}:{external_reference}"))

        provider_response = self.provider.create_payment(
            amount=amount,
            description=description,
            payer_email=payer_email,
            payer_document=cpf,
            payer_name=payer_name,
            external_reference=external_reference,
            idempotency_key=idempotency_key,
            access_token=access_token,
            application_fee=fee_amount,
            expires_at=expires_at,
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
            custom_metadata={**(metadata or {}), **(provider_response.metadata or {})} or None,
            seller_id=seller_id,
            fee_percent=fee_percent,
            fee_amount=fee_amount,
            expires_at=expires_at,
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
        return self._apply_status(payment, new_status, metadata)

    def sync_payment_status(self, payment_id: str) -> PixPaymentEntity:
        """Consulta o provedor (com o token do médico) e atualiza o status local."""
        payment = self.get_payment(payment_id)
        token = self.seller_service.access_token_for(payment.seller_id) if payment.seller_id else None
        provider_response = self.provider.get_payment(payment.payment_id, access_token=token)
        payment = self._apply_status(payment, provider_response.status, provider_response.metadata)
        return self._auto_refund(payment)

    def refund_payment(self, payment_id: str) -> PixPaymentEntity:
        """Reembolso total de uma cobrança aprovada (o dinheiro e a taxa voltam ao pagador)."""
        payment = self.get_payment(payment_id)
        if payment.status == "refunded":
            return payment
        if payment.status != "approved":
            raise InvalidPaymentData("Só é possível reembolsar uma cobrança aprovada")

        token = self.seller_service.access_token_for(payment.seller_id) if payment.seller_id else None
        refund_id = self.provider.refund_payment(
            payment.payment_id,
            idempotency_key=str(uuid.uuid5(uuid.NAMESPACE_URL, f"refund:{payment.id}")),
            access_token=token,
        )
        payment = self._apply_status(payment, payment.status, {"refund_id": refund_id})
        # O Mercado Pago passa a cobrança para "refunded"; se ainda não, o webhook acerta depois.
        current = self.provider.get_payment(payment.payment_id, access_token=token)
        return self._apply_status(payment, current.status, current.metadata)

    def sync_by_provider_payment_id(self, provider_payment_id: str) -> PixPaymentEntity:
        """Usado pelo webhook: levanta PaymentNotFound se a cobrança não for nossa (ainda)."""
        payment = self.repository.get_by_provider_payment_id(str(provider_payment_id))
        return self.sync_payment_status(payment.id)

    # -- internos ---------------------------------------------------------

    def _apply_status(self, payment: PixPaymentEntity, new_status: str, metadata: Optional[dict]) -> PixPaymentEntity:
        changed = False

        current_rank = _STATUS_RANK.get(payment.status, -1)
        new_rank = _STATUS_RANK.get(new_status)
        if new_status != payment.status and new_rank is not None and new_rank >= current_rank:
            payment.status = new_status
            changed = True
        elif new_status != payment.status:
            logger.info("Status %s ignorado para %s (atual: %s)", new_status, payment.id, payment.status)

        if metadata:
            merged = {**(payment.custom_metadata or {}), **metadata}
            if merged != payment.custom_metadata:
                payment.custom_metadata = merged
                changed = True

        return self.repository.update(payment) if changed else payment

    def _auto_refund(self, payment: PixPaymentEntity) -> PixPaymentEntity:
        """Cobranças de teste (metadata.auto_refund) são devolvidas assim que aprovadas."""
        meta = payment.custom_metadata or {}
        if payment.status != "approved" or meta.get("auto_refund") is not True or meta.get("refund_id"):
            return payment
        try:
            return self.refund_payment(payment.id)
        except PaymentException as exc:
            logger.error("Reembolso automático de %s falhou: %s", payment.id, exc.message)
            return payment

    def _find_by_reference(self, external_reference: str) -> Optional[PixPaymentEntity]:
        try:
            return self.repository.get_by_external_reference(external_reference)
        except PaymentNotFound:
            return None

    @staticmethod
    def _is_same_open_charge(existing: PixPaymentEntity, amount: float, seller_id: Optional[str]) -> bool:
        if existing.status != "pending" or existing.amount != amount or existing.seller_id != seller_id:
            return False
        return existing.expires_at is None or _aware(existing.expires_at) > datetime.now(timezone.utc)

    def _charge_auth(self, seller_id: Optional[str]) -> tuple[Optional[str], float]:
        if not seller_id:
            # Conta da própria plataforma (testes): sem taxa, pois não há a quem repassar.
            return None, 0.0
        if self.seller_service is None:
            raise InvalidPaymentData("Cobrança com médico não está habilitada neste módulo")
        auth = self.seller_service.credentials_for_charge(seller_id)
        return auth.access_token, auth.fee_percent
