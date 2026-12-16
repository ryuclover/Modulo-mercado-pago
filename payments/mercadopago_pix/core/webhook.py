from __future__ import annotations

import logging
from typing import Mapping

from .exceptions import PaymentNotFound
from .providers.base import PaymentProvider
from .services import PixPaymentService

logger = logging.getLogger(__name__)


class WebhookProcessor:
    """Processa notificações de pagamento.

    A notificação do Mercado Pago só avisa *qual* pagamento mudou; o status vem de uma
    consulta à API, então nada do corpo da requisição é aceito como verdade.
    """

    def __init__(self, service: PixPaymentService, provider: PaymentProvider):
        self.service = service
        self.provider = provider

    def process_webhook(self, headers: Mapping[str, str], query: Mapping[str, str], body: bytes) -> dict:
        event = self.provider.validate_webhook(headers, query, body)  # levanta WebhookValidationError

        logger.info("Webhook recebido: type=%s action=%s id=%s", event.type, event.action, event.resource_id)

        if event.type != "payment" or not event.resource_id:
            return {"success": True, "ignored": True, "message": f"Evento ignorado: {event.type}"}

        try:
            payment = self.service.sync_by_provider_payment_id(event.resource_id)
        except PaymentNotFound:
            # A notificação pode chegar antes de gravarmos a cobrança. Para "updated"
            # deixamos o erro subir (404) para o Mercado Pago tentar de novo.
            if event.action == "payment.created":
                return {"success": True, "ignored": True, "message": "Cobrança ainda não registrada"}
            raise

        return {"success": True, "payment_id": payment.id, "status": payment.status}
