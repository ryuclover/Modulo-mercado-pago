"""Entrada de produção/teste do serviço Pix (gunicorn wsgi:app).

Configuração por variáveis de ambiente (ver .env.example). O banco fica em PIX_DATABASE_URL.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(os.getenv("PIX_ENV_FILE") or Path(__file__).parent / ".env")

from flask import Flask, jsonify  # noqa: E402

from payments.mercadopago_pix import PixPaymentModule  # noqa: E402

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ["PIX_DATABASE_URL"]
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

PixPaymentModule(app)


@app.get("/health")
def health():
    return jsonify({"status": "ok"})
