"""Testes do módulo PIX (split por médico via Mercado Pago).

O HTTP do Mercado Pago é simulado; todo o resto (Flask, SQLAlchemy, cifra de tokens,
assinatura de webhook) roda de verdade.
"""

import hashlib
import hmac
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
from flask import Flask

from payments.mercadopago_pix.core.config import MercadoPagoCredentials, PixModuleConfig
from payments.mercadopago_pix.core.exceptions import InvalidPaymentData
from payments.mercadopago_pix.core.validators import compute_fee, normalize_cpf
from payments.mercadopago_pix.flask_integration.module import FlaskPixPaymentModule
from payments.mercadopago_pix.models import PixSeller, db
from payments.mercadopago_pix.providers import MercadoPagoProvider
from payments.mercadopago_pix.schemas import CreatePixPaymentRequest
from payments.mercadopago_pix.utils import format_currency, validate_email

VALID_CPF = "529.982.247-25"
API_KEY = "test-api-key"
WEBHOOK_SECRET = "webhook-secret"
AUTH = {"X-API-Key": API_KEY}
MODULE = "payments.mercadopago_pix.providers.mercadopago.requests"


class FakeResponse:
    def __init__(self, status_code=201, data=None):
        self.status_code = status_code
        self._data = data if data is not None else {}
        self.text = str(self._data)

    def json(self):
        return self._data


class FakeMercadoPago:
    """Simula a API: guarda as chamadas e devolve respostas configuráveis."""

    def __init__(self):
        self.calls = []
        self.payment_status = "pending"
        self._next_id = 1000

    def request(self, method, url, json=None, headers=None, timeout=None):
        self.calls.append({"method": method, "url": url, "json": json, "headers": headers})
        if method == "POST" and url.endswith("/payments"):
            self._next_id += 1
            return FakeResponse(
                201,
                {
                    "id": self._next_id,
                    "status": "pending",
                    "point_of_interaction": {
                        "transaction_data": {"qr_code": "000201PIXCOPIAECOLA", "ticket_url": "https://mp/ticket"}
                    },
                },
            )
        if method == "POST" and url.endswith("/refunds"):
            self.payment_status = "refunded"
            return FakeResponse(201, {"id": 555, "status": "approved"})
        if method == "GET" and "/payments/" in url:
            return FakeResponse(200, {"id": int(url.rsplit("/", 1)[1]), "status": self.payment_status, "status_detail": "x"})
        return FakeResponse(404, {})

    def post(self, url, json=None, timeout=None):
        self.calls.append({"method": "POST", "url": url, "json": json, "headers": None})
        grant = (json or {}).get("grant_type")
        n = len(self.calls)
        return FakeResponse(
            200,
            {
                "access_token": f"seller-token-{n}",
                "refresh_token": f"seller-refresh-{n}",
                "expires_in": 15552000 if grant == "authorization_code" else 15552000,
                "user_id": 777,
            },
        )


def sign(secret, data_id, request_id="req-1", ts="1700000000"):
    manifest = f"id:{data_id};request-id:{request_id};ts:{ts};"
    v1 = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    return {"x-signature": f"ts={ts},v1={v1}", "x-request-id": request_id}


class PixTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = Flask(__name__)
        self.app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{Path(self.tmp.name) / 'pix.db'}"
        self.app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

        self.fake = FakeMercadoPago()
        patcher = patch(MODULE)
        self.requests_mock = patcher.start()
        self.requests_mock.request.side_effect = self.fake.request
        self.requests_mock.post.side_effect = self.fake.post
        self.requests_mock.RequestException = Exception
        self.addCleanup(patcher.stop)

        credentials = MercadoPagoCredentials(
            webhook_secret=WEBHOOK_SECRET,
            access_token="platform-token",
            client_id="app-id",
            client_secret="app-secret",
            redirect_uri="https://pix.example.com/payments/pix/sellers/oauth/callback",
            notification_url="https://pix.example.com/payments/pix/webhook",
        )
        self.config = PixModuleConfig(
            api_key=API_KEY,
            encryption_key=Fernet.generate_key().decode(),
            default_fee_percent=3.0,
            default_payer_email="paciente@totem.local",
        )
        self.module = FlaskPixPaymentModule(
            self.app, provider=MercadoPagoProvider(credentials), config=self.config
        )
        self.client = self.app.test_client()
        self.addCleanup(self.tmp.cleanup)

    def connect_seller(self, name="Dra. Teste", fee_percent=None):
        body = {"name": name}
        if fee_percent is not None:
            body["fee_percent"] = fee_percent
        created = self.client.post("/payments/pix/sellers", json=body, headers=AUTH)
        self.assertEqual(created.status_code, 201, created.get_json())
        state = created.get_json()["authorization_url"].split("state=")[1].split("&")[0]
        callback = self.client.get(f"/payments/pix/sellers/oauth/callback?code=abc&state={state}")
        self.assertEqual(callback.status_code, 200)
        return created.get_json()["id"]

    def charge(self, seller_id=None, amount=200.0, ref="REF-1", **extra):
        body = {"amount": amount, "description": "Consulta", "payer_cpf": VALID_CPF, "external_reference": ref, **extra}
        if seller_id:
            body["seller_id"] = seller_id
        return self.client.post("/payments/pix/", json=body, headers=AUTH)


