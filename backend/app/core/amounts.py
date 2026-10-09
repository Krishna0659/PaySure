"""Exact INR boundary conversion. All accounting operations use integer paise."""
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal
from pydantic import BeforeValidator

MAX_PAISE = 100_000_000  # INR 10 lakh; raising this requires a risk-policy decision.


def paise(value, *, zero=False):
    if isinstance(value, bool):
        raise ValueError("Boolean is not an amount")
    try:
        amount = Decimal(str(value))
        scaled = amount * 100
        if not amount.is_finite() or scaled != scaled.to_integral_value():
            raise ValueError("Amount must be finite with at most two decimal places")
        result = int(scaled)
    except (InvalidOperation, TypeError, OverflowError) as exc:
        raise ValueError("Invalid exact INR amount") from exc
    if result < (0 if zero else 1) or result > MAX_PAISE:
        raise ValueError("Amount outside permitted INR range")
    return result


def rupees(value: int):
    return Decimal(value) / 100


def exact_amount(value):
    return rupees(paise(value))

Amount = Annotated[Decimal, BeforeValidator(exact_amount)]
INR = Literal["INR"]
