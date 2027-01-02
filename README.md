# StockBrief

StockBrief sends a weekly summary of your stock and ETF watchlist to your Gmail inbox. Manage the watchlist through FastAPI, preview the report in a browser, and schedule delivery on Windows or GitHub Actions.

## The weekly report

The overview ranks price changes since the previous week's close. Each ticker has a 52-week range, RSI, moving averages, relative volume and up to three recent stories. Stocks also show analyst targets and monthly changes in ratings when available.

<details>
<summary>View a sample report with synthetic data</summary>

![Weekly ranking chart and AMD detail card with indicators and analyst ratings](docs/weekly-report.png)

</details>

Prices use each listing's currency. The report tracks individual securities without position sizes or portfolio returns. It flags missing data and excludes stale quotes from rankings.

## How it works

```mermaid
flowchart LR
    API[FastAPI] -->|Manage watchlist| DB[(PostgreSQL)]
    Timer[Windows or GitHub Actions] --> CLI[Weekly sender]
    CLI -->|Read watchlist and track delivery| DB
    API --> Build[Report services]
    CLI --> Build
    Yahoo[Yahoo Finance] -->|Prices, news, ratings| Build
    Build --> Preview[JSON, HTML or text preview]
    Build -->|HTML and text| Gmail[Gmail SMTP]
```

The sender calls the same Python services as the API. Uvicorn can stay stopped during scheduled delivery.

## Run locally

Install [uv](https://docs.astral.sh/uv/) and Docker with Compose. Run these commands from a terminal with Docker running.

```sh
git clone https://github.com/karolis-KK/stockbrief-bot.git
cd stockbrief-bot
uv sync --locked --python 3.13
```

Create `.env` in the project root. Replace the password before starting PostgreSQL for the first time. Keep this file private.

```dotenv
POSTGRES_USER=stockbrief
POSTGRES_PASSWORD=replace_with_a_local_password
POSTGRES_DB=stockbrief
```

```sh
docker compose up -d --wait
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Open [the API docs](http://127.0.0.1:8000/docs), select **POST /stocks → Try it out**, and submit one asset at a time. For example, use `{"ticker":"VOO","asset_type":"ETF"}` or `{"ticker":"BESI","provider_symbol":"BESI.AS"}`. The default asset type is `STOCK`.

Open the [HTML report](http://127.0.0.1:8000/reports/weekly/preview), [plain text](http://127.0.0.1:8000/reports/weekly/preview/text) or [JSON](http://127.0.0.1:8000/reports/weekly). Previews require internet access and work without Gmail credentials. Keep the default local API on localhost. See [runtime setup](OPERATIONS.md) for authenticated hosting and monitoring.

## Email and scheduling

Follow the [Gmail setup](EMAIL.md#configure-gmail) first. Use `uv run python -m app.send_weekly --test` for a test message. Use `--send` for the real report. An accepted report counts as this week's delivery.

Choose one scheduler. Both use Vilnius time.

| Option | Sunday | Setup |
| --- | --- | --- |
| Windows Task Scheduler | 18:00 | [Register the task](EMAIL.md#scheduled-delivery-on-windows). Stay signed in with Docker running. |
| GitHub Actions | 18:15 | [Transfer the watchlist to Supabase](SUPABASE.md), then [configure Actions](GITHUB_ACTIONS.md) in your own repository. Your PC can be off. |

The transfer is a one-time copy. Local edits won't update Supabase. Each database tracks deliveries separately, so running both schedulers can produce duplicates.

## Tests

With local PostgreSQL running, create the test database once, then run pytest.

```sh
docker compose exec db createdb -U stockbrief stockbrief_test
uv run python -m pytest -q
```
