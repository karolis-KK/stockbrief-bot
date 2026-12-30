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

StockBrief claims one report per UTC week by creating `.stockbrief/YYYY-MM-DD.delivery` using Monday's date. The marker is local to this checkout and shared across any accounts configured here. Keep this directory on persistent storage when deploying. Multiple machines with independent storage need a shared delivery log before scheduling.

A confirmed rejection releases the claim. An interrupted or uncertain submission leaves the marker in place. If a run fails, first check Gmail Sent and confirm no other run is active. Only remove that week's marker if you have verified the message was never sent and you want to retry. Test messages do not use markers.
