from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable, Optional

from app.analysis.llm import LLMEngine
from app.config import Settings
from app.providers.base import MarketDataProvider, NewsProvider
from app.storage.repositories import (
    AlertsRepo,
    SentAlertsRepo,
    SnapshotRepo,
    UsersRepo,
    WhitelistRepo,
)


@dataclass
class Services:
    settings: Settings
    users: UsersRepo
    whitelist: WhitelistRepo
    alerts: AlertsRepo
    sent_alerts: SentAlertsRepo
    snapshots: SnapshotRepo
    market: MarketDataProvider
    news_providers: list[NewsProvider]
    llm: LLMEngine
    digest_now: Optional[Callable[[int], Awaitable[None]]] = None
