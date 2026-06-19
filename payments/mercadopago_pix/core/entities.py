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
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