class TestValidators(unittest.TestCase):
    def test_cpf(self):
        self.assertEqual(normalize_cpf("529.982.247-25"), "52998224725")
        for bad in ("111.111.111-11", "529.982.247-24", "123", "", None):
            with self.assertRaises(InvalidPaymentData):
                normalize_cpf(bad)

    def test_fee(self):
        self.assertEqual(compute_fee(200.00, 3.0), 6.0)
        self.assertEqual(compute_fee(150.50, 3.0), 4.52)  # 4,515 arredonda para cima
        self.assertEqual(compute_fee(0.10, 3.0), 0.01)  # nunca abaixo de 1 centavo
        self.assertEqual(compute_fee(100.0, 0), 0.0)
        with self.assertRaises(InvalidPaymentData):
            compute_fee(0.01, 50.0)  # taxa consumiria o valor inteiro
        with self.assertRaises(InvalidPaymentData):
            compute_fee(100.0, 100.0)

    def test_schema_and_utils(self):
        ok = CreatePixPaymentRequest(amount=100.5, description="x", payer_cpf=VALID_CPF)
        self.assertEqual(ok.payer_cpf, "52998224725")
        with self.assertRaises(ValueError):
            CreatePixPaymentRequest(amount=-1, description="x", payer_cpf=VALID_CPF)
        with self.assertRaises(ValueError):
            CreatePixPaymentRequest(amount=1, description="x", payer_cpf="000")
        self.assertTrue(validate_email("a@b.com"))
        self.assertEqual(format_currency(1000.0), "R$ 1.000,00")


class TestConfig(unittest.TestCase):
    def test_api_key_and_encryption_key_required(self):
        from payments.mercadopago_pix.core.exceptions import ConfigurationError

        provider = MercadoPagoProvider(MercadoPagoCredentials(webhook_secret="s"))
        with self.assertRaises(ConfigurationError):
            FlaskPixPaymentModule(Flask("a"), provider=provider, config=PixModuleConfig())
        with self.assertRaises(ConfigurationError):
            FlaskPixPaymentModule(Flask("b"), provider=provider, config=PixModuleConfig(api_key="k"))


