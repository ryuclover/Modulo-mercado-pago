"""Rotas (Endpoints) para pagamentos PIX."""

import logging
from typing import Optional

from flask import Blueprint, jsonify, request

from ..exceptions import InvalidPaymentData, PaymentException, PaymentNotFound, WebhookValidationError
from ..schemas import CreatePixPaymentRequest, PixPaymentListResponse, PixPaymentResponse
from ..services import PixPaymentService
from ..webhooks import WebhookProcessor

logger = logging.getLogger(__name__)


def create_pix_blueprint(service: PixPaymentService, webhook_processor: WebhookProcessor) -> Blueprint:
    """Cria o Blueprint de rotas PIX.

    Args:
        service: Serviço de pagamentos PIX
        webhook_processor: Processador de webhooks

    Returns:
        Blueprint configurado
    """
    bp = Blueprint("pix_payments", __name__, url_prefix="/payments/pix")

    @bp.route("/", methods=["POST"])
    def create_payment():
        """Cria uma cobrança PIX.

        Request JSON:
        {
            "amount": 100.00,
            "description": "Descrição da cobrança",
            "payer_email": "cliente@email.com",
            "external_reference": "PED123" (opcional),
            "metadata": {} (opcional)
        }

        Returns:
            201 Created com dados da cobrança
            400 Bad Request se dados inválidos
            502 Bad Gateway se erro com provedor
        """
        try:
            # Valida schema
            data = request.get_json()
            if not data:
                return jsonify({"error": "JSON body is required"}), 400

            try:
                payload = CreatePixPaymentRequest(**data)
            except ValueError as e:
                logger.warning(f"Validação falhou: {str(e)}")
                return jsonify({"error": str(e)}), 400

            # Cria pagamento
            payment = service.create_payment(
                amount=payload.amount,
                description=payload.description,
                payer_email=payload.payer_email,
                external_reference=payload.external_reference,
                metadata=payload.metadata,
            )

            response_data = PixPaymentResponse.model_validate(payment)
            logger.info(f"Pagamento criado com sucesso: {payment.id}")

            return jsonify(response_data.model_dump()), 201

        except InvalidPaymentData as e:
            logger.warning(f"Dados inválidos: {e.message}")
            return jsonify({"error": e.message, "code": e.code}), e.status_code

        except PaymentException as e:
            logger.error(f"Erro de pagamento: {e.message}")
            return jsonify({"error": e.message, "code": e.code}), e.status_code

        except Exception as e:
            logger.error(f"Erro inesperado: {str(e)}")
            return jsonify({"error": "Internal server error"}), 500

    @bp.route("/", methods=["GET"])
    def list_payments():
        """Lista pagamentos PIX com filtros opcionais.

        Query Parameters:
        - page: Número da página (default: 1)
        - per_page: Itens por página (default: 20, máx: 100)
        - status: Filtro por status (pending, approved, rejected, etc)
        - email: Filtro por email do pagador

        Returns:
            200 OK com lista de pagamentos
        """
        try:
            page = request.args.get("page", 1, type=int)
            per_page = min(request.args.get("per_page", 20, type=int), 100)
            status = request.args.get("status", type=str)
            email = request.args.get("email", type=str)

            # Valida paginação
            if page < 1 or per_page < 1:
                return jsonify({"error": "page e per_page devem ser >= 1"}), 400

            payments, total = service.list_payments(page=page, per_page=per_page, status=status, email=email)

            response_data = PixPaymentListResponse(
                items=[PixPaymentResponse.model_validate(p).model_dump() for p in payments],
                total=total,
                page=page,
                per_page=per_page,
            )

            logger.info(f"Listados {len(payments)} pagamentos")
            return jsonify(response_data.model_dump()), 200

        except Exception as e:
            logger.error(f"Erro ao listar pagamentos: {str(e)}")
            return jsonify({"error": "Internal server error"}), 500

    @bp.route("/<payment_id>", methods=["GET"])
    def get_payment(payment_id: str):
        """Obtém detalhes de um pagamento.

        Args:
            payment_id: ID do pagamento (path parameter)

        Returns:
            200 OK com dados do pagamento
            404 Not Found se pagamento não existir
        """
        try:
            payment = service.get_payment(payment_id)
            response_data = PixPaymentResponse.model_validate(payment)
            logger.info(f"Pagamento obtido: {payment_id}")
            return jsonify(response_data.model_dump()), 200

        except PaymentNotFound as e:
            logger.warning(f"Pagamento não encontrado: {payment_id}")
            return jsonify({"error": e.message, "code": e.code}), e.status_code

        except Exception as e:
            logger.error(f"Erro ao obter pagamento: {str(e)}")
            return jsonify({"error": "Internal server error"}), 500

    @bp.route("/<payment_id>/sync", methods=["POST"])
    def sync_payment_status(payment_id: str):
        """Sincroniza status de um pagamento com o provedor.

        Args:
            payment_id: ID do pagamento (path parameter)

        Returns:
            200 OK com status atualizado
            404 Not Found se pagamento não existir
            502 Bad Gateway se erro com provedor
        """
        try:
            payment = service.sync_payment_status(payment_id)
            response_data = PixPaymentResponse.model_validate(payment)
            logger.info(f"Pagamento sincronizado: {payment_id}")
            return jsonify(response_data.model_dump()), 200

        except PaymentNotFound as e:
            logger.warning(f"Pagamento não encontrado: {payment_id}")
            return jsonify({"error": e.message, "code": e.code}), e.status_code

        except PaymentException as e:
            logger.error(f"Erro ao sincronizar pagamento: {e.message}")
            return jsonify({"error": e.message, "code": e.code}), e.status_code

        except Exception as e:
            logger.error(f"Erro inesperado ao sincronizar: {str(e)}")
            return jsonify({"error": "Internal server error"}), 500

    @bp.route("/webhook", methods=["POST"])
    def webhook():
        """Recebe notificações de webhooks do Mercado Pago.

        Header obrigatório:
        - X-Signature: Assinatura HMAC SHA256 do webhook

        Returns:
            200 OK se webhook processado com sucesso
            400 Bad Request se header ausente
            401 Unauthorized se validação falhar
            500 Internal Server Error se erro ao processar
        """
        try:
            # Extrai signature
            signature = request.headers.get("X-Signature")
            if not signature:
                logger.warning("Webhook recebido sem X-Signature header")
                return jsonify({"error": "X-Signature header is required"}), 400

            # Obtém body raw
            body = request.get_data()
            logger.debug(f"Raw webhook body bytes: {body}")
            logger.debug(f"Raw webhook body repr: {repr(body)}")

            # Processa webhook
            result = webhook_processor.process_webhook(body, signature)

            logger.info(f"Webhook processado com sucesso: {result}")
            return jsonify(result), 200

        except WebhookValidationError as e:
            logger.warning(f"Validação de webhook falhou: {e.message}")
            return jsonify({"error": e.message, "code": e.code}), e.status_code

        except PaymentException as e:
            logger.error(f"Erro ao processar webhook: {e.message}")
            return jsonify({"error": e.message, "code": e.code}), e.status_code

        except Exception as e:
            logger.error(f"Erro inesperado ao processar webhook: {str(e)}")
            return jsonify({"error": "Internal server error"}), 500

    # Handler para erros no blueprint
    @bp.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "Not found"}), 404

    @bp.errorhandler(405)
    def method_not_allowed(error):
        return jsonify({"error": "Method not allowed"}), 405

    return bp
