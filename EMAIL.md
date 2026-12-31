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

## Scheduled delivery on Windows

Run `.\schedule.ps1` from the project directory once to register **StockBrief Weekly**. Use `.\schedule.ps1 -WhatIf` to preview a new installation. The script refuses to overwrite an existing task.

Windows runs the project's virtual environment with `-m app.send_weekly --scheduled` each Sunday at 18:00 local time. Keep Windows set to Vilnius time, stay signed in, and have Docker Desktop, PostgreSQL and internet available. Uvicorn can stay stopped. If the project moves, recreate the task with the new paths.

A missed trigger can run later on Sunday evening. The command skips other days to avoid claiming the wrong UTC week. Windows ignores overlapping starts and limits execution to one hour. PostgreSQL still guards the weekly claim across machines.

The scheduled command collects one report and makes up to three SMTP attempts, waiting 15 minutes between temporary failures. It does not retry unknown outcomes, permanent rejections or login failures. Configuration, database and report collection failures stop the job before submission. A new scheduled process skips accepted weeks and stops on other existing claims. Manual `--send` still allows a single retry of a confirmed FAILED week after you address the cause.

Check the next run and last exit code in PowerShell.

```powershell
Get-ScheduledTaskInfo -TaskName 'StockBrief Weekly'
```

Exit code 0 includes intentional skips. Check weekly_deliveries for acceptance. To pause or resume future runs use `Disable-ScheduledTask -TaskName 'StockBrief Weekly'` or `Enable-ScheduledTask -TaskName 'StockBrief Weekly'`.
