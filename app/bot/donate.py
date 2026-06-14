from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice, Update
from telegram.constants import ParseMode
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    PreCheckoutQueryHandler,
    filters,
)

from app.bot.auth import get_services, is_authorised, require_auth
from app.formatters.telegram import escape_html
from app.logging_conf import get_logger

logger = get_logger(__name__)

DONATE_PAYLOAD = "donate-stars"


@require_auth
async def donate_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    settings = services.settings
    rows: list[list[InlineKeyboardButton]] = []
    if settings.donate_url:
        rows.append([InlineKeyboardButton("Open donation link", url=settings.donate_url)])
    star_buttons = [
        InlineKeyboardButton(f"{amount} ⭐", callback_data=f"donate:{amount}")
        for amount in settings.donate_star_amount_list
    ]
    for index in range(0, len(star_buttons), 3):
        rows.append(star_buttons[index : index + 3])
    markup = InlineKeyboardMarkup(rows) if rows else None
    message = update.effective_message
    if message is not None:
        await message.reply_text(
            escape_html(settings.donate_text),
            parse_mode=ParseMode.HTML,
            reply_markup=markup,
            disable_web_page_preview=True,
        )


async def donate_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None:
        return
    await query.answer()
    services = get_services(context)
    user = update.effective_user
    if user is None or not is_authorised(services, user.id):
        return
    data = query.data or ""
    try:
        amount = int(data.split(":", 1)[1])
    except (IndexError, ValueError):
        return
    if amount <= 0 or query.message is None:
        return
    await context.bot.send_invoice(
        chat_id=query.message.chat_id,
        title="Support the bot",
        description=f"Donate {amount} Telegram Stars to support development.",
        payload=DONATE_PAYLOAD,
        currency="XTR",
        prices=[LabeledPrice(label=f"{amount} Stars", amount=amount)],
        provider_token="",
    )


async def precheckout_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.pre_checkout_query
    if query is None:
        return
    if query.invoice_payload == DONATE_PAYLOAD:
        await query.answer(ok=True)
    else:
        await query.answer(ok=False, error_message="This payment can't be processed.")


async def successful_payment_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None:
        return
    payment = message.successful_payment
    if payment is not None:
        logger.info(
            "donation_received",
            extra={
                "amount": payment.total_amount,
                "currency": payment.currency,
                "user_id": getattr(update.effective_user, "id", None),
            },
        )
    await message.reply_text("Thank you for your support! 🙏")


def donate_handlers() -> list:
    return [
        CommandHandler("donate", donate_cmd),
        CallbackQueryHandler(donate_callback, pattern=r"^donate:"),
        PreCheckoutQueryHandler(precheckout_callback),
        MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment_callback),
    ]
