from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class PixPaymentEntity:
    """Entidade de domínio para pagamento PIX."""

    id: str
    external_reference: str
    payment_id: str
    amount: float
    description: str
    status: str
    payer_email: str
    qr_code: Optional[str] = None
    qr_code_url: Optional[str] = None
    copy_paste_code: Optional[str] = None
    custom_metadata: Optional[dict] = None
    seller_id: Optional[str] = None
    fee_percent: float = 0.0
    fee_amount: float = 0.0
    expires_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def to_dict(self) -> dict:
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


@dataclass
class SellerEntity:
    """Médico (recebedor) com conta Mercado Pago conectada via OAuth."""

    id: str
    name: str
    external_id: Optional[str] = None  # id do médico no sistema chamador (ex.: Medicos.id)
    mp_user_id: Optional[str] = None
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    token_expires_at: Optional[datetime] = None
    # None = usa o percentual padrão da plataforma.
    fee_percent: Optional[float] = None
    active: bool = True
    oauth_state: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @property
    def connected(self) -> bool:
        return bool(self.access_token)

    def to_public_dict(self, default_fee_percent: Optional[float] = None) -> dict:
        """Representação segura: nunca inclui tokens nem o state do OAuth."""
        effective = self.fee_percent if self.fee_percent is not None else default_fee_percent
        return {
            "id": self.id,
            "name": self.name,
            "external_id": self.external_id,
            "mp_user_id": self.mp_user_id,
            "connected": self.connected,
            "active": self.active,
            "fee_percent": self.fee_percent,
            "effective_fee_percent": effective,
            "token_expires_at": self.token_expires_at.isoformat() if self.token_expires_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
