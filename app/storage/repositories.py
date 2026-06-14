from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.storage.db import Database


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_ticker(ticker: str) -> str:
    return ticker.strip().upper()


@dataclass
class Alert:
    id: int
    user_id: int
    ticker: str
    kind: str
    operator: str
    value: float
    repeat: bool
    cooldown_until: str | None
    active: bool
    created_at: str


class UsersRepo:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def register(self, user_id: int) -> None:
        await self._db.execute(
            "INSERT OR IGNORE INTO users (user_id, created_at, is_active) VALUES (?, ?, 1)",
            (user_id, utcnow_iso()),
        )

    async def exists(self, user_id: int) -> bool:
        row = await self._db.fetchone("SELECT 1 FROM users WHERE user_id = ?", (user_id,))
        return row is not None

    async def set_active(self, user_id: int, active: bool) -> None:
        await self._db.execute(
            "UPDATE users SET is_active = ? WHERE user_id = ?",
            (1 if active else 0, user_id),
        )

    async def active_ids(self) -> list[int]:
        rows = await self._db.fetchall("SELECT user_id FROM users WHERE is_active = 1")
        return [int(r["user_id"]) for r in rows]

    async def all_ids(self) -> list[int]:
        rows = await self._db.fetchall("SELECT user_id FROM users")
        return [int(r["user_id"]) for r in rows]


class WhitelistRepo:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def add(self, user_id: int, ticker: str) -> bool:
        ticker = normalize_ticker(ticker)
        existing = await self._db.fetchone(
            "SELECT 1 FROM whitelist WHERE user_id = ? AND ticker = ?",
            (user_id, ticker),
        )
        if existing is not None:
            return False
        await self._db.execute(
            "INSERT INTO whitelist (user_id, ticker, added_at) VALUES (?, ?, ?)",
            (user_id, ticker, utcnow_iso()),
        )
        return True

    async def remove(self, user_id: int, ticker: str) -> bool:
        ticker = normalize_ticker(ticker)
        existing = await self._db.fetchone(
            "SELECT 1 FROM whitelist WHERE user_id = ? AND ticker = ?",
            (user_id, ticker),
        )
        if existing is None:
            return False
        await self._db.execute(
            "DELETE FROM whitelist WHERE user_id = ? AND ticker = ?",
            (user_id, ticker),
        )
        return True

    async def list_for(self, user_id: int) -> list[str]:
        rows = await self._db.fetchall(
            "SELECT ticker FROM whitelist WHERE user_id = ? ORDER BY ticker",
            (user_id,),
        )
        return [str(r["ticker"]) for r in rows]

    async def count_for(self, user_id: int) -> int:
        row = await self._db.fetchone(
            "SELECT COUNT(*) AS n FROM whitelist WHERE user_id = ?",
            (user_id,),
        )
        return int(row["n"]) if row else 0

    async def union_active(self) -> set[str]:
        rows = await self._db.fetchall(
            "SELECT DISTINCT w.ticker FROM whitelist w "
            "JOIN users u ON u.user_id = w.user_id WHERE u.is_active = 1"
        )
        return {str(r["ticker"]) for r in rows}

    async def holders_of(self, ticker: str) -> list[int]:
        ticker = normalize_ticker(ticker)
        rows = await self._db.fetchall(
            "SELECT w.user_id FROM whitelist w "
            "JOIN users u ON u.user_id = w.user_id "
            "WHERE u.is_active = 1 AND w.ticker = ?",
            (ticker,),
        )
        return [int(r["user_id"]) for r in rows]


