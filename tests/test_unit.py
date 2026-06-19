import hmac
import hashlib
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from flask import Flask

from payments.mercadopago_pix.flask_integration.config_loader import (
    load_env,
    load_mercado_pago_credentials,
    load_pix_module_config,
)
from payments.mercadopago_pix.flask_integration.repositories import SqlAlchemyPaymentRepository
from payments.mercadopago_pix.models import db
from payments.mercadopago_pix.providers.base import PaymentResponse
from payments.mercadopago_pix.providers.mercadopago import MercadoPagoProvider
from payments.mercadopago_pix.core.exceptions import (
    InvalidPaymentData,
    PaymentNotFound,
    PaymentProviderException,
    WebhookValidationError,
)
from payments.mercadopago_pix.core.services import PixPaymentService
from payments.mercadopago_pix.core.entities import PixPaymentEntity
from payments.mercadopago_pix.core.repositories.base import PaymentRepository
from payments.mercadopago_pix.core.webhook import WebhookProcessor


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


class DummyResponse:
    def __init__(self, status_code, data, text=""):
        self.status_code = status_code
        self._data = data
        self.text = text

    def json(self):
        return self._data


def make_credentials():
    return SimpleNamespace(
        access_token="token",
        webhook_secret="secret",
        base_url="https://api.mercadopago.com",
        notification_url=None,
    )


def make_provider_mock():
    provider = MagicMock()
    provider.create_payment.return_value = PaymentResponse(
        payment_id="mp_123",
        status="pending",
        qr_code="QR...",
        copy_paste_code="COPY",
        metadata={"mercado_pago_id": 1},
    )
    provider.get_payment.return_value = PaymentResponse(
        payment_id="mp_123",
        status="approved",
        metadata={"mercado_pago_id": 1},
    )
    return provider


@pytest.fixture(autouse=True)
def cleanup_env():
    yield
    for key in [
        "MERCADO_PAGO_ACCESS_TOKEN",
        "MERCADO_PAGO_WEBHOOK_SECRET",
        "MERCADO_PAGO_BASE_URL",
        "MERCADO_PAGO_NOTIFICATION_URL",
        "PIX_MIN_AMOUNT",
        "PIX_MAX_AMOUNT",
        "PIX_LOG_LEVEL",
    ]:
        os.environ.pop(key, None)


def test_load_env_and_credentials(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "MERCADO_PAGO_ACCESS_TOKEN=test-token\n"
        "MERCADO_PAGO_WEBHOOK_SECRET=test-secret\n"
        "MERCADO_PAGO_BASE_URL=https://api.mercadopago.com/v1\n"
        "MERCADO_PAGO_NOTIFICATION_URL=https://example.com/webhook\n"
        "PIX_MIN_AMOUNT=5.00\n"
        "PIX_MAX_AMOUNT=500.00\n"
        "PIX_LOG_LEVEL=DEBUG\n"
    )

    load_env(env_file)
    creds = load_mercado_pago_credentials()
    config = load_pix_module_config()

    assert creds.access_token == "test-token"
    assert creds.webhook_secret == "test-secret"
    assert creds.base_url == "https://api.mercadopago.com/v1"
    assert creds.notification_url == "https://example.com/webhook"
    assert config.min_amount == 5.00
    assert config.max_amount == 500.00
    assert config.log_level == "DEBUG"


def test_create_payment_success():
    creds = make_credentials()
    provider = MercadoPagoProvider(creds)

    data = {"id": 123, "point_of_interaction": {"transaction_data": {"qr_code": "QRVAL", "copy_paste_code": "COPIA"}}}

    with patch("payments.mercadopago_pix.providers.mercadopago.requests.post") as mock_post:
        mock_post.return_value = DummyResponse(201, data)
        resp = provider.create_payment(1.0, "desc", "a@b.com", "REF123")

        assert resp.payment_id == "123"
        assert resp.qr_code == "QRVAL"
        assert resp.copy_paste_code == "COPIA"


def test_create_payment_fallback_copy():
    creds = make_credentials()
    provider = MercadoPagoProvider(creds)

    data = {"id": 124, "point_of_interaction": {"transaction_data": {"qr_code": "QRONLY"}}}

    with patch("payments.mercadopago_pix.providers.mercadopago.requests.post") as mock_post:
        mock_post.return_value = DummyResponse(201, data)
        resp = provider.create_payment(2.0, "desc", "a@b.com", "REF124")

        assert resp.payment_id == "124"
        assert resp.qr_code == "QRONLY"
        assert resp.copy_paste_code == "QRONLY"


