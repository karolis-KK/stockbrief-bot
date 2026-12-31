# Sending StockBrief to yourself

Run these commands from the project directory. FastAPI can stay stopped.

## Configure Gmail

For a personal account that supports [Google app passwords](https://support.google.com/accounts/answer/185833), enable 2-Step Verification and generate an app password named StockBrief. Add the following keys to your existing local `.env`. Keep your database settings.

```dotenv
GMAIL_ADDRESS=you@gmail.com
GMAIL_APP_PASSWORD=replace_with_your_app_password
```

Keep the app password private. Use a dedicated app password and revoke it when you stop using the app. Never commit your .env file. The sender and recipient are the same account.

## Check the connection

```powershell
uv run python -m app.send_weekly --test
```

This sends a short message to yourself over [Gmail SMTP with TLS](https://developers.google.com/workspace/gmail/imap/imap-smtp). It skips PostgreSQL and Yahoo Finance. Check your inbox and spam folder. A successful response means Gmail accepted the message for delivery.

## Send the report

```powershell
uv run python -m app.send_weekly --send
```

This reads the watchlist from PostgreSQL, fetches market data from Yahoo Finance and emails your report. It skips empty and unavailable reports. Reports with partial data include a subject warning. The message includes plain text and HTML alternatives. Email clients may show news expanded.

## Duplicate protection

Before switching from file markers, stop old senders. From the checkout with the old .stockbrief folder, run these once before the first database-backed send.

```powershell
uv run alembic upgrade head
uv run python -m app.send_weekly --import-markers
```

Import leaves files intact and skips existing database rows. An accepted marker becomes ACCEPTED. Any other marker becomes UNKNOWN. The timestamp records the import, and the initial attempt count is one because the old files held no retry history.

All senders using this database share one watchlist and one claim per UTC Monday, even if the Gmail address changes. Test messages skip tracking. Inspect recent weeks with

```sql
SELECT period_start, status, attempts, updated_at
FROM weekly_deliveries ORDER BY period_start DESC LIMIT 10;
```

- PENDING means a sender claimed the week. A crash may leave this state behind.
- ACCEPTED means Gmail accepted the message for delivery.
- FAILED means confirmed failure. The next manual run may retry that week.
- UNKNOWN means the result was uncertain. Automatic resends are blocked.

For a stuck PENDING or UNKNOWN row, first confirm no sender is running and check Gmail Sent. Mark that specific week ACCEPTED if submitted, or FAILED only if you have verified it was never submitted. Leave uncertain results blocked. A database rollback cannot undo SMTP delivery. Downgrading this migration removes the delivery history.
