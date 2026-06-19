"""Provedor abstrato de pagamentos."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class PaymentResponse:
    """Resposta padrão de um pagamento."""

    payment_id: str
    status: str
    qr_code: Optional[str] = None
    qr_code_url: Optional[str] = None
    copy_paste_code: Optional[str] = None
    metadata: Optional[dict] = None


class PaymentProvider(ABC):
    """Classe abstrata para provedores de pagamento."""

    @abstractmethod
    def create_payment(
        self,
        amount: float,
        description: str,
        payer_email: str,
        external_reference: str,
        metadata: Optional[dict] = None,
    ) -> PaymentResponse:
        """Cria um pagamento no provedor.

        Args:
            amount: Valor em reais
            description: Descrição da cobrança
            payer_email: Email do pagador
            external_reference: Referência externa única
            metadata: Dados adicionais

        Returns:
            PaymentResponse com dados da cobrança
        """
        pass

    @abstractmethod
    def get_payment(self, payment_id: str) -> PaymentResponse:
        """Obtém status de um pagamento.

        Args:
            payment_id: ID do pagamento no provedor

        Returns:
            PaymentResponse com status atualizado
        """
        pass

    @abstractmethod
    def validate_webhook(self, request_body: bytes, signature: str) -> dict:
        """Valida e decodifica assinatura de webhook.

        Args:
            request_body: Body da requisição
            signature: Assinatura do webhook

        Returns:
            Dados do webhook validados
        """
        pass