def test_create_payment_connection_error():
    creds = make_credentials()
    provider = MercadoPagoProvider(creds)

    with patch("payments.mercadopago_pix.providers.mercadopago.requests.post") as mock_post:
        mock_post.side_effect = Exception("conn fail")
        with pytest.raises(PaymentProviderException) as exc_info:
            provider.create_payment(1.0, "desc", "a@b.com", "REFERR")

    assert exc_info.value.code == "MERCADO_PAGO_CONNECTION_ERROR"


def test_create_payment_http_error():
    creds = make_credentials()
    provider = MercadoPagoProvider(creds)

    with patch("payments.mercadopago_pix.providers.mercadopago.requests.post") as mock_post:
        mock_post.return_value = DummyResponse(400, {"error": "bad request"}, text="bad request")
        with pytest.raises(PaymentProviderException) as exc_info:
            provider.create_payment(1.0, "desc", "a@b.com", "REFERR")

    assert exc_info.value.code == "MERCADO_PAGO_CREATE_ERROR"


def test_create_payment_invalid_json():
    creds = make_credentials()
    provider = MercadoPagoProvider(creds)

    class BadResponse(DummyResponse):
        def json(self):
            raise ValueError("invalid json")

    with patch("payments.mercadopago_pix.providers.mercadopago.requests.post") as mock_post:
        mock_post.return_value = BadResponse(201, {})
        with pytest.raises(PaymentProviderException) as exc_info:
            provider.create_payment(1.0, "desc", "a@b.com", "REFERR")

    assert exc_info.value.code == "MERCADO_PAGO_PARSE_ERROR"


def test_get_payment_404():
    creds = make_credentials()
    provider = MercadoPagoProvider(creds)

    with patch("payments.mercadopago_pix.providers.mercadopago.requests.get") as mock_get:
        mock_get.return_value = DummyResponse(404, {"message": "not found"}, text="not found")
        with pytest.raises(PaymentProviderException) as exc_info:
            provider.get_payment("mp_001")

    assert exc_info.value.code == "PAYMENT_NOT_FOUND"


def test_get_payment_fetch_error():
    creds = make_credentials()
    provider = MercadoPagoProvider(creds)

    with patch("payments.mercadopago_pix.providers.mercadopago.requests.get") as mock_get:
        mock_get.return_value = DummyResponse(500, {"error": "server"}, text="server")
        with pytest.raises(PaymentProviderException) as exc_info:
            provider.get_payment("mp_001")

    assert exc_info.value.code == "MERCADO_PAGO_FETCH_ERROR"


def test_get_payment_connection_error():
    creds = make_credentials()
    provider = MercadoPagoProvider(creds)

    with patch("payments.mercadopago_pix.providers.mercadopago.requests.get") as mock_get:
        mock_get.side_effect = Exception("conn fail")
        with pytest.raises(PaymentProviderException) as exc_info:
            provider.get_payment("mp_001")

    assert exc_info.value.code == "MERCADO_PAGO_CONNECTION_ERROR"


def test_validate_webhook_success():
    creds = make_credentials()
    prov = MercadoPagoProvider(creds)
    body = b'{"id": 10, "action": "payment"}'
    sig = hmac.new(creds.webhook_secret.encode(), body, hashlib.sha256).hexdigest()

    data = prov.validate_webhook(body, sig)
    assert isinstance(data, dict)
    assert data["id"] == 10


def test_validate_webhook_invalid_signature():
    creds = make_credentials()
    prov = MercadoPagoProvider(creds)
    body = b'{"id": 10}'
    bad_sig = "deadbeef"

    with pytest.raises(PaymentProviderException):
        prov.validate_webhook(body, bad_sig)


def test_validate_webhook_invalid_json():
    creds = make_credentials()
    prov = MercadoPagoProvider(creds)
    body = b'invalid json'
    sig = hmac.new(creds.webhook_secret.encode(), body, hashlib.sha256).hexdigest()

    with pytest.raises(PaymentProviderException):
        prov.validate_webhook(body, sig)


def test_service_create_and_sync_success():
    provider = make_provider_mock()
    repo = InMemoryPaymentRepository()
    service = PixPaymentService(provider=provider, repository=repo)

    payment = service.create_payment(10.0, "d", "a@b.com", external_reference="REF1")
    assert payment.amount == 10.0
    assert payment.status == "pending"

    synced = service.sync_payment_status(payment.id)
    assert synced.status == "approved"


def test_service_create_duplicate_external_reference():
    provider = make_provider_mock()
    repo = InMemoryPaymentRepository()
    service = PixPaymentService(provider=provider, repository=repo)

    service.create_payment(5.0, "d", "a@b.com", external_reference="DUP")
    with pytest.raises(InvalidPaymentData):
        service.create_payment(5.0, "d", "a@b.com", external_reference="DUP")


