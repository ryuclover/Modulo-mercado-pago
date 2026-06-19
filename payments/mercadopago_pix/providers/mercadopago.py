"""Implementação do provedor Mercado Pago."""

import hashlib
import hmac
import json
import logging
from typing import Optional

import requests
from pybreaker import CircuitBreaker

from ..core.config import MercadoPagoCredentials
from ..core.exceptions import ConfigurationError, PaymentProviderException
from ..core.providers.base import PaymentProvider, PaymentResponse

logger = logging.getLogger(__name__)


class MercadoPagoProvider(PaymentProvider):
    """Provedor de pagamento Mercado Pago independente de framework."""

    def __init__(self, credentials: MercadoPagoCredentials):
        if not credentials.access_token or not credentials.webhook_secret:
            raise ConfigurationError("MERCADO_PAGO_ACCESS_TOKEN e MERCADO_PAGO_WEBHOOK_SECRET são obrigatórios")

        self.credentials = credentials
        self.headers = {
            "Authorization": f"Bearer {credentials.access_token}",
            "Content-Type": "application/json",
        }
        self.base_url = credentials.base_url
        # Circuit breaker to avoid cascading failures to Mercado Pago
        self.breaker = CircuitBreaker(fail_max=5, reset_timeout=60)

    def create_payment(
        self,
        amount: float,
        description: str,
        payer_email: str,
        external_reference: str,
        metadata: Optional[dict] = None,
    ) -> PaymentResponse:
        payload = {
            "transaction_amount": amount,
            "description": description,
            "payment_method_id": "pix",
            "payer": {
                "email": payer_email,
                "identification": {"type": "CPF", "number": "00000000000"},
            },
            "external_reference": external_reference,
        }

        if metadata:
            payload["metadata"] = metadata

        if self.credentials.notification_url:
            payload["notification_url"] = self.credentials.notification_url

        try:
            response = self.breaker.call(
                lambda: requests.post(
                    f"{self.base_url}/payments",
                    json=payload,
                    headers=self.headers,
                    timeout=10,
                )
            )
        except Exception as exc:
            raise PaymentProviderException("Erro ao conectar com Mercado Pago", "MERCADO_PAGO_CONNECTION_ERROR") from exc

        if response.status_code not in (200, 201):
            raise PaymentProviderException(
                f"Erro ao criar pagamento no Mercado Pago: {response.text}",
                "MERCADO_PAGO_CREATE_ERROR",
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise PaymentProviderException("Erro ao processar resposta do Mercado Pago", "MERCADO_PAGO_PARSE_ERROR") from exc

        tx_data = data.get("point_of_interaction", {}).get("transaction_data", {})
        qr = tx_data.get("qr_code")
        copy = tx_data.get("copy_paste_code") or qr

        return PaymentResponse(
            payment_id=str(data["id"]),
            status=self.map_status(data.get("status")),
            qr_code=qr,
            copy_paste_code=copy,
            metadata={"mercado_pago_id": data["id"]},
        )

    def get_payment(self, payment_id: str) -> PaymentResponse:
        try:
            response = self.breaker.call(
                lambda: requests.get(
                    f"{self.base_url}/payments/{payment_id}",
                    headers=self.headers,
                    timeout=10,
                )
            )
        except Exception as exc:
            raise PaymentProviderException("Erro ao conectar com Mercado Pago", "MERCADO_PAGO_CONNECTION_ERROR") from exc

        if response.status_code == 404:
            raise PaymentProviderException(f"Pagamento {payment_id} não encontrado", "PAYMENT_NOT_FOUND")

        if response.status_code != 200:
            raise PaymentProviderException(
                f"Erro ao consultar pagamento no Mercado Pago: {response.text}",
                "MERCADO_PAGO_FETCH_ERROR",
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise PaymentProviderException("Erro ao processar resposta do Mercado Pago", "MERCADO_PAGO_PARSE_ERROR") from exc

        return PaymentResponse(
            payment_id=str(data["id"]),
            status=self.map_status(data.get("status")),
            metadata={"mercado_pago_id": data["id"], "status_detail": data.get("status_detail")},
        )

    def validate_webhook(self, request_body: bytes, signature: str) -> dict:
        try:
            expected_signature = hmac.new(
                self.credentials.webhook_secret.encode(),
                request_body,
                hashlib.sha256,
            ).hexdigest()

            if not hmac.compare_digest(signature, expected_signature):
                raise PaymentProviderException("Assinatura de webhook inválida", "WEBHOOK_SIGNATURE_INVALID")

            return json.loads(request_body)

        except json.JSONDecodeError as exc:
            raise PaymentProviderException("Erro ao decodificar webhook", "WEBHOOK_DECODE_ERROR") from exc

    def map_status(self, status: str) -> str:
        status_map = {
            "pending": "pending",
            "approved": "approved",
            "authorized": "authorized",
            "in_process": "processing",
            "in_mediation": "disputed",
            "rejected": "rejected",
            "cancelled": "cancelled",
            "refunded": "refunded",
            "charged_back": "chargeback",
        }
        return status_map.get(status, "unknown")
