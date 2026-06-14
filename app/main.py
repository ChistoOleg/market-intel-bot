from __future__ import annotations

from telegram import BotCommand, Update
from telegram.ext import AIORateLimiter, Application

from app.analysis.llm import LLMEngine
from app.bot import Services
from app.bot.commands import command_handlers
from app.bot.donate import donate_handlers
from app.config import Settings, get_settings
from app.jobs import setup_jobs
from app.logging_conf import configure_logging, get_logger
from app.providers.news_finnhub import FinnhubNewsProvider
from app.providers.news_yahoo import NewsYahooProvider
from app.providers.market_yahoo import MarketYahooProvider
from app.storage.db import Database
from app.storage.repositories import (
    AlertsRepo,
    SentAlertsRepo,
    SnapshotRepo,
    UsersRepo,
    WhitelistRepo,
)

logger = get_logger(__name__)

BOT_COMMANDS = [
    BotCommand("start", "Register and show help"),
    BotCommand("help", "Show available commands"),
    BotCommand("add", "Track a ticker"),
    BotCommand("remove", "Stop tracking a ticker"),
    BotCommand("list", "Show your watchlist"),
    BotCommand("digest", "Send the latest digest now"),
    BotCommand("alert", "Set a price or % alert"),
    BotCommand("alerts", "List your alerts"),
    BotCommand("alert_remove", "Delete an alert"),
    BotCommand("donate", "Support development"),
]


def build_application(settings: Settings) -> Application:
    database = Database(settings.database_path)

    services = Services(
        settings=settings,
        users=UsersRepo(database),
        whitelist=WhitelistRepo(database),
        alerts=AlertsRepo(database),
        sent_alerts=SentAlertsRepo(database),
        snapshots=SnapshotRepo(database),
        market=MarketYahooProvider(retries=settings.http_max_retries),
        news_providers=[NewsYahooProvider(retries=settings.http_max_retries)],
        llm=LLMEngine(
            settings.anthropic_api_key,
            digest_model=settings.digest_model,
            classify_model=settings.classify_model,
            retries=settings.http_max_retries,
        ),
    )

    finnhub = FinnhubNewsProvider(
        settings.finnhub_api_key,
        timeout=settings.http_timeout_seconds,
        retries=settings.http_max_retries,
    )
    if finnhub.available:
        services.news_providers.append(finnhub)

    async def post_init(application: Application) -> None:
        await database.connect()
        await database.initialize()
        await services.users.register(settings.owner_telegram_id)
        for extra_id in settings.allowed_ids:
            await services.users.register(extra_id)
        await application.bot.set_my_commands(BOT_COMMANDS)
        logger.info(
            "bot_started",
            extra={
                "owner": settings.owner_telegram_id,
                "allowlisted": len(settings.allowed_ids),
                "news_providers": [p.name for p in services.news_providers],
            },
        )

    async def post_shutdown(application: Application) -> None:
        await services.llm.aclose()
        if finnhub.available:
            await finnhub.aclose()
        await database.close()
        logger.info("bot_stopped")

    application = (
        Application.builder()
        .token(settings.telegram_bot_token)
        .rate_limiter(AIORateLimiter())
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    application.bot_data["services"] = services
    for handler in command_handlers() + donate_handlers():
        application.add_handler(handler)
    setup_jobs(application, services)
    return application


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    application = build_application(settings)
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