class TestSellers(PixTestCase):
    def test_requires_api_key(self):
        self.assertEqual(self.client.get("/payments/pix/sellers").status_code, 401)
        self.assertEqual(self.client.get("/payments/pix/", headers={"X-API-Key": "errada"}).status_code, 401)
        self.assertEqual(self.charge().status_code, 201)

    def test_oauth_flow_and_encrypted_tokens(self):
        seller_id = self.connect_seller()

        info = self.client.get(f"/payments/pix/sellers/{seller_id}", headers=AUTH).get_json()
        self.assertTrue(info["connected"])
        self.assertEqual(info["mp_user_id"], "777")
        self.assertNotIn("access_token", info)
        self.assertEqual(info["effective_fee_percent"], 3.0)

        # No banco o token está cifrado, nunca em texto puro
        with self.app.app_context():
            row = db.session.get(PixSeller, seller_id)
            self.assertNotIn("seller-token", row.access_token_enc)
            self.assertIsNone(row.oauth_state)  # state de uso único

        oauth_call = next(c for c in self.fake.calls if c["url"].endswith("/oauth/token"))
        self.assertEqual(oauth_call["json"]["grant_type"], "authorization_code")
        self.assertEqual(oauth_call["json"]["code"], "abc")

    def test_state_is_single_use_and_invalid_state_rejected(self):
        created = self.client.post("/payments/pix/sellers", json={"name": "X"}, headers=AUTH).get_json()
        state = created["authorization_url"].split("state=")[1].split("&")[0]
        self.assertEqual(self.client.get(f"/payments/pix/sellers/oauth/callback?code=c&state={state}").status_code, 200)
        self.assertEqual(self.client.get(f"/payments/pix/sellers/oauth/callback?code=c&state={state}").status_code, 400)
        self.assertEqual(self.client.get("/payments/pix/sellers/oauth/callback?code=c&state=forjado").status_code, 400)

    def test_fee_configurable_per_seller(self):
        seller_id = self.connect_seller()
        patched = self.client.patch(f"/payments/pix/sellers/{seller_id}", json={"fee_percent": 5}, headers=AUTH)
        self.assertEqual(patched.get_json()["effective_fee_percent"], 5.0)

        reset = self.client.patch(f"/payments/pix/sellers/{seller_id}", json={"fee_percent": None}, headers=AUTH)
        self.assertEqual(reset.get_json()["effective_fee_percent"], 3.0)

        self.assertEqual(
            self.client.patch(f"/payments/pix/sellers/{seller_id}", json={"fee_percent": 80}, headers=AUTH).status_code, 400
        )
        self.assertEqual(len(self.client.get("/payments/pix/sellers", headers=AUTH).get_json()["items"]), 1)

    def test_external_id_lookup_and_uniqueness(self):
        created = self.client.post(
            "/payments/pix/sellers", json={"name": "Dr. Ext", "external_id": "42"}, headers=AUTH
        ).get_json()
        self.assertEqual(created["external_id"], "42")

        found = self.client.get("/payments/pix/sellers?external_id=42", headers=AUTH).get_json()["items"]
        self.assertEqual([s["id"] for s in found], [created["id"]])
        self.assertEqual(self.client.get("/payments/pix/sellers?external_id=99", headers=AUTH).get_json()["items"], [])

        dup = self.client.post("/payments/pix/sellers", json={"name": "Outro", "external_id": "42"}, headers=AUTH)
        self.assertEqual(dup.status_code, 409)
        self.assertEqual(dup.get_json()["code"], "SELLER_ALREADY_EXISTS")

    def test_charge_by_seller_external_id(self):
        created = self.client.post(
            "/payments/pix/sellers", json={"name": "Dr. Ext", "external_id": "7"}, headers=AUTH
        ).get_json()
        state = created["authorization_url"].split("state=")[1].split("&")[0]
        self.client.get(f"/payments/pix/sellers/oauth/callback?code=abc&state={state}")

        body = {"amount": 100.0, "description": "Consulta", "payer_cpf": VALID_CPF, "seller_external_id": "7"}
        ok = self.client.post("/payments/pix/", json={**body, "external_reference": "EXT-1"}, headers=AUTH)
        self.assertEqual(ok.status_code, 201, ok.get_json())
        self.assertEqual(ok.get_json()["seller_id"], created["id"])

        missing = self.client.post(
            "/payments/pix/", json={**body, "seller_external_id": "404", "external_reference": "EXT-2"}, headers=AUTH
        )
        self.assertEqual(missing.status_code, 404)

    def test_token_refreshed_when_close_to_expiry(self):
        seller_id = self.connect_seller()
        with self.app.app_context():
            row = db.session.get(PixSeller, seller_id)
            row.token_expires_at = datetime.now(timezone.utc) + timedelta(days=1)
            db.session.commit()

        self.assertEqual(self.charge(seller_id).status_code, 201)

        calls = self.fake.calls
        first_grant = next(c for c in calls if c["json"] and c["json"].get("grant_type") == "authorization_code")
        refresh = next(c for c in calls if c["json"] and c["json"].get("grant_type") == "refresh_token")
        # o refresh usa o refresh_token recebido na conexão (o token de acesso não é reaproveitado)
        self.assertTrue(refresh["json"]["refresh_token"].startswith("seller-refresh-"))
        self.assertGreater(calls.index(refresh), calls.index(first_grant))

        # e a cobrança sai com o token NOVO, devolvido pela renovação
        payment_call = next(c for c in calls if c["url"].endswith("/payments") and c["method"] == "POST")
        self.assertGreater(calls.index(payment_call), calls.index(refresh))
        refreshed_token = f"seller-token-{calls.index(refresh) + 1}"
        self.assertEqual(payment_call["headers"]["Authorization"], f"Bearer {refreshed_token}")


