from __future__ import annotations

from datetime import datetime


def is_market_window(now_local: datetime, open_hour: int, close_hour: int) -> bool:
    if now_local.weekday() >= 5:
        return False
    return open_hour <= now_local.hour < close_hour


def is_crypto_symbol(symbol: str) -> bool:
    upper = symbol.upper()
    return any(
        upper.endswith(suffix)
        for suffix in ("-USD", "-USDT", "-USDC", "-EUR", "-GBP", "-BTC")
    )
