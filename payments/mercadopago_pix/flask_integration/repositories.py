from __future__ import annotations

from typing import Optional, Tuple

from ..core.entities import PixPaymentEntity
from ..core.exceptions import PaymentNotFound
from ..core.repositories.base import PaymentRepository
from ..models import PixPayment, db
from ..models import PaymentAuditLog
import uuid
from flask import g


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
        )
        db.session.add(model)
        db.session.commit()
        # Audit log: creation
        try:
            audit = PaymentAuditLog(
                id=str(uuid.uuid4()),
                payment_id=model.id,
                action="created",
                old_status=None,
                new_status=model.status,
                changed_by="system",
                request_id=getattr(g, "request_id", None),
                details={"external_reference": model.external_reference},
            )
            db.session.add(audit)
            db.session.commit()
        except Exception:
            db.session.rollback()
        return self._to_entity(model)

    def get_by_id(self, payment_id: str) -> PixPaymentEntity:
        model = PixPayment.query.get(payment_id)
        if not model:
            raise PaymentNotFound(payment_id)
        return self._to_entity(model)

    def get_by_external_reference(self, external_reference: str) -> PixPaymentEntity:
        model = PixPayment.query.filter_by(external_reference=external_reference).first()
        if not model:
            raise PaymentNotFound(external_reference)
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
        model = PixPayment.query.get(payment.id)
        if not model:
            raise PaymentNotFound(payment.id)

        old_status = model.status
        model.status = payment.status
        model.custom_metadata = payment.custom_metadata
        db.session.commit()

        # Audit log: status update
        try:
            audit = PaymentAuditLog(
                id=str(uuid.uuid4()),
                payment_id=model.id,
                action="status_updated",
                old_status=old_status,
                new_status=model.status,
                changed_by="system",
                request_id=getattr(g, "request_id", None),
                details={"status_detail": (payment.custom_metadata or {}).get("mercado_pago_status_detail")},
            )
            db.session.add(audit)
            db.session.commit()
        except Exception:
            db.session.rollback()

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
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
