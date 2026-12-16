"""Validações e cálculos monetários independentes de framework."""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

from .exceptions import InvalidPaymentData

_CENT = Decimal("0.01")


def normalize_cpf(value: str | None) -> str:
    """Remove máscara e valida os dígitos verificadores. Retorna só os 11 dígitos."""
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) != 11 or digits == digits[0] * 11:
        raise InvalidPaymentData("CPF do pagador inválido")

    for n in (9, 10):
        total = sum(int(digits[i]) * (n + 1 - i) for i in range(n))
        check = (total * 10) % 11 % 10
        if check != int(digits[n]):
            raise InvalidPaymentData("CPF do pagador inválido")

    return digits


def to_money(value: float | str | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


def compute_fee(amount: float, fee_percent: float) -> float:
    """Taxa da plataforma em reais, arredondada para centavos.

    Com percentual > 0 a taxa nunca é menor que R$ 0,01 e nunca consome o valor inteiro.
    """
    if fee_percent < 0 or fee_percent >= 100:
        raise InvalidPaymentData("Percentual da taxa deve estar entre 0 e 100")
    if fee_percent == 0:
        return 0.0

    total = to_money(amount)
    fee = (total * Decimal(str(fee_percent)) / Decimal(100)).quantize(_CENT, rounding=ROUND_HALF_UP)
    fee = max(fee, _CENT)
    if fee >= total:
        raise InvalidPaymentData("Taxa da plataforma não pode ser maior ou igual ao valor da cobrança")
    return float(fee)
