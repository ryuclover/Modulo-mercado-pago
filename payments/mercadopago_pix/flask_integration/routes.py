from __future__ import annotations

import hmac
import html
import logging
from functools import wraps
from typing import Optional

from flask import Blueprint, jsonify, request
from pydantic import ValidationError

from ..core.exceptions import PaymentException, PaymentNotFound, SellerNotFound
from ..core.sellers import SellerService
from ..core.services import PixPaymentService
from ..core.webhook import WebhookProcessor
from ..schemas import (
    CreatePixPaymentRequest,
    CreateSellerRequest,
    PixPaymentListResponse,
    PixPaymentResponse,
    UpdateSellerRequest,
)

logger = logging.getLogger(__name__)


def _validation_message(exc: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors())


def create_pix_blueprint(
    service: PixPaymentService,
    webhook_processor: WebhookProcessor,
    api_key: str,
    seller_service: Optional[SellerService] = None,
) -> Blueprint:
    bp = Blueprint("pix_payments", __name__, url_prefix="/payments/pix")

    def require_api_key(view):
        """Rotas de cobrança e administração só para o backend (ex.: clinics), via X-API-Key."""

        @wraps(view)
        def wrapper(*args, **kwargs):
            sent = request.headers.get("X-API-Key", "")
            if not hmac.compare_digest(sent.encode(), api_key.encode()):
                return jsonify({"error": "API key inválida ou ausente", "code": "UNAUTHORIZED"}), 401
            return view(*args, **kwargs)

        return wrapper

    def handled(view):
        """Traduz as exceções do módulo em respostas JSON."""

        @wraps(view)
        def wrapper(*args, **kwargs):
            try:
                return view(*args, **kwargs)
            except PaymentException as exc:
                return jsonify({"error": exc.message, "code": exc.code}), exc.status_code
            except Exception:
                logger.exception("Erro inesperado em %s", request.path)
                return jsonify({"error": "Internal server error"}), 500

        return wrapper

    # ---------------------------------------------------------------- pagamentos

    @bp.route("/", methods=["POST"])
    @require_api_key
    @handled
    def create_payment():
        data = request.get_json(silent=True)
        if not data:
            return jsonify({"error": "JSON body is required"}), 400

        try:
            payload = CreatePixPaymentRequest(**data)
        except ValidationError as exc:
            message = _validation_message(exc)
            logger.warning("Validação falhou: %s", message)
            return jsonify({"error": message, "code": "INVALID_PAYMENT_DATA"}), 400

        payment = service.create_payment(
            amount=payload.amount,
            description=payload.description,
            payer_cpf=payload.payer_cpf,
            payer_email=payload.payer_email,
            payer_name=payload.payer_name,
            external_reference=payload.external_reference,
            seller_id=payload.seller_id,
            seller_external_id=payload.seller_external_id,
            metadata=payload.metadata,
        )
        return jsonify(PixPaymentResponse.model_validate(payment).model_dump()), 201

    @bp.route("/", methods=["GET"])
    @require_api_key
    @handled
    def list_payments():
        reference = request.args.get("external_reference")
        if reference:
            try:
                found = [service.get_payment_by_external_reference(reference)]
            except PaymentNotFound:
                found = []
            items = [PixPaymentResponse.model_validate(p).model_dump() for p in found]
            return jsonify({"items": items, "total": len(items), "page": 1, "per_page": len(items) or 1}), 200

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
    @require_api_key
    @handled
    def get_payment(payment_id: str):
        payment = service.get_payment(payment_id)
        return jsonify(PixPaymentResponse.model_validate(payment).model_dump()), 200

    @bp.route("/<payment_id>/sync", methods=["POST"])
    @require_api_key
    @handled
    def sync_payment_status(payment_id: str):
        payment = service.sync_payment_status(payment_id)
        return jsonify(PixPaymentResponse.model_validate(payment).model_dump()), 200

    @bp.route("/<payment_id>/refund", methods=["POST"])
    @require_api_key
    @handled
    def refund_payment(payment_id: str):
        payment = service.refund_payment(payment_id)
        return jsonify(PixPaymentResponse.model_validate(payment).model_dump()), 200

    # ------------------------------------------------------------------ webhook

    @bp.route("/webhook", methods=["POST"])
    @handled
    def webhook():
        # Autenticado pela assinatura x-signature (não pela API key: quem chama é o Mercado Pago).
        result = webhook_processor.process_webhook(request.headers, request.args.to_dict(), request.get_data())
        return jsonify(result), 200

    # ------------------------------------------------------------------ médicos

    if seller_service is not None:

        def seller_json(seller):
            return seller.to_public_dict(default_fee_percent=seller_service.default_fee_percent)

        @bp.route("/sellers", methods=["POST"])
        @require_api_key
        @handled
        def create_seller():
            try:
                payload = CreateSellerRequest(**(request.get_json(silent=True) or {}))
            except ValidationError as exc:
                return jsonify({"error": _validation_message(exc), "code": "INVALID_SELLER_DATA"}), 400

            seller, authorization_url = seller_service.create(payload.name, payload.fee_percent, payload.external_id)
            return jsonify({**seller_json(seller), "authorization_url": authorization_url}), 201

        @bp.route("/sellers", methods=["GET"])
        @require_api_key
        @handled
        def list_sellers():
            external_id = request.args.get("external_id")
            if external_id:
                try:
                    return jsonify({"items": [seller_json(seller_service.get_by_external_id(external_id))]}), 200
                except SellerNotFound:
                    return jsonify({"items": []}), 200
            return jsonify({"items": [seller_json(s) for s in seller_service.list()]}), 200

        @bp.route("/sellers/<seller_id>", methods=["GET"])
        @require_api_key
        @handled
        def get_seller(seller_id: str):
            return jsonify(seller_json(seller_service.get(seller_id))), 200

        @bp.route("/sellers/<seller_id>", methods=["PATCH"])
        @require_api_key
        @handled
        def update_seller(seller_id: str):
            try:
                payload = UpdateSellerRequest(**(request.get_json(silent=True) or {}))
            except ValidationError as exc:
                return jsonify({"error": _validation_message(exc), "code": "INVALID_SELLER_DATA"}), 400

            changes = {k: getattr(payload, k) for k in payload.model_fields_set}
            return jsonify(seller_json(seller_service.update(seller_id, changes))), 200

        @bp.route("/sellers/<seller_id>/authorize", methods=["POST"])
        @require_api_key
        @handled
        def reauthorize_seller(seller_id: str):
            """Gera novo link para o médico (re)conectar a conta do Mercado Pago."""
            return jsonify({"authorization_url": seller_service.authorization_url(seller_id)}), 200

        @bp.route("/sellers/<seller_id>/disconnect", methods=["POST"])
        @require_api_key
        @handled
        def disconnect_seller(seller_id: str):
            return jsonify(seller_json(seller_service.disconnect(seller_id))), 200

        @bp.route("/sellers/oauth/callback", methods=["GET"])
        @handled
        def oauth_callback():
            # Aberto no navegador do médico; protegido pelo state de uso único.
            if request.args.get("error"):
                return _page("Autorização cancelada", "A conta do Mercado Pago não foi conectada."), 400

            seller = seller_service.complete_authorization(request.args.get("code", ""), request.args.get("state", ""))
            return _page("Conta conectada", f"Tudo certo, {html.escape(seller.name)}! Você já pode fechar esta página."), 200

    @bp.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "Not found"}), 404

    @bp.errorhandler(405)
    def method_not_allowed(error):
        return jsonify({"error": "Method not allowed"}), 405

    return bp


def _page(title: str, message: str) -> str:
    return (
        "<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{title}</title></head>"
        "<body style='font-family:sans-serif;text-align:center;margin-top:20vh'>"
        f"<h1>{title}</h1><p>{message}</p></body></html>"
    )
