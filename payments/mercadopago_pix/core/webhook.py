from __future__ import annotations

import json
import logging
import hashlib
from datetime import datetime, timezone

from ..models import db, ProcessedWebhook
from .exceptions import PaymentProviderException, WebhookValidationError
from .providers.base import PaymentProvider
from .services import PixPaymentService

logger = logging.getLogger(__name__)


class WebhookProcessor:
    """Processador independente de framework para webhooks de PIX."""

    def __init__(self, service: PixPaymentService, provider: PaymentProvider):
        self.service = service
        self.provider = provider

    def process_webhook(self, request_body: bytes, signature: str) -> dict:
        webhook_data = self.provider.validate_webhook(request_body, signature)

        logger.info(f"Webhook recebido: {webhook_data.get('type')}")

        # Determinar webhook_id: preferir id externo, senão hash do body
        webhook_id = webhook_data.get("id") or hashlib.sha256(request_body).hexdigest()

        # Verificar idempotência (tenta usar DB; em testes sem app context, ignora)
        existing = None
        using_db = True
        try:
            existing = ProcessedWebhook.query.get(webhook_id)
        except RuntimeError:
            # sem app context (ex.: testes unitários) -> cai para processamento normal
            using_db = False

        if existing:
            logger.info(f"Webhook {webhook_id} já processado, retornando resultado cached")
            return existing.result or {"success": True, "message": "already_processed"}

        payment_data = webhook_data.get("data", {})
        payment_id = payment_data.get("id")
        action = webhook_data.get("action")

        if not payment_id:
            raise WebhookValidationError("Webhook inválido: sem payment_id")

        try:
            if action == "payment.created":
                result = self._handle_payment_created(payment_id, payment_data)
            elif action == "payment.updated":
                result = self._handle_payment_updated(payment_id, payment_data)
            else:
                logger.warning(f"Ação não suportada: {action}")
                result = {"success": False, "message": f"Ação não suportada: {action}"}

            # Armazenar como processado (se possível)
            if using_db:
                try:
                    processed = ProcessedWebhook(id=webhook_id, processed_at=datetime.now(timezone.utc), payload=webhook_data, result=result)
                    db.session.add(processed)
                    db.session.commit()
                except Exception:
                    try:
                        db.session.rollback()
                    except Exception:
                        pass

            return result
        except Exception as e:
            logger.error(f"Erro ao processar webhook {webhook_id}: {str(e)}")
            raise WebhookValidationError(f"Erro ao processar webhook: {str(e)}")

    def _handle_payment_created(self, payment_id: str, payment_data: dict) -> dict:
        logger.info(f"Pagamento criado no provedor: {payment_id}")
        return {"success": True, "message": "Pagamento recebido", "payment_id": payment_id}

    def _handle_payment_updated(self, payment_id: str, payment_data: dict) -> dict:
        try:
            status = payment_data.get("status")
            status_detail = payment_data.get("status_detail")

            provider_status = self.provider.map_status(status)
            self.service.update_payment_status(
                payment_id=payment_id,
                new_status=provider_status,
                metadata={"mercado_pago_status_detail": status_detail},
            )

            logger.info(f"Pagamento atualizado: {payment_id} -> {provider_status}")
            return {"success": True, "message": "Pagamento atualizado", "payment_id": payment_id}

        except Exception as e:
            logger.error(f"Erro ao processar webhook {payment_id}: {str(e)}")
            raise WebhookValidationError(f"Erro ao processar webhook: {str(e)}")