class SentAlertsRepo:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def was_sent(self, user_id: int, ticker: str, article_id: str) -> bool:
        row = await self._db.fetchone(
            "SELECT 1 FROM sent_alerts WHERE user_id = ? AND ticker = ? AND article_id = ?",
            (user_id, normalize_ticker(ticker), article_id),
        )
        return row is not None

    async def mark_sent(self, user_id: int, ticker: str, article_id: str) -> None:
        await self._db.execute(
            "INSERT OR IGNORE INTO sent_alerts (user_id, ticker, article_id, sent_at) "
            "VALUES (?, ?, ?, ?)",
            (user_id, normalize_ticker(ticker), article_id, utcnow_iso()),
        )

    async def prune(self, older_than_days: int) -> None:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=older_than_days)).isoformat()
        await self._db.execute("DELETE FROM sent_alerts WHERE sent_at < ?", (cutoff,))


class SnapshotRepo:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def get(self, symbol: str) -> float | None:
        row = await self._db.fetchone(
            "SELECT price FROM market_snapshots WHERE symbol = ?",
            (symbol,),
        )
        return float(row["price"]) if row else None

    async def get_all(self) -> dict[str, float]:
        rows = await self._db.fetchall("SELECT symbol, price FROM market_snapshots")
        return {str(r["symbol"]): float(r["price"]) for r in rows}

    async def upsert_many(self, prices: dict[str, float]) -> None:
        if not prices:
            return
        now = utcnow_iso()
        seq = [(symbol, float(price), now) for symbol, price in prices.items()]
        await self._db.executemany(
            "INSERT INTO market_snapshots (symbol, price, captured_at) VALUES (?, ?, ?) "
            "ON CONFLICT(symbol) DO UPDATE SET price = excluded.price, "
            "captured_at = excluded.captured_at",
            seq,
        )


class AlertsRepo:
    def __init__(self, db: Database) -> None:
        self._db = db

    @staticmethod
    def _row_to_alert(row) -> Alert:
        return Alert(
            id=int(row["id"]),
            user_id=int(row["user_id"]),
            ticker=str(row["ticker"]),
            kind=str(row["kind"]),
            operator=str(row["operator"]),
            value=float(row["value"]),
            repeat=bool(row["repeat"]),
            cooldown_until=row["cooldown_until"],
            active=bool(row["active"]),
            created_at=str(row["created_at"]),
        )

    async def add(
        self,
        user_id: int,
        ticker: str,
        kind: str,
        operator: str,
        value: float,
        repeat: bool = False,
    ) -> int:
        return await self._db.execute_insert(
            "INSERT INTO price_alerts "
            "(user_id, ticker, kind, operator, value, repeat, active, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
            (
                user_id,
                normalize_ticker(ticker),
                kind,
                operator,
                float(value),
                1 if repeat else 0,
                utcnow_iso(),
            ),
        )

    async def remove(self, alert_id: int, user_id: int) -> bool:
        existing = await self._db.fetchone(
            "SELECT 1 FROM price_alerts WHERE id = ? AND user_id = ?",
            (alert_id, user_id),
        )
        if existing is None:
            return False
        await self._db.execute(
            "DELETE FROM price_alerts WHERE id = ? AND user_id = ?",
            (alert_id, user_id),
        )
        return True

    async def list_for(self, user_id: int) -> list[Alert]:
        rows = await self._db.fetchall(
            "SELECT * FROM price_alerts WHERE user_id = ? ORDER BY id",
            (user_id,),
        )
        return [self._row_to_alert(r) for r in rows]

    async def active(self) -> list[Alert]:
        rows = await self._db.fetchall(
            "SELECT * FROM price_alerts WHERE active = 1 ORDER BY id"
        )
        return [self._row_to_alert(r) for r in rows]

    async def active_tickers(self) -> set[str]:
        rows = await self._db.fetchall(
            "SELECT DISTINCT ticker FROM price_alerts WHERE active = 1"
        )
        return {str(r["ticker"]) for r in rows}

    async def deactivate(self, alert_id: int) -> None:
        await self._db.execute(
            "UPDATE price_alerts SET active = 0 WHERE id = ?",
            (alert_id,),
        )

    async def set_cooldown(self, alert_id: int, until_iso: str) -> None:
        await self._db.execute(
            "UPDATE price_alerts SET cooldown_until = ? WHERE id = ?",
            (until_iso, alert_id),
        )
