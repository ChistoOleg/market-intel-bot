# Market Intelligence Bot

[![CI](https://github.com/ChistoOleg/market-intel-bot/actions/workflows/ci.yml/badge.svg)](https://github.com/ChistoOleg/market-intel-bot/actions/workflows/ci.yml)

A self-hosted Telegram bot that sends a scheduled cross-asset market digest, plus
analysed news and price alerts for the tickers you track. Each instance serves one
owner, and optionally an allowlist of other users, using the owner's own API keys.

> Everything it produces is information and analysis, not personalised investment advice.

## Demo

Each per-ticker news alert comes with an LLM read of the article: sentiment, impact, why
it matters and what to watch. The same pipeline handles bullish, neutral and bearish news:

| Bullish | Neutral | Bearish |
|---|---|---|
| ![Bullish alert](docs/alert_bullish.png) | ![Neutral alert](docs/alert_neutral.png) | ![Bearish alert](docs/alert_bearish.png) |

*Real output for tracked tickers. Each article is fetched, deduplicated per user,
classified and sent once, with the structured read attached to the headline.*

## What it does

- **A digest every four hours** (the times are configurable). One brief covers US, UK and
  global indices, major FX pairs, BTC and ETH, WTI and gold, the US 10-year yield, VIX
  and DXY. It shows moves against the prior close and against the last digest, flags
  outliers, lists upcoming earnings for your tracked names, and ends with an LLM summary
  of what changed, why it matters and what to watch.
- **News alerts for tracked tickers.** For each new article about a ticker, every user
  who tracks it receives a short analysis: summary, sentiment, direction and size of the
  likely impact, materiality, why it matters and what to watch. Each user gets each
  article once.
- **Price alerts.** Level crossings (`>` or `<`) and daily `%` moves, either one-shot or
  repeating.

## How it works

The digest is computed once per scheduled time and sent to every user. For news, the bot
polls the union of all tracked tickers in one pass and sends each article only to the
users who track that ticker.

Every command handler checks the sender first. Users who are not authorised get a
"private instance" reply and never reach the data providers or the LLM, so strangers
cannot run up your API bill.

Prices and news come from Yahoo Finance through `yfinance`, which needs no key. The
Anthropic API (Claude) is the only paid dependency. An optional Finnhub key adds a
fallback source for US news.

State is stored in SQLite, keyed by Telegram user ID. The storage layer is written so
that moving to PostgreSQL means changing the connection, without rewriting the queries.

## Running it

You need Python 3.10 or newer, a Telegram bot token and an Anthropic API key. A Finnhub
API key is optional.

```bash
git clone https://github.com/ChistoOleg/market-intel-bot.git market-intel-bot
cd market-intel-bot
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env: TELEGRAM_BOT_TOKEN, OWNER_TELEGRAM_ID, ANTHROPIC_API_KEY
python -m app.main
```

Then send `/start` to your bot.

### Getting the keys and IDs

- Telegram bot token: open [@BotFather](https://t.me/BotFather), run `/newbot` and copy
  the token.
- Your Telegram user ID: message [@userinfobot](https://t.me/userinfobot), which replies
  with your numeric ID. Put it in `OWNER_TELEGRAM_ID`.
- Anthropic API key: create one at <https://console.anthropic.com>.
- Finnhub (optional): get a free key at <https://finnhub.io>.

### Docker

```bash
docker build -t market-intel-bot .
docker run -d --name market-intel-bot \
  --env-file .env \
  -v "$(pwd)/data:/app/data" \
  market-intel-bot
```

The volume keeps the SQLite database across restarts.

### Deployment

On a VPS, run it as a systemd service:

```ini
[Unit]
Description=Market Intelligence Bot
After=network-online.target
Wants=network-online.target

[Service]
WorkingDirectory=/opt/market-intel-bot
EnvironmentFile=/opt/market-intel-bot/.env
ExecStart=/opt/market-intel-bot/.venv/bin/python -m app.main
Restart=on-failure
RestartSec=5
User=botuser

[Install]
WantedBy=multi-user.target
```

On Railway, Fly.io or Render, deploy the Dockerfile, set the environment variables in
the platform dashboard and attach a persistent volume mounted at `/app/data`. The bot
uses long polling, so it needs no inbound port or public URL.

## Configuration

| Variable | Required | Default | Notes |
|---|---|---|---|
| `TELEGRAM_BOT_TOKEN` | yes | none | From BotFather |
| `OWNER_TELEGRAM_ID` | yes | none | The only user served by default |
| `ANTHROPIC_API_KEY` | yes | none | The only guaranteed cost |
| `ALLOWED_USER_IDS` | no | empty | Comma-separated extra IDs allowed on this instance |
| `DIGEST_MODEL` | no | `claude-sonnet-4-6` | Digest synthesis |
| `CLASSIFY_MODEL` | no | `claude-haiku-4-5-20251001` | Per-article classification |
| `TIMEZONE` | no | `Europe/London` | IANA zone |
| `DIGEST_TIMES` | no | `06:00,10:00,14:00,18:00,22:00` | Local broadcast times |
| `MARKET_OPEN_HOUR` / `MARKET_CLOSE_HOUR` | no | `8` / `21` | Local hours defining the fast-poll window |
| `POLL_INTERVAL_MARKET_SECONDS` | no | `300` | Poll interval in the window |
| `POLL_INTERVAL_OFFHOURS_SECONDS` | no | `1200` | Effective interval outside it (equities); crypto stays live |
| `NEWS_LOOKBACK_HOURS` | no | `24` | Bounds the news fetch window |
| `FINNHUB_API_KEY` | no | empty | Enables the US-news fallback |
| `FMP_API_KEY` | no | empty | Reserved for a future macro calendar; unused |
| `DONATE_URL` / `DONATE_TEXT` | no | none | External donation link shown by `/donate` |
| `DONATE_STARS_AMOUNTS` | no | `50,100,250` | Telegram Stars amounts offered by `/donate`; enable Payments for the bot in BotFather first |
| `ALERT_LLM_COMMENTARY` | no | `false` | Reserved toggle for per-trigger LLM notes |
| `MAX_TRACKED_SYMBOLS` | no | `100` | Per-user watchlist cap |
| `DATABASE_PATH` | no | `data/bot.db` | SQLite path |
| `LOG_LEVEL` | no | `INFO` | Structured JSON logs |
| `HTTP_TIMEOUT_SECONDS` / `HTTP_MAX_RETRIES` | no | `15` / `3` | Network behaviour |

## Commands

```
/add <TICKER>          track a symbol (AAPL, VOD.L, BTC-USD)
/remove <TICKER>       stop tracking
/list                  show your watchlist
/digest                send the latest digest now
/alert <T> > <PRICE>   alert above a level (use < for below)
/alert <T> +5%         alert on a daily move (-5% for down); add 'repeat' to re-arm
/alerts                list active alerts
/alert_remove <ID>     delete an alert
/donate                show donation options
/help                  show help
```

## Data and privacy

- The bot responds only to `OWNER_TELEGRAM_ID` and any `ALLOWED_USER_IDS`. Anyone else
  gets a "private instance" reply, and their messages are never passed to the providers
  or the LLM.
- All state lives in your local SQLite file: registered users, per-user watchlists,
  per-user hashes of sent articles (for deduplication), price alerts and the latest
  market snapshot. There is no analytics and no third-party storage.
- Keys live only in your `.env`. Never commit it.

## Limitations

**Yahoo data through `yfinance` is unofficial and best-effort.** Quotes are delayed by
about 15 minutes and the endpoints can change without notice. The bot caches and retries,
and a symbol that fails to load is left out instead of stopping the digest. It is not a
real-time feed, so price alerts fire on delayed prices.

**The UK 10-year gilt yield is not available from Yahoo**, which carries only gilt price
indices, so the digest shows it as unavailable until a dedicated source is added.

**There is no macroeconomic calendar.** The digest lists upcoming earnings for your
tracked names from Yahoo instead. `FMP_API_KEY` is reserved for adding a macro calendar
later.

**News coverage is uneven.** Yahoo news is good for US large caps, patchier for UK and
small caps, and slower than a dedicated feed. Setting `FINNHUB_API_KEY` adds a US
fallback.

**Cost grows with your watchlist.** The news poll and per-article classification scale
with the number of tracked tickers, so keep `MAX_TRACKED_SYMBOLS` sensible.

## Testing

The tests use a real SQLite database with fake providers and a fake bot, so the logic
tests need no keys or network access.

```bash
pip install -r requirements-dev.txt
pytest -q
```

They cover config parsing and validation, storage and all repositories, the formatters,
the analysis layer (JSON parsing and classification coercion) and the job logic: digest
broadcast, news fan-out with deduplication, and the price-alert lifecycle. GitHub Actions
(`.github/workflows/ci.yml`) runs the suite on every push and pull request on Python
3.10, 3.11 and 3.12.

## Licence

MIT. See [LICENSE](LICENSE).
