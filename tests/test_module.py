"""Testes unitários para o módulo PIX."""

import unittest
import uuid
from flask import Flask
from unittest.mock import MagicMock

from payments.mercadopago_pix.exceptions import (
    InvalidPaymentData,
    PaymentNotFound,
    WebhookValidationError,
)
from payments.mercadopago_pix.flask_integration.module import FlaskPixPaymentModule
from payments.mercadopago_pix.models import db
from payments.mercadopago_pix.providers import PaymentResponse
from payments.mercadopago_pix.schemas import CreatePixPaymentRequest
from payments.mercadopago_pix.utils import format_currency, validate_email
from payments.mercadopago_pix.core.repositories.base import PaymentRepository
from payments.mercadopago_pix.core.services import PixPaymentService


class InMemoryPaymentRepository(PaymentRepository):
    def __init__(self):
        self._storage = {}

    def save(self, payment):
        self._storage[payment.id] = payment
        return payment

    def get_by_id(self, payment_id):
        payment = self._storage.get(payment_id)
        if not payment:
            raise PaymentNotFound(payment_id)
        return payment

    def get_by_external_reference(self, external_reference):
        for payment in self._storage.values():
            if payment.external_reference == external_reference:
                return payment
        raise PaymentNotFound(external_reference)

    def list(self, page=1, per_page=20, status=None, email=None):
        items = list(self._storage.values())
        if status is not None:
            items = [p for p in items if p.status == status]
        if email is not None:
            items = [p for p in items if p.payer_email == email]

        total = len(items)
        start = (page - 1) * per_page
        end = start + per_page
        return items[start:end], total

    def update(self, payment):
        if payment.id not in self._storage:
            raise PaymentNotFound(payment.id)
        self._storage[payment.id] = payment
        return payment


