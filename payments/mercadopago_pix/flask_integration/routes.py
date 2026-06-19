from __future__ import annotations

import logging
from typing import Optional

from flask import Blueprint, jsonify, request

from ..core.entities import PixPaymentEntity
from ..core.exceptions import InvalidPaymentData, PaymentException, PaymentNotFound, WebhookValidationError
from ..core.services import PixPaymentService
from ..core.webhook import WebhookProcessor
from ..schemas import CreatePixPaymentRequest, PixPaymentListResponse, PixPaymentResponse
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# Local limiter instance — will be initialized by module.init_app at runtime
limiter = Limiter(key_func=get_remote_address)

logger = logging.getLogger(__name__)


def create_pix_blueprint(service: PixPaymentService, webhook_processor: WebhookProcessor) -> Blueprint:
    bp = Blueprint("pix_payments", __name__, url_prefix="/payments/pix")

    @bp.route("/", methods=["POST"])
    @limiter.limit("10 per minute")
    def create_payment():
        data = request.get_json(silent=True)
        if not data:
            return jsonify({"error": "JSON body is required"}), 400

        try:
            payload = CreatePixPaymentRequest(**data)
        except ValueError as exc:
            logger.warning(f"Validação falhou: {exc}")
            return jsonify({"error": str(exc)}), 400

        try:
            payment = service.create_payment(
                amount=payload.amount,
                description=payload.description,
                payer_email=payload.payer_email,
                external_reference=payload.external_reference,
                metadata=payload.metadata,
            )

            response_data = PixPaymentResponse.model_validate(payment)
            return jsonify(response_data.model_dump()), 201

        except InvalidPaymentData as exc:
            return jsonify({"error": exc.message, "code": exc.code}), exc.status_code
        except PaymentException as exc:
            return jsonify({"error": exc.message, "code": exc.code}), exc.status_code
        except Exception as exc:
            logger.error(f"Erro inesperado: {exc}")
            return jsonify({"error": "Internal server error"}), 500

    @bp.route("/", methods=["GET"])
    @limiter.limit("60 per minute")
    def list_payments():
        page = request.args.get("page", 1, type=int)
        per_page = min(request.args.get("per_page", 20, type=int), 100)
        status = request.args.get("status", type=str)
        email = request.args.get("email", type=str)

        if page < 1 or per_page < 1:
            return jsonify({"error": "page e per_page devem ser >= 1"}), 400

        payments, total = service.list_payments(page=page, per_page=per_page, status=status, email=email)
        response_data = PixPaymentListResponse(
            items=[PixPaymentResponse.model_validate(payment).model_dump() for payment in payments],
            total=total,
            page=page,
            per_page=per_page,
        )
        return jsonify(response_data.model_dump()), 200

    @bp.route("/<payment_id>", methods=["GET"])
    @limiter.limit("30 per minute")
    def get_payment(payment_id: str):
        try:
            payment = service.get_payment(payment_id)
            response_data = PixPaymentResponse.model_validate(payment)
            return jsonify(response_data.model_dump()), 200
        except PaymentNotFound as exc:
            return jsonify({"error": exc.message, "code": exc.code}), exc.status_code
        except Exception as exc:
            logger.error(f"Erro ao obter pagamento: {exc}")
            return jsonify({"error": "Internal server error"}), 500

    @bp.route("/<payment_id>/sync", methods=["POST"])
    @limiter.limit("20 per minute")
    def sync_payment_status(payment_id: str):
        try:
            payment = service.sync_payment_status(payment_id)
            response_data = PixPaymentResponse.model_validate(payment)
            return jsonify(response_data.model_dump()), 200
        except PaymentNotFound as exc:
            return jsonify({"error": exc.message, "code": exc.code}), exc.status_code
        except PaymentException as exc:
            return jsonify({"error": exc.message, "code": exc.code}), exc.status_code
        except Exception as exc:
            logger.error(f"Erro inesperado ao sincronizar: {exc}")
            return jsonify({"error": "Internal server error"}), 500

    @bp.route("/webhook", methods=["POST"])
    @limiter.limit("100 per minute")
    def webhook():
        signature = request.headers.get("X-Signature")
        if not signature:
            return jsonify({"error": "X-Signature header is required"}), 400

        body = request.get_data()
        try:
            result = webhook_processor.process_webhook(body, signature)
            return jsonify(result), 200
        except WebhookValidationError as exc:
            return jsonify({"error": exc.message, "code": exc.code}), exc.status_code
        except PaymentException as exc:
            return jsonify({"error": exc.message, "code": exc.code}), exc.status_code
        except Exception as exc:
            logger.error(f"Erro inesperado ao processar webhook: {exc}")
            return jsonify({"error": "Internal server error"}), 500

    @bp.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "Not found"}), 404

    @bp.errorhandler(405)
    def method_not_allowed(error):
        return jsonify({"error": "Method not allowed"}), 405

    return bp
