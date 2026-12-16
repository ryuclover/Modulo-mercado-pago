from __future__ import annotations

from typing import Optional, Tuple

from cryptography.fernet import Fernet, InvalidToken

from ..core.entities import PixPaymentEntity, SellerEntity
from ..core.exceptions import ConfigurationError, PaymentNotFound, SellerNotFound
from ..core.repositories.base import PaymentRepository, SellerRepository
from ..models import PixPayment, PixSeller, db


class SqlAlchemyPaymentRepository(PaymentRepository):
    def save(self, payment: PixPaymentEntity) -> PixPaymentEntity:
        model = PixPayment(
            id=payment.id,
            external_reference=payment.external_reference,
            payment_id=payment.payment_id,
            amount=payment.amount,
            description=payment.description,
            status=payment.status,
            payer_email=payment.payer_email,
            qr_code=payment.qr_code,
            qr_code_url=payment.qr_code_url,
            copy_paste_code=payment.copy_paste_code,
            custom_metadata=payment.custom_metadata,
            seller_id=payment.seller_id,
            fee_percent=payment.fee_percent,
            fee_amount=payment.fee_amount,
            expires_at=payment.expires_at,
        )
        db.session.add(model)
        db.session.commit()
        return self._to_entity(model)

    def get_by_id(self, payment_id: str) -> PixPaymentEntity:
        model = db.session.get(PixPayment, payment_id)
        if not model:
            raise PaymentNotFound(payment_id)
        return self._to_entity(model)

    def get_by_external_reference(self, external_reference: str) -> PixPaymentEntity:
        model = PixPayment.query.filter_by(external_reference=external_reference).first()
        if not model:
            raise PaymentNotFound(external_reference)
        return self._to_entity(model)

    def get_by_provider_payment_id(self, provider_payment_id: str) -> PixPaymentEntity:
        model = PixPayment.query.filter_by(payment_id=provider_payment_id).first()
        if not model:
            raise PaymentNotFound(provider_payment_id)
        return self._to_entity(model)

    def list(
        self,
        page: int = 1,
        per_page: int = 20,
        status: str | None = None,
        email: str | None = None,
    ) -> Tuple[list[PixPaymentEntity], int]:
        query = PixPayment.query
        if status:
            query = query.filter_by(status=status)
        if email:
            query = query.filter_by(payer_email=email)

        total = query.count()
        items = query.order_by(PixPayment.created_at.desc()).paginate(page=page, per_page=per_page).items
        return [self._to_entity(item) for item in items], total

    def update(self, payment: PixPaymentEntity) -> PixPaymentEntity:
        model = db.session.get(PixPayment, payment.id)
        if not model:
            raise PaymentNotFound(payment.id)

        model.status = payment.status
        model.custom_metadata = payment.custom_metadata
        db.session.commit()
        return self._to_entity(model)

    def _to_entity(self, model: PixPayment) -> PixPaymentEntity:
        return PixPaymentEntity(
            id=model.id,
            external_reference=model.external_reference,
            payment_id=model.payment_id,
            amount=model.amount,
            description=model.description,
            status=model.status,
            payer_email=model.payer_email,
            qr_code=model.qr_code,
            qr_code_url=model.qr_code_url,
            copy_paste_code=model.copy_paste_code,
            custom_metadata=model.custom_metadata,
            seller_id=model.seller_id,
            fee_percent=model.fee_percent or 0.0,
            fee_amount=model.fee_amount or 0.0,
            expires_at=model.expires_at,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )


class TokenCipher:
    """Cifra os tokens dos médicos antes de gravar no banco."""

    def __init__(self, key: str):
        try:
            self._fernet = Fernet(key.encode() if isinstance(key, str) else key)
        except (ValueError, TypeError) as exc:
            raise ConfigurationError(
                "PIX_ENCRYPTION_KEY inválida. Gere uma com: "
                "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
            ) from exc

    def encrypt(self, value: Optional[str]) -> Optional[str]:
        return self._fernet.encrypt(value.encode()).decode() if value else None

    def decrypt(self, value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        try:
            return self._fernet.decrypt(value.encode()).decode()
        except InvalidToken as exc:
            raise ConfigurationError("Não foi possível decifrar o token: PIX_ENCRYPTION_KEY mudou?") from exc


class SqlAlchemySellerRepository(SellerRepository):
    def __init__(self, cipher: TokenCipher):
        self.cipher = cipher

    def save(self, seller: SellerEntity) -> SellerEntity:
        model = PixSeller(id=seller.id)
        self._fill(model, seller)
        db.session.add(model)
        db.session.commit()
        return self._to_entity(model)

    def get_by_id(self, seller_id: str) -> SellerEntity:
        model = db.session.get(PixSeller, seller_id)
        if not model:
            raise SellerNotFound(seller_id)
        return self._to_entity(model)

    def get_by_external_id(self, external_id: str) -> SellerEntity:
        model = PixSeller.query.filter_by(external_id=external_id).first()
        if not model:
            raise SellerNotFound(external_id)
        return self._to_entity(model)

    def get_by_oauth_state(self, state: str) -> SellerEntity:
        model = PixSeller.query.filter_by(oauth_state=state).first()
        if not model:
            raise SellerNotFound("(state)")
        return self._to_entity(model)

    def list(self) -> list[SellerEntity]:
        return [self._to_entity(m) for m in PixSeller.query.order_by(PixSeller.name).all()]

    def update(self, seller: SellerEntity) -> SellerEntity:
        model = db.session.get(PixSeller, seller.id)
        if not model:
            raise SellerNotFound(seller.id)
        self._fill(model, seller)
        db.session.commit()
        return self._to_entity(model)

    def _fill(self, model: PixSeller, seller: SellerEntity) -> None:
        model.name = seller.name
        model.external_id = seller.external_id
        model.mp_user_id = seller.mp_user_id
        model.access_token_enc = self.cipher.encrypt(seller.access_token)
        model.refresh_token_enc = self.cipher.encrypt(seller.refresh_token)
        model.token_expires_at = seller.token_expires_at
        model.fee_percent = seller.fee_percent
        model.active = seller.active
        model.oauth_state = seller.oauth_state

    def _to_entity(self, model: PixSeller) -> SellerEntity:
        return SellerEntity(
            id=model.id,
            name=model.name,
            external_id=model.external_id,
            mp_user_id=model.mp_user_id,
            access_token=self.cipher.decrypt(model.access_token_enc),
            refresh_token=self.cipher.decrypt(model.refresh_token_enc),
            token_expires_at=model.token_expires_at,
            fee_percent=model.fee_percent,
            active=model.active,
            oauth_state=model.oauth_state,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
