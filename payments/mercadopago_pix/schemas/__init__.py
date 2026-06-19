"""Schemas de validação para pagamentos PIX."""

from datetime import datetime, timezone
from typing import Optional, Any
import json
import re
from datetime import datetime, timezone

from pydantic import BaseModel, EmailStr, Field, field_validator, field_serializer, ConfigDict


class CreatePixPaymentRequest(BaseModel):
    """Schema para criação de pagamento PIX."""

    amount: float = Field(..., gt=0, description="Valor em reais (deve ser > 0)")
    description: str = Field(..., min_length=1, max_length=500, description="Descrição da cobrança")
    payer_email: EmailStr = Field(..., description="Email do pagador")
    external_reference: Optional[str] = Field(
        default=None, max_length=255, description="Referência externa (pedido, transação, etc.)"
    )
    metadata: Optional[dict] = Field(default=None, description="Dados adicionais")

    @field_validator("amount")
    def validate_amount(cls, v: float) -> float:
        """Valida que o valor tem no máximo 2 casas decimais."""
        if round(v, 2) != v:
            raise ValueError("Valor deve ter no máximo 2 casas decimais")
        return round(v, 2)

    @field_validator("description")
    def strip_description(cls, v: str) -> str:
        if v is None:
            return v
        return v.strip()

    @field_validator("payer_email")
    def normalize_email(cls, v: EmailStr) -> EmailStr:
        # garante lowercase e trim
        return EmailStr(str(v).strip().lower())

    @field_validator("external_reference")
    def clean_external_ref(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        # permitir apenas caracteres seguros (alfa-num + -_.)
        if not re.match(r"^[A-Za-z0-9\-_.]+$", v):
            raise ValueError("external_reference contém caracteres inválidos")
        return v

    @field_validator("metadata")
    def validate_metadata(cls, v: Optional[dict]) -> Optional[dict]:
        if v is None:
            return None
        # garantir chaves como string e valores serializáveis em JSON
        try:
            json.dumps(v)
        except Exception:
            raise ValueError("metadata deve ser um objeto JSON-serializável")
        return v


class PixPaymentResponse(BaseModel):
    """Schema de resposta para pagamento PIX."""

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
    created_at: Optional[str | datetime] = None
    updated_at: Optional[str | datetime] = None

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("created_at", "updated_at")
    def serialize_datetime(self, value: Optional[str | datetime]) -> Optional[str]:
        """Serializa datetime para ISO-8601 string com sufixo Z (UTC)."""
        if value is None:
            return None
        if isinstance(value, datetime):
            # garante timezone-aware em UTC, usa milissegundos e retorna com sufixo 'Z'
            return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        return str(value)


class PixPaymentListResponse(BaseModel):
    """Schema de resposta para listagem de pagamentos."""

    items: list[PixPaymentResponse]
    total: int
    page: int
    per_page: int


class WebhookPaymentNotification(BaseModel):
    """Schema para notificação de webhook do Mercado Pago."""

    action: str
    api_version: str
    data: dict
    id: str
    live_mode: bool
    type: str
    user_id: int
    date_created: str

    model_config = ConfigDict(from_attributes=True)

    @field_validator("date_created")
    def parse_date_created(cls, v: str) -> str | datetime:
        if v is None:
            return v
        # aceita ISO strings com Z
        try:
            if v.endswith("Z"):
                v2 = v.replace("Z", "+00:00")
            else:
                v2 = v
            return datetime.fromisoformat(v2).astimezone(timezone.utc)
        except Exception:
            raise ValueError("date_created deve ser uma ISO datetime válida")

    @field_validator("user_id")
    def validate_user_id(cls, v: Any) -> int:
        try:
            uid = int(v)
        except Exception:
            raise ValueError("user_id deve ser um inteiro")
        if uid < 0:
            raise ValueError("user_id inválido")
        return uid

    @field_validator("action")
    def validate_action(cls, v: str) -> str:
        allowed = {"created", "updated", "deleted", "patched"}
        if v not in allowed:
            # não falha feio — apenas normaliza para lowercase
            return v.lower()
        return v
