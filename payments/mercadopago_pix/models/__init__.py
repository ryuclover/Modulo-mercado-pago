"""Modelos de dados para pagamentos PIX."""

from datetime import datetime, timezone
from typing import Optional

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class PixPayment(db.Model):
    """Modelo de pagamento PIX."""

    __tablename__ = "pix_payments"

    id = db.Column(db.String(36), primary_key=True, nullable=False)
    external_reference = db.Column(db.String(255), nullable=False, unique=True, index=True)
    payment_id = db.Column(db.String(255), nullable=False, index=True)
    amount = db.Column(db.Float, nullable=False)
    description = db.Column(db.String(500), nullable=False)
    status = db.Column(
        db.String(50),
        nullable=False,
        default="pending",
        index=True,
    )
    payer_email = db.Column(db.String(255), nullable=False)
    qr_code = db.Column(db.Text, nullable=True)
    qr_code_url = db.Column(db.String(500), nullable=True)
    copy_paste_code = db.Column(db.String(255), nullable=True)
    custom_metadata = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    def __repr__(self) -> str:
        return f"<PixPayment {self.id} - {self.status}>"

    def to_dict(self) -> dict:
        """Converte modelo para dicionário."""
        return {
            "id": self.id,
            "external_reference": self.external_reference,
            "payment_id": self.payment_id,
            "amount": self.amount,
            "description": self.description,
            "status": self.status,
            "payer_email": self.payer_email,
            "qr_code": self.qr_code,
            "qr_code_url": self.qr_code_url,
            "copy_paste_code": self.copy_paste_code,
            "custom_metadata": self.custom_metadata,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ProcessedWebhook(db.Model):
    """Tabela para rastrear webhooks já processados e seus resultados."""

    __tablename__ = "processed_webhooks"

    id = db.Column(db.String(128), primary_key=True, nullable=False)
    processed_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    payload = db.Column(db.JSON, nullable=True)
    result = db.Column(db.JSON, nullable=True)


class PaymentAuditLog(db.Model):
    """Tabela de auditoria para mudanças em pagamentos."""

    __tablename__ = "payment_audit_logs"

    id = db.Column(db.String(36), primary_key=True, nullable=False)
    payment_id = db.Column(db.String(36), nullable=False, index=True)
    action = db.Column(db.String(50), nullable=False)
    old_status = db.Column(db.String(50), nullable=True)
    new_status = db.Column(db.String(50), nullable=True)
    changed_by = db.Column(db.String(255), nullable=True)
    request_id = db.Column(db.String(100), nullable=True, index=True)
    details = db.Column(db.JSON, nullable=True)
    timestamp = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
