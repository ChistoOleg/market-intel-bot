from __future__ import annotations

import functools

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from app.logging_conf import get_logger

logger = get_logger(__name__)


def get_services(context: ContextTypes.DEFAULT_TYPE):
    return context.bot_data["services"]


def is_authorised(services, user_id: int) -> bool:
    return user_id in services.settings.authorised_ids


async def reply_html(update: Update, text: str) -> None:
    message = update.effective_message
    if message is not None:
        await message.reply_text(
            text,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )


def require_auth(func):
    @functools.wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        services = get_services(context)
        user = update.effective_user
        if user is None or not is_authorised(services, user.id):
            message = update.effective_message
            if message is not None:
                await message.reply_text(
                    "This is a private instance and isn't open for general use."
                )
            logger.info("unauthorised_access", extra={"user_id": getattr(user, "id", None)})
            return None
        await services.users.register(user.id)
        return await func(update, context)

    return wrapper