class TestCharges(PixTestCase):
    def payment_call(self):
        return [c for c in self.fake.calls if c["url"].endswith("/payments") and c["method"] == "POST"][-1]

    def test_split_goes_to_seller_with_fee_and_idempotency(self):
        seller_id = self.connect_seller(fee_percent=5)
        response = self.charge(seller_id, amount=200.0)
        self.assertEqual(response.status_code, 201, response.get_json())
        body = response.get_json()

        self.assertEqual(body["fee_percent"], 5.0)
        self.assertEqual(body["fee_amount"], 10.0)
        self.assertEqual(body["seller_id"], seller_id)
        self.assertEqual(body["copy_paste_code"], "000201PIXCOPIAECOLA")
        self.assertIsNotNone(body["expires_at"])

        call = self.payment_call()
        self.assertEqual(call["json"]["application_fee"], 10.0)
        self.assertEqual(call["json"]["payer"]["identification"], {"type": "CPF", "number": "52998224725"})
        self.assertEqual(call["json"]["payer"]["email"], "paciente@totem.local")
        self.assertIn("date_of_expiration", call["json"])
        self.assertIn("X-Idempotency-Key", call["headers"])
        self.assertIn("seller-token", call["headers"]["Authorization"])

    def test_default_fee_applies_when_seller_has_none(self):
        seller_id = self.connect_seller()
        self.assertEqual(self.charge(seller_id, amount=100.0).get_json()["fee_amount"], 3.0)

    def test_platform_account_has_no_fee(self):
        response = self.charge(None)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["fee_amount"], 0.0)
        call = self.payment_call()
        self.assertNotIn("application_fee", call["json"])
        self.assertIn("platform-token", call["headers"]["Authorization"])

    def test_retry_with_same_reference_returns_same_charge(self):
        seller_id = self.connect_seller()
        first = self.charge(seller_id, ref="RETRY").get_json()
        calls_before = len(self.fake.calls)
        second = self.charge(seller_id, ref="RETRY").get_json()
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(self.fake.calls), calls_before)  # nem chamou o Mercado Pago de novo

        different = self.charge(seller_id, ref="RETRY", amount=999.0)
        self.assertEqual(different.status_code, 400)

    def test_lookup_by_external_reference(self):
        created = self.charge(None, ref="LOOKUP-1").get_json()
        found = self.client.get("/payments/pix/?external_reference=LOOKUP-1", headers=AUTH).get_json()
        self.assertEqual([i["id"] for i in found["items"]], [created["id"]])
        empty = self.client.get("/payments/pix/?external_reference=NAO-EXISTE", headers=AUTH).get_json()
        self.assertEqual(empty["items"], [])

    def test_invalid_inputs(self):
        self.assertEqual(self.client.post("/payments/pix/", json={}, headers=AUTH).status_code, 400)
        bad_cpf = self.client.post(
            "/payments/pix/", json={"amount": 10, "description": "x", "payer_cpf": "111.111.111-11"}, headers=AUTH
        )
        self.assertEqual(bad_cpf.status_code, 400)
        self.assertEqual(self.charge("nao-existe").status_code, 404)

    def test_seller_not_connected_or_inactive_cannot_be_charged(self):
        pending = self.client.post("/payments/pix/sellers", json={"name": "Sem conta"}, headers=AUTH).get_json()
        self.assertEqual(self.charge(pending["id"]).status_code, 400)

        seller_id = self.connect_seller()
        self.client.patch(f"/payments/pix/sellers/{seller_id}", json={"active": False}, headers=AUTH)
        self.assertEqual(self.charge(seller_id, ref="INATIVO").status_code, 400)