class TestPixModuleFullFlow(unittest.TestCase):
    """Teste único que valida o fluxo completo do módulo PIX."""

    def test_full_pix_module_flow(self):
        # Exceções básicas
        exc = PaymentNotFound("123")
        self.assertEqual(exc.code, "PAYMENT_NOT_FOUND")
        self.assertEqual(exc.status_code, 404)

        exc = InvalidPaymentData("Erro de validação")
        self.assertEqual(exc.code, "INVALID_PAYMENT_DATA")
        self.assertEqual(exc.status_code, 400)

        exc = WebhookValidationError("Assinatura inválida")
        self.assertEqual(exc.code, "WEBHOOK_VALIDATION_ERROR")
        self.assertEqual(exc.status_code, 401)

        # Validação de schemas
        data = {
            "amount": 100.50,
            "description": "Descrição",
            "payer_email": "test@example.com",
        }
        request = CreatePixPaymentRequest(**data)
        self.assertEqual(request.amount, 100.50)
        self.assertEqual(request.description, "Descrição")

        with self.assertRaises(ValueError):
            CreatePixPaymentRequest(**{
                "amount": -100.00,
                "description": "Descrição",
                "payer_email": "test@example.com",
            })

        with self.assertRaises(ValueError):
            CreatePixPaymentRequest(**{
                "amount": 100.00,
                "description": "Descrição",
                "payer_email": "invalid-email",
            })

        # Utilitários
        self.assertTrue(validate_email("test@example.com"))
        self.assertTrue(validate_email("user.name+tag@example.co.uk"))
        self.assertFalse(validate_email("invalid"))
        self.assertFalse(validate_email("@example.com"))
        self.assertFalse(validate_email("test@.com"))
        self.assertEqual(format_currency(100.50), "R$ 100,50")
        self.assertEqual(format_currency(1000.00), "R$ 1.000,00")
        self.assertEqual(format_currency(0.01), "R$ 0,01")

        # Serviço com provider falso (mock)
        provider = MagicMock()
        provider.create_payment.return_value = PaymentResponse(
            payment_id="mp_123",
            status="pending",
            qr_code="000201...",
            copy_paste_code="pix_123",
            metadata={"mercado_pago_id": 123},
        )
        provider.get_payment.return_value = PaymentResponse(
            payment_id="mp_123",
            status="approved",
            qr_code="000201...",
            copy_paste_code="pix_123",
            metadata={"mercado_pago_id": 123},
        )

        repository = InMemoryPaymentRepository()
        service = PixPaymentService(provider=provider, repository=repository)

        payment = service.create_payment(
            amount=150.00,
            description="Pagamento de teste",
            payer_email="cliente@test.com",
            external_reference="TEST_REF_001",
            metadata={"order_id": 1},
        )

        self.assertEqual(payment.amount, 150.00)
        self.assertEqual(payment.status, "pending")
        self.assertEqual(payment.payment_id, "mp_123")
        self.assertEqual(payment.custom_metadata, {"mercado_pago_id": 123})

        listed, total = service.list_payments(page=1, per_page=10)
        self.assertEqual(total, 1)
        self.assertEqual(listed[0].id, payment.id)

        loaded = service.get_payment(payment.id)
        self.assertEqual(loaded.id, payment.id)

        synced = service.sync_payment_status(payment.id)
        self.assertEqual(synced.status, "approved")

        with self.assertRaises(InvalidPaymentData):
            service.create_payment(
                amount=150.00,
                description="Pagamento de teste",
                payer_email="cliente@test.com",
                external_reference="TEST_REF_001",
            )

        # Valida registro de blueprint no Flask e rota de criação
        app = Flask(__name__)
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
        app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

        module = FlaskPixPaymentModule(app, provider=provider, repository=repository)

        with app.test_client() as client:
            result = client.post(
                "/payments/pix/",
                json={
                    "amount": 200.00,
                    "description": "Teste rota",
                    "payer_email": "rota@test.com",
                    "external_reference": f"TEST_ROUTE_{uuid.uuid4().hex[:8]}",
                },
            )
            self.assertEqual(result.status_code, 201)
            body = result.get_json()
            self.assertEqual(body["status"], "pending")
            self.assertIn("qr_code", body)

            missing = client.post("/payments/pix/", json={})
            self.assertEqual(missing.status_code, 400)

    def test_global_integration_flow(self):
        provider = MagicMock()
        provider.create_payment.return_value = PaymentResponse(
            payment_id="mp_456",
            status="pending",
            qr_code="000201...",
            copy_paste_code="pix_456",
            metadata={"order_id": 456},
        )
        provider.get_payment.return_value = PaymentResponse(
            payment_id="mp_456",
            status="approved",
            qr_code="000201...",
            copy_paste_code="pix_456",
            metadata={"order_id": 456},
        )

        repository = InMemoryPaymentRepository()

        app = Flask(__name__)
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
        app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

        module = FlaskPixPaymentModule(app, provider=provider, repository=repository)

        with app.test_client() as client:
            create_response = client.post(
                "/payments/pix/",
                json={
                    "amount": 250.00,
                    "description": "Fluxo global",
                    "payer_email": "global@test.com",
                    "external_reference": "GLOBAL_REF_001",
                },
            )
            self.assertEqual(create_response.status_code, 201)
            created = create_response.get_json()
            self.assertEqual(created["status"], "pending")
            self.assertIn("qr_code", created)

            list_response = client.get("/payments/pix/?page=1&per_page=10")
            self.assertEqual(list_response.status_code, 200)
            list_body = list_response.get_json()
            self.assertEqual(list_body["total"], 1)
            self.assertEqual(list_body["items"][0]["external_reference"], "GLOBAL_REF_001")

            payment_id = created["id"]
            sync_response = client.post(f"/payments/pix/{payment_id}/sync")
            self.assertEqual(sync_response.status_code, 200)
            sync_body = sync_response.get_json()
            self.assertEqual(sync_body["status"], "approved")

            show_response = client.get(f"/payments/pix/{payment_id}")
            self.assertEqual(show_response.status_code, 200)
            show_body = show_response.get_json()
            self.assertEqual(show_body["status"], "approved")


if __name__ == "__main__":
    unittest.main()
