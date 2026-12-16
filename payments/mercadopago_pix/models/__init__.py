"""Modelos de dados para pagamentos PIX."""

from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def _now():
    return datetime.now(timezone.utc)


class PixSeller(db.Model):
    """Médico (recebedor). Tokens ficam cifrados (Fernet) nas colunas *_enc."""

    __tablename__ = "pix_sellers"

    id = db.Column(db.String(36), primary_key=True, nullable=False)
    name = db.Column(db.String(255), nullable=False)
    external_id = db.Column(db.String(64), nullable=True, unique=True, index=True)
    mp_user_id = db.Column(db.String(64), nullable=True, index=True)
    access_token_enc = db.Column(db.Text, nullable=True)
    refresh_token_enc = db.Column(db.Text, nullable=True)
    token_expires_at = db.Column(db.DateTime(timezone=True), nullable=True)
    fee_percent = db.Column(db.Float, nullable=True)  # NULL = percentual padrão
    active = db.Column(db.Boolean, nullable=False, default=True)
    oauth_state = db.Column(db.String(64), nullable=True, unique=True, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_now)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)

    def __repr__(self) -> str:
        return f"<PixSeller {self.id} - {self.name}>"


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
    copy_paste_code = db.Column(db.Text, nullable=True)  # o EMV do Pix passa de 255 caracteres
    custom_metadata = db.Column(db.JSON, nullable=True)
    seller_id = db.Column(db.String(36), db.ForeignKey("pix_sellers.id"), nullable=True, index=True)
    fee_percent = db.Column(db.Float, nullable=False, default=0.0)
    fee_amount = db.Column(db.Float, nullable=False, default=0.0)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_now, index=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)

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
            "seller_id": self.seller_id,
            "fee_percent": self.fee_percent,
            "fee_amount": self.fee_amount,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
