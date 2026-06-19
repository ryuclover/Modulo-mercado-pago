"""Helper functions for loading config dynamically."""

import os


def get_mercado_pago_token():
    """Get fresh Mercado Pago access token from environment."""
    return os.getenv("MERCADO_PAGO_ACCESS_TOKEN", "")


def get_mercado_pago_webhook_secret():
    """Get fresh webhook secret from environment."""
    return os.getenv("MERCADO_PAGO_WEBHOOK_SECRET", "")