class TestWebhook(PixTestCase):
    def notify(self, data_id, headers=None, action="payment.updated", type_="payment"):
        return self.client.post(
            f"/payments/pix/webhook?data.id={data_id}&type={type_}",
            json={"action": action, "type": type_, "data": {"id": str(data_id)}},
            headers=headers if headers is not None else sign(WEBHOOK_SECRET, data_id),
        )

    def test_approved_via_webhook_uses_seller_token_and_api_status(self):
        seller_id = self.connect_seller()
        created = self.charge(seller_id).get_json()
        provider_id = created["payment_id"]

        self.fake.payment_status = "approved"
        response = self.notify(provider_id)
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["status"], "approved")

        get_call = [c for c in self.fake.calls if c["method"] == "GET"][-1]
        self.assertIn("seller-token", get_call["headers"]["Authorization"])

        shown = self.client.get(f"/payments/pix/{created['id']}", headers=AUTH).get_json()
        self.assertEqual(shown["status"], "approved")
        self.assertEqual(shown["custom_metadata"]["status_detail"], "x")

    def test_manual_refund_uses_seller_token_and_marks_refunded(self):
        seller_id = self.connect_seller()
        created = self.charge(seller_id).get_json()
        refused = self.client.post(f"/payments/pix/{created['id']}/refund", headers=AUTH)
        self.assertEqual(refused.status_code, 400)  # ainda não foi paga

        self.fake.payment_status = "approved"
        self.notify(created["payment_id"])
        done = self.client.post(f"/payments/pix/{created['id']}/refund", headers=AUTH)
        self.assertEqual(done.status_code, 200, done.get_json())
        self.assertEqual(done.get_json()["status"], "refunded")
        self.assertEqual(done.get_json()["custom_metadata"]["refund_id"], "555")

        call = [c for c in self.fake.calls if c["url"].endswith("/refunds")][-1]
        self.assertIn("seller-token", call["headers"]["Authorization"])
        self.assertIn("X-Idempotency-Key", call["headers"])
        again = self.client.post(f"/payments/pix/{created['id']}/refund", headers=AUTH)
        self.assertEqual(again.status_code, 200)
        self.assertEqual(len([c for c in self.fake.calls if c["url"].endswith("/refunds")]), 1)

    def test_auto_refund_only_for_flagged_charges(self):
        seller_id = self.connect_seller()
        normal = self.charge(seller_id, ref="NORMAL").get_json()
        test = self.charge(seller_id, ref="TESTE", metadata={"auto_refund": True}).get_json()

        self.fake.payment_status = "approved"
        self.assertEqual(self.notify(normal["payment_id"]).get_json()["status"], "approved")
        self.assertEqual(self.notify(test["payment_id"]).get_json()["status"], "refunded")
        refunds = [c for c in self.fake.calls if c["url"].endswith("/refunds")]
        self.assertEqual(len(refunds), 1)
        self.assertTrue(refunds[0]["url"].split("/")[-2] == str(test["payment_id"]))

    def test_disconnect_forgets_tokens_and_blocks_charges(self):
        seller_id = self.connect_seller()
        shown = self.client.post(f"/payments/pix/sellers/{seller_id}/disconnect", headers=AUTH)
        self.assertEqual(shown.status_code, 200)
        self.assertFalse(shown.get_json()["connected"])
        self.assertFalse(shown.get_json()["active"])
        self.assertEqual(self.charge(seller_id, ref="X").status_code, 400)

        link = self.client.post(f"/payments/pix/sellers/{seller_id}/authorize", headers=AUTH)
        state = link.get_json()["authorization_url"].split("state=")[1].split("&")[0]
        self.assertEqual(self.client.get(f"/payments/pix/sellers/oauth/callback?code=abc&state={state}").status_code, 200)
        self.assertTrue(self.client.get(f"/payments/pix/sellers/{seller_id}", headers=AUTH).get_json()["connected"])

    def test_rejects_bad_or_missing_signature(self):
        created = self.charge().get_json()
        pid = created["payment_id"]
        self.assertEqual(self.notify(pid, headers={}).status_code, 401)
        self.assertEqual(self.notify(pid, headers=sign("segredo-errado", pid)).status_code, 401)
        # assinatura válida para outro id não vale para este
        self.assertEqual(self.notify(pid, headers=sign(WEBHOOK_SECRET, "999")).status_code, 401)
        self.assertEqual(self.client.get(f"/payments/pix/{created['id']}", headers=AUTH).get_json()["status"], "pending")

    def test_body_status_is_never_trusted(self):
        created = self.charge().get_json()
        pid = created["payment_id"]
        forged = self.client.post(
            f"/payments/pix/webhook?data.id={pid}",
            json={"action": "payment.updated", "type": "payment", "data": {"id": pid, "status": "approved"}},
            headers=sign(WEBHOOK_SECRET, pid),
        )
        self.assertEqual(forged.get_json()["status"], "pending")  # quem manda é a API do Mercado Pago

    def test_late_pending_does_not_revert_approved(self):
        created = self.charge().get_json()
        pid = created["payment_id"]
        self.fake.payment_status = "approved"
        self.notify(pid)
        self.fake.payment_status = "pending"
        self.assertEqual(self.notify(pid).get_json()["status"], "approved")

    def test_unknown_payment_and_other_topics(self):
        # "updated" de cobrança desconhecida: 404 para o Mercado Pago tentar de novo
        self.assertEqual(self.notify(424242).status_code, 404)
        # "created" que chegou antes de gravarmos: confirma sem erro
        self.assertEqual(self.notify(424242, action="payment.created").status_code, 200)
        # outros tipos são ignorados com 200 (evita retentativas inúteis)
        ignored = self.notify(1, type_="merchant_order", headers=sign(WEBHOOK_SECRET, 1))
        self.assertEqual(ignored.status_code, 200)
        self.assertTrue(ignored.get_json()["ignored"])


if __name__ == "__main__":
    unittest.main()
