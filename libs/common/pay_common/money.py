"""Money helpers.

All monetary amounts in this API are integers in *minor* currency units
(e.g. cents), as stated repeatedly in the specs. These helpers exist mostly to
make that convention explicit and greppable at call sites.
"""
from __future__ import annotations

SUPPORTED_CURRENCIES = {"USD", "EUR", "GBP", "CAD", "AUD"}


def is_valid_amount(amount: int) -> bool:
    """Amounts must be positive integers in minor units."""
    return isinstance(amount, int) and not isinstance(amount, bool) and amount > 0


def is_valid_currency(currency: str) -> bool:
    return isinstance(currency, str) and currency.upper() in SUPPORTED_CURRENCIES