def test_service_provider_failure_raises():
    provider = make_provider_mock()
    provider.create_payment.side_effect = PaymentProviderException("fail", "MP_ERR")
    repo = InMemoryPaymentRepository()
    service = PixPaymentService(provider=provider, repository=repo)

    with pytest.raises(PaymentProviderException):
        service.create_payment(1.0, "d", "a@b.com")


def test_inmemory_repository_save_get_update_list():
    repo = InMemoryPaymentRepository()
    payment = PixPaymentEntity(
        id="p1",
        external_reference="E1",
        payment_id="mp1",
        amount=10.0,
        description="d",
        status="pending",
        payer_email="a@b.com",
    )
    repo.save(payment)

    got = repo.get_by_id("p1")
    assert got.id == "p1"

    got.status = "approved"
    repo.update(got)
    assert repo.get_by_id("p1").status == "approved"

    got2 = repo.get_by_external_reference("E1")
    assert got2.id == "p1"

    items, total = repo.list()
    assert total == 1


def test_inmemory_repository_get_by_id_not_found():
    repo = InMemoryPaymentRepository()
    with pytest.raises(PaymentNotFound):
        repo.get_by_id("missing")


def test_sqlalchemy_repository_save_get_update_list(tmp_path):
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)
    with app.app_context():
        db.create_all()
        repo = SqlAlchemyPaymentRepository()

        payment = PixPaymentEntity(
            id="p1",
            external_reference="REF1",
            payment_id="mp1",
            amount=50.0,
            description="desc",
            status="pending",
            payer_email="a@b.com",
        )
        saved = repo.save(payment)
        assert saved.id == payment.id
        assert saved.external_reference == payment.external_reference

        loaded = repo.get_by_id(payment.id)
        assert loaded.payment_id == payment.payment_id

        loaded.status = "approved"
        updated = repo.update(loaded)
        assert updated.status == "approved"

        found = repo.get_by_external_reference(payment.external_reference)
        assert found.id == payment.id

        items, total = repo.list()
        assert total == 1
        assert items[0].id == payment.id


def test_sqlalchemy_repository_not_found(tmp_path):
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)
    with app.app_context():
        db.create_all()
        repo = SqlAlchemyPaymentRepository()

        with pytest.raises(PaymentNotFound):
            repo.get_by_id("missing")


def test_core_webhook_process_created_action():
    provider = MagicMock()
    provider.validate_webhook.return_value = {
        "action": "payment.created",
        "data": {"id": "mp_001"},
        "type": "payment",
    }
    service = PixPaymentService(provider=provider, repository=InMemoryPaymentRepository())
    processor = WebhookProcessor(service=service, provider=provider)

    result = processor.process_webhook(b"{}", "sig")

    assert result["success"] is True
    assert result["message"] == "Pagamento recebido"
    assert result["payment_id"] == "mp_001"


def test_core_webhook_process_updated_action():
    provider = MagicMock()
    provider.validate_webhook.return_value = {
        "action": "payment.updated",
        "data": {"id": "mp_002", "status": "approved", "status_detail": "paid"},
        "type": "payment",
    }
    provider.map_status.return_value = "approved"
    service = PixPaymentService(provider=provider, repository=InMemoryPaymentRepository())
    service.repository.save(
        PixPaymentEntity(
            id="mp_002",
            external_reference="REF002",
            payment_id="mp_002",
            amount=10.0,
            description="test",
            status="pending",
            payer_email="a@b.com",
        )
    )

    processor = WebhookProcessor(service=service, provider=provider)
    result = processor.process_webhook(b"{}", "sig")

    assert result["success"] is True
    assert result["message"] == "Pagamento atualizado"
    assert result["payment_id"] == "mp_002"
    provider.map_status.assert_called_once_with("approved")


def test_core_webhook_missing_id_raises():
    provider = MagicMock()
    provider.validate_webhook.return_value = {
        "action": "payment.updated",
        "data": {},
        "type": "payment",
    }
    processor = WebhookProcessor(service=PixPaymentService(provider=provider, repository=InMemoryPaymentRepository()), provider=provider)

    with pytest.raises(WebhookValidationError):
        processor.process_webhook(b"{}", "sig")


def test_core_webhook_validation_error_bubbles():
    provider = MagicMock()
    provider.validate_webhook.side_effect = WebhookValidationError("Invalid signature")
    processor = WebhookProcessor(service=PixPaymentService(provider=provider, repository=InMemoryPaymentRepository()), provider=provider)

    with pytest.raises(WebhookValidationError):
        processor.process_webhook(b"{}", "sig")
