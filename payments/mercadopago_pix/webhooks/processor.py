"""Processadores de webhooks para pagamentos PIX."""

import json
import logging
from typing import Optional

from ..exceptions import PaymentProviderException, WebhookValidationError
from ..providers.base import PaymentProvider
from ..services import PixPaymentService

logger = logging.getLogger(__name__)


class WebhookProcessor:
    """Processador de webhooks do Mercado Pago."""

    def __init__(self, service: PixPaymentService, provider: PaymentProvider):
        """Inicializa o processador de webhooks.

        Args:
            service: Serviço de pagamentos
            provider: Provedor de pagamentos
        """
        self.service = service
        self.provider = provider

    def process_webhook(self, request_body: bytes, signature: str) -> dict:
        """Processa notificação de webhook.

        Args:
            request_body: Body da requisição (raw bytes)
            signature: Assinatura do webhook

        Returns:
            Resultado do processamento

        Raises:
            WebhookValidationError: Se validação falhar
            PaymentProviderException: Se houver erro ao processar
        """
        try:
            # Valida assinatura
            webhook_data = self.provider.validate_webhook(request_body, signature)

            logger.info(f"Webhook recebido: {webhook_data.get('type')}")

            # Extrai dados do pagamento
            payment_data = webhook_data.get("data", {})
            payment_id = payment_data.get("id")
            action = webhook_data.get("action")

            if not payment_id:
                logger.error("Webhook sem ID de pagamento")
                raise WebhookValidationError("Webhook inválido: sem payment_id")

            # Processa conforme ação
            if action == "payment.created":
                return self._handle_payment_created(payment_id, payment_data)
            elif action == "payment.updated":
                return self._handle_payment_updated(payment_id, payment_data)
            else:
                logger.warning(f"Ação não tratada: {action}")
                return {"success": False, "message": f"Ação não suportada: {action}"}

        except WebhookValidationError:
            raise
        except PaymentProviderException as e:
            logger.error(f"Erro ao processar webhook: {e.message}")
            raise WebhookValidationError(f"Erro ao validar webhook: {e.message}")

    def _handle_payment_created(self, payment_id: str, payment_data: dict) -> dict:
        """Trata webhook de pagamento criado.

        Args:
            payment_id: ID do pagamento
            payment_data: Dados do pagamento

        Returns:
            Resultado do processamento
        """
        logger.info(f"Pagamento criado: {payment_id}")
        # Aqui você pode executar lógica adicional se necessário
        return {"success": True, "message": "Pagamento recebido", "payment_id": payment_id}

    def _handle_payment_updated(self, payment_id: str, payment_data: dict) -> dict:
        """Trata webhook de pagamento atualizado.

        Args:
            payment_id: ID do pagamento
            payment_data: Dados do pagamento

        Returns:
            Resultado do processamento
        """
        try:
            status = payment_data.get("status")
            status_detail = payment_data.get("status_detail")

            logger.info(f"Pagamento atualizado: {payment_id} -> {status}")

            # Atualiza pagamento no banco
            self.service.update_payment_status(
                payment_id=str(payment_id),
                new_status=self.provider._map_status(status),
                metadata={"mercado_pago_status_detail": status_detail},
            )

            logger.info(f"Pagamento sincronizado: {payment_id}")
            return {"success": True, "message": "Pagamento atualizado", "payment_id": payment_id}

        except Exception as e:
            logger.error(f"Erro ao atualizar pagamento {payment_id}: {str(e)}")
            raise WebhookValidationError(f"Erro ao processar webhook: {str(e)}")
