"""Schemas de validação para pagamentos PIX."""

from datetime import datetime, timezone
from typing import Optional

from ..core.exceptions import InvalidPaymentData
from ..core.validators import normalize_cpf
from pydantic import BaseModel, EmailStr, Field, field_validator, field_serializer, ConfigDict


class CreatePixPaymentRequest(BaseModel):
    """Schema para criação de pagamento PIX."""

    amount: float = Field(..., gt=0, description="Valor em reais (deve ser > 0)")
    description: str = Field(..., min_length=1, max_length=500, description="Descrição da cobrança")
    payer_cpf: str = Field(..., description="CPF do pagador (com ou sem máscara)")
    payer_email: Optional[EmailStr] = Field(default=None, description="Email do pagador (usa o padrão do módulo se omitido)")
    payer_name: Optional[str] = Field(default=None, max_length=100, description="Nome do pagador")
    seller_id: Optional[str] = Field(
        default=None, max_length=36, description="Médico que recebe. Sem ele, cobra na conta da plataforma, sem taxa"
    )
    seller_external_id: Optional[str] = Field(
        default=None, max_length=64, description="Alternativa ao seller_id: o id do médico no sistema chamador"
    )
    external_reference: Optional[str] = Field(
        default=None, max_length=255, description="Referência externa (pedido, transação, etc.)"
    )
    metadata: Optional[dict] = Field(default=None, description="Dados adicionais")

    @field_validator("payer_cpf")
    def validate_cpf(cls, v: str) -> str:
        try:
            return normalize_cpf(v)
        except InvalidPaymentData as exc:
            raise ValueError(exc.message)

    @field_validator("amount")
    def validate_amount(cls, v: float) -> float:
        """Valida que o valor tem no máximo 2 casas decimais."""
        if round(v, 2) != v:
            raise ValueError("Valor deve ter no máximo 2 casas decimais")
        return round(v, 2)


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
    seller_id: Optional[str] = None
    fee_percent: float = 0.0
    fee_amount: float = 0.0
    expires_at: Optional[str | datetime] = None
    created_at: Optional[str | datetime] = None
    updated_at: Optional[str | datetime] = None

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("expires_at", "created_at", "updated_at")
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


class CreateSellerRequest(BaseModel):
    """Cadastro de médico. fee_percent omitido = usa o percentual padrão."""

    name: str = Field(..., min_length=1, max_length=255)
    external_id: Optional[str] = Field(default=None, max_length=64)
    fee_percent: Optional[float] = Field(default=None, ge=0, le=50)


class UpdateSellerRequest(BaseModel):
    """Só os campos enviados são alterados; fee_percent: null volta ao padrão."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    fee_percent: Optional[float] = Field(default=None, ge=0, le=50)
    active: Optional[bool] = None
