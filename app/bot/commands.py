from __future__ import annotations

from telegram import Update
from telegram.ext import CommandHandler, ContextTypes

from app.bot.auth import get_services, reply_html, require_auth
from app.formatters.telegram import escape_html
from app.storage.repositories import Alert, normalize_ticker

HELP_BODY = (
    "<b>Commands</b>\n"
    "/add &lt;TICKER&gt; — track a symbol (e.g. /add AAPL, /add VOD.L, /add BTC-USD)\n"
    "/remove &lt;TICKER&gt; — stop tracking a symbol\n"
    "/list — show your tracked symbols\n"
    "/digest — send the latest market digest now\n"
    "/alert &lt;TICKER&gt; &gt; &lt;PRICE&gt; — alert when price crosses a level (use &lt; for below)\n"
    "/alert &lt;TICKER&gt; +5% — alert on a daily move (use -5% for down); add 'repeat' to re-arm\n"
    "/alerts — list your active alerts\n"
    "/alert_remove &lt;ID&gt; — delete an alert\n"
    "/donate — support development\n"
    "/help — show this message"
)

WELCOME = (
    "<b>Market Intelligence Bot</b>\n"
    "You're registered. I broadcast a market digest on a schedule and push instant, "
    "analysed alerts for the tickers you track.\n\n" + HELP_BODY
)


def _describe_alert(alert: Alert) -> str:
    if alert.kind == "pct":
        direction = "up" if alert.operator == "+" else "down"
        condition = f"{direction} {alert.value:g}% on the day"
    else:
        relation = "above" if alert.operator == ">" else "below"
        condition = f"{relation} {alert.value:g}"
    tag = " [repeat]" if alert.repeat else ""
    return f"#{alert.id} {escape_html(alert.ticker)} {escape_html(condition)}{tag}"


def _parse_alert_args(args: list[str]):
    if not args:
        return None
    tokens = list(args)
    repeat = False
    if tokens and tokens[-1].lower() == "repeat":
        repeat = True
        tokens = tokens[:-1]
    if len(tokens) < 2:
        return None
    ticker = normalize_ticker(tokens[0])
    rest = "".join(tokens[1:]).replace(" ", "")
    if not rest:
        return None
    if rest.endswith("%"):
        body = rest[:-1]
        sign = "+"
        if body and body[0] in "+-":
            sign = body[0]
            body = body[1:]
        try:
            value = float(body)
        except ValueError:
            return None
        if value <= 0:
            return None
        return ticker, "pct", sign, value, repeat
    if rest[0] in "<>":
        operator = rest[0]
        try:
            value = float(rest[1:])
        except ValueError:
            return None
        if value <= 0:
            return None
        return ticker, "price", operator, value, repeat
    return None


@require_auth
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await reply_html(update, WELCOME)


@require_auth
async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await reply_html(update, HELP_BODY)


@require_auth
async def add_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    if not context.args:
        await reply_html(update, "Usage: /add &lt;TICKER&gt; — e.g. /add AAPL")
        return
    ticker = normalize_ticker(context.args[0])
    user_id = update.effective_user.id
    if await services.whitelist.count_for(user_id) >= services.settings.max_tracked_symbols:
        await reply_html(
            update,
            f"Your watchlist is full ({services.settings.max_tracked_symbols}). "
            "Remove a symbol first with /remove.",
        )
        return
    quotes = await services.market.get_quotes([ticker])
    if ticker not in quotes:
        await reply_html(
            update,
            f"Couldn't resolve <b>{escape_html(ticker)}</b> on Yahoo. "
            "Check the symbol (e.g. AAPL, VOD.L, BTC-USD).",
        )
        return
    added = await services.whitelist.add(user_id, ticker)
    if added:
        await reply_html(update, f"Added <b>{escape_html(ticker)}</b> to your watchlist.")
    else:
        await reply_html(update, f"<b>{escape_html(ticker)}</b> is already on your watchlist.")


@require_auth
async def remove_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    if not context.args:
        await reply_html(update, "Usage: /remove &lt;TICKER&gt;")
        return
    ticker = normalize_ticker(context.args[0])
    removed = await services.whitelist.remove(update.effective_user.id, ticker)
    if removed:
        await reply_html(update, f"Removed <b>{escape_html(ticker)}</b> from your watchlist.")
    else:
        await reply_html(update, f"<b>{escape_html(ticker)}</b> isn't on your watchlist.")


@require_auth
async def list_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    tickers = await services.whitelist.list_for(update.effective_user.id)
    if not tickers:
        await reply_html(update, "Your watchlist is empty. Add one with /add &lt;TICKER&gt;.")
        return
    body = "\n".join(escape_html(t) for t in tickers)
    await reply_html(update, f"<b>Your watchlist</b>\n{body}")


@require_auth
async def digest_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    if services.digest_now is None:
        await reply_html(update, "The digest isn't available right now.")
        return
    await reply_html(update, "Building your digest…")
    await services.digest_now(update.effective_user.id)


@require_auth
async def alert_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    parsed = _parse_alert_args(context.args)
    if parsed is None:
        await reply_html(
            update,
            "Usage:\n/alert &lt;TICKER&gt; &gt; &lt;PRICE&gt;\n"
            "/alert &lt;TICKER&gt; &lt; &lt;PRICE&gt;\n"
            "/alert &lt;TICKER&gt; +5%   (or -5%)\n"
            "Add 'repeat' to keep the alert active after it fires.",
        )
        return
    ticker, kind, operator, value, repeat = parsed
    quotes = await services.market.get_quotes([ticker])
    if ticker not in quotes:
        await reply_html(
            update,
            f"Couldn't resolve <b>{escape_html(ticker)}</b> on Yahoo. Check the symbol.",
        )
        return
    alert_id = await services.alerts.add(
        update.effective_user.id, ticker, kind, operator, value, repeat
    )
    alert = Alert(
        id=alert_id,
        user_id=update.effective_user.id,
        ticker=ticker,
        kind=kind,
        operator=operator,
        value=value,
        repeat=repeat,
        cooldown_until=None,
        active=True,
        created_at="",
    )
    await reply_html(update, f"Alert set: {_describe_alert(alert)}")


@require_auth
async def alerts_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    alerts = await services.alerts.list_for(update.effective_user.id)
    if not alerts:
        await reply_html(update, "You have no alerts. Create one with /alert.")
        return
    body = "\n".join(_describe_alert(a) for a in alerts)
    await reply_html(update, f"<b>Your alerts</b>\n{body}")


@require_auth
async def alert_remove_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    services = get_services(context)
    if not context.args or not context.args[0].lstrip("#").isdigit():
        await reply_html(update, "Usage: /alert_remove &lt;ID&gt;  (see /alerts)")
        return
    alert_id = int(context.args[0].lstrip("#"))
    removed = await services.alerts.remove(alert_id, update.effective_user.id)
    if removed:
        await reply_html(update, f"Removed alert #{alert_id}.")
    else:
        await reply_html(update, f"No alert #{alert_id} found on your account.")


def command_handlers() -> list:
    return [
        CommandHandler("start", start_cmd),
        CommandHandler("help", help_cmd),
        CommandHandler("add", add_cmd),
        CommandHandler("remove", remove_cmd),
        CommandHandler("list", list_cmd),
        CommandHandler("digest", digest_cmd),
        CommandHandler("alert", alert_cmd),
        CommandHandler("alerts", alerts_cmd),
        CommandHandler("alert_remove", alert_remove_cmd),
    ]
