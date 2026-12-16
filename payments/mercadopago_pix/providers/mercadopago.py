"""Implementação do provedor Mercado Pago (marketplace com split via application_fee)."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone
from typing import Mapping, Optional
from urllib.parse import urlencode

import requests

from ..core.config import MercadoPagoCredentials
from ..core.exceptions import ConfigurationError, PaymentProviderException, WebhookValidationError
from ..core.providers.base import OAuthProvider, OAuthTokens, PaymentProvider, PaymentResponse, WebhookEvent

logger = logging.getLogger(__name__)


class MercadoPagoProvider(PaymentProvider, OAuthProvider):
    """Provedor Mercado Pago independente de framework."""

    def __init__(self, credentials: MercadoPagoCredentials):
        if not credentials.webhook_secret:
            raise ConfigurationError("MERCADO_PAGO_WEBHOOK_SECRET é obrigatório")

        self.credentials = credentials
        self.base_url = credentials.base_url

    # -- pagamentos -------------------------------------------------------

    def create_payment(
        self,
        amount: float,
        description: str,
        payer_email: str,
        payer_document: str,
        external_reference: str,
        idempotency_key: str,
        access_token: Optional[str] = None,
        application_fee: float = 0.0,
        expires_at: Optional[datetime] = None,
        payer_name: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> PaymentResponse:
        payer: dict = {
            "email": payer_email,
            "identification": {"type": "CPF", "number": payer_document},
        }
        if payer_name:
            payer["first_name"] = payer_name

        payload: dict = {
            "transaction_amount": amount,
            "description": description,
            "payment_method_id": "pix",
            "payer": payer,
            "external_reference": external_reference,
        }

        if application_fee > 0:
            payload["application_fee"] = application_fee
        if expires_at:
            payload["date_of_expiration"] = expires_at.astimezone(timezone.utc).isoformat(timespec="milliseconds")
        if metadata:
            payload["metadata"] = metadata
        if self.credentials.notification_url:
            payload["notification_url"] = self.credentials.notification_url

        data = self._request(
            "POST",
            f"{self.base_url}/payments",
            access_token,
            json=payload,
            extra_headers={"X-Idempotency-Key": idempotency_key},
            error_code="MERCADO_PAGO_CREATE_ERROR",
            error_message="Erro ao criar pagamento no Mercado Pago",
        )

        try:
            transaction_data = data.get("point_of_interaction", {}).get("transaction_data", {})
            return PaymentResponse(
                payment_id=str(data["id"]),
                status=self.map_status(data.get("status")),
                # No Mercado Pago "qr_code" já é o código copia-e-cola (EMV) do Pix;
                # o totem gera a imagem do QR a partir dele.
                qr_code=transaction_data.get("qr_code"),
                qr_code_url=transaction_data.get("ticket_url"),
                copy_paste_code=transaction_data.get("qr_code"),
                metadata={"mercado_pago_id": data["id"]},
            )
        except (KeyError, ValueError) as exc:
            raise PaymentProviderException("Erro ao processar resposta do Mercado Pago", "MERCADO_PAGO_PARSE_ERROR") from exc

    def get_payment(self, payment_id: str, access_token: Optional[str] = None) -> PaymentResponse:
        data = self._request(
            "GET",
            f"{self.base_url}/payments/{payment_id}",
            access_token,
            error_code="MERCADO_PAGO_FETCH_ERROR",
            error_message="Erro ao consultar pagamento no Mercado Pago",
            not_found_code="PAYMENT_NOT_FOUND",
        )
        try:
            return PaymentResponse(
                payment_id=str(data["id"]),
                status=self.map_status(data.get("status")),
                metadata={"mercado_pago_id": data["id"], "status_detail": data.get("status_detail")},
            )
        except KeyError as exc:
            raise PaymentProviderException("Erro ao processar resposta do Mercado Pago", "MERCADO_PAGO_PARSE_ERROR") from exc

    def refund_payment(self, payment_id: str, idempotency_key: str, access_token: Optional[str] = None) -> str:
        # Corpo vazio = reembolso total; feito com o token do médico (quem recebeu o dinheiro).
        data = self._request(
            "POST",
            f"{self.base_url}/payments/{payment_id}/refunds",
            access_token,
            error_code="MERCADO_PAGO_REFUND_ERROR",
            error_message="Erro ao reembolsar pagamento no Mercado Pago",
            extra_headers={"X-Idempotency-Key": idempotency_key},
            not_found_code="PAYMENT_NOT_FOUND",
        )
        return str(data.get("id", ""))

    def map_status(self, status: Optional[str]) -> str:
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
        return status_map.get(status or "", "unknown")

    # -- webhook ----------------------------------------------------------

    def validate_webhook(self, headers: Mapping[str, str], query: Mapping[str, str], body: bytes) -> WebhookEvent:
        """Valida o header x-signature (ts=...,v1=...) conforme a documentação do Mercado Pago.

        O HMAC-SHA256 (chave = segredo do webhook) é calculado sobre
        ``id:<data.id>;request-id:<x-request-id>;ts:<ts>;`` — partes ausentes são omitidas.
        """
        lowered = {str(k).lower(): v for k, v in headers.items()}
        signature = lowered.get("x-signature")
        if not signature:
            raise WebhookValidationError("Header x-signature ausente")

        parts = dict(p.strip().split("=", 1) for p in signature.split(",") if "=" in p)
        ts, received = parts.get("ts"), parts.get("v1")
        if not ts or not received:
            raise WebhookValidationError("Header x-signature malformado")

        try:
            payload = json.loads(body) if body else {}
        except json.JSONDecodeError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}

        data_id = query.get("data.id") or (payload.get("data") or {}).get("id")
        request_id = lowered.get("x-request-id")

        manifest = ""
        if data_id:
            manifest += f"id:{str(data_id).lower()};"
        if request_id:
            manifest += f"request-id:{request_id};"
        manifest += f"ts:{ts};"

        expected = hmac.new(self.credentials.webhook_secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received):
            raise WebhookValidationError("Assinatura de webhook inválida")

        return WebhookEvent(
            type=str(payload.get("type") or query.get("type") or ""),
            action=payload.get("action"),
            resource_id=str(data_id) if data_id else None,
            raw=payload,
        )

    # -- OAuth (conexão da conta do médico) -------------------------------

    def authorization_url(self, state: str) -> str:
        self._require_oauth()
        query = urlencode(
            {
                "client_id": self.credentials.client_id,
                "response_type": "code",
                "platform_id": "mp",
                "state": state,
                "redirect_uri": self.credentials.redirect_uri,
            }
        )
        return f"{self.credentials.auth_url}?{query}"

    def exchange_code(self, code: str) -> OAuthTokens:
        self._require_oauth()
        return self._oauth_token(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self.credentials.redirect_uri,
            }
        )

    def refresh_tokens(self, refresh_token: str) -> OAuthTokens:
        self._require_oauth()
        return self._oauth_token({"grant_type": "refresh_token", "refresh_token": refresh_token})

    def _oauth_token(self, grant: dict) -> OAuthTokens:
        body = {
            "client_id": self.credentials.client_id,
            "client_secret": self.credentials.client_secret,
            **grant,
        }
        try:
            response = requests.post(self.credentials.oauth_url, json=body, timeout=10)
        except requests.RequestException as exc:
            raise PaymentProviderException("Erro ao conectar com Mercado Pago", "MERCADO_PAGO_CONNECTION_ERROR") from exc

        if response.status_code not in (200, 201):
            logger.error("OAuth Mercado Pago falhou: %s %s", response.status_code, response.text)
            raise PaymentProviderException("Mercado Pago recusou a autorização da conta", "MERCADO_PAGO_OAUTH_ERROR")

        try:
            data = response.json()
            return OAuthTokens(
                access_token=data["access_token"],
                refresh_token=data.get("refresh_token"),
                expires_in=data.get("expires_in"),
                user_id=str(data["user_id"]) if data.get("user_id") is not None else None,
            )
        except (KeyError, ValueError) as exc:
            raise PaymentProviderException("Erro ao processar resposta do Mercado Pago", "MERCADO_PAGO_PARSE_ERROR") from exc

    def _require_oauth(self) -> None:
        c = self.credentials
        if not (c.client_id and c.client_secret and c.redirect_uri):
            raise ConfigurationError("MERCADO_PAGO_CLIENT_ID, MERCADO_PAGO_CLIENT_SECRET e MERCADO_PAGO_REDIRECT_URI são obrigatórios")

    # -- HTTP -------------------------------------------------------------

    def _request(
        self,
        method: str,
        url: str,
        access_token: Optional[str],
        *,
        error_code: str,
        error_message: str,
        json: Optional[dict] = None,
        extra_headers: Optional[dict] = None,
        not_found_code: Optional[str] = None,
    ) -> dict:
        token = access_token or self.credentials.access_token
        if not token:
            raise ConfigurationError("Sem access token: informe um médico conectado ou MERCADO_PAGO_ACCESS_TOKEN")

        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json", **(extra_headers or {})}

        try:
            response = requests.request(method, url, json=json, headers=headers, timeout=10)
        except requests.RequestException as exc:
            raise PaymentProviderException("Erro ao conectar com Mercado Pago", "MERCADO_PAGO_CONNECTION_ERROR") from exc

        if response.status_code == 404 and not_found_code:
            raise PaymentProviderException("Pagamento não encontrado no Mercado Pago", not_found_code)

        if response.status_code not in (200, 201):
            logger.error("%s: %s %s", error_message, response.status_code, response.text)
            raise PaymentProviderException(f"{error_message}: {response.text}", error_code)

        try:
            return response.json()
        except ValueError as exc:
            raise PaymentProviderException("Erro ao processar resposta do Mercado Pago", "MERCADO_PAGO_PARSE_ERROR") from exc
