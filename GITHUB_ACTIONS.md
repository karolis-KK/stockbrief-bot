# StockBrief on GitHub Actions

## Continuous integration

The Tests workflow runs for pushes and pull requests. A fresh Ubuntu runner starts PostgreSQL 18, installs Python 3.13 and the locked dependencies, applies Alembic migrations, checks for schema drift and runs pytest. Its temporary database only exists for that job. Production credentials are unnecessary.

## Enable the weekly report

Use the [sender role and weekly monitor](OPERATIONS.md) when configuring production credentials.

1. Publish the workflow files, app/check_cloud.py, tests/test_cloud.py and this guide through the usual main → master pull request. Confirm Tests passes. GitHub schedules run from the default branch, currently master.
2. In [Actions secrets](https://github.com/karolis-KK/stockbrief-bot/settings/secrets/actions), create five repository secrets. Copy the actual values without surrounding quotes. Never upload an entire .env file.

| Secret | Source |
| --- | --- |
| POSTGRES_HOST | .env.supabase session pooler hostname |
| POSTGRES_USER | Dedicated sender pooler username including project reference |
| POSTGRES_PASSWORD | Dedicated sender database password |
| GMAIL_ADDRESS | .env sender and recipient |
| GMAIL_APP_PASSWORD | .env Google app password |

The workflow uses port 5432, database postgres and the tracked supabase-ca.crt certificate. Review workflow changes before merging them. Anyone who can change trusted workflow code can potentially access its secrets.

3. Under Actions → Weekly report → Run workflow, choose master. This manual check reads the hosted schema and signs in to Gmail. It never submits email, claims a week or calls Yahoo Finance. Verify both checks pass.
4. Before switching, compare the local and hosted watchlist and weekly_deliveries. If a local send happened since migration, reconcile the delivery record before enabling the cloud schedule. The two databases do not share claims.
5. On Windows, pause the existing task with `Disable-ScheduledTask -TaskName 'StockBrief Weekly'`. Make sure no local send is in progress.
6. In [Actions variables](https://github.com/karolis-KK/stockbrief-bot/settings/variables/actions) create the repository variable WEEKLY_ENABLED with value true. Leave it unset until ready.

## Operation

The schedule requests Sunday at 18:15 Europe/Vilnius. GitHub may delay a run. TZ sets the same time zone for Python. The sender skips runs outside Sunday evening. Temporary SMTP failures may be retried twice, 15 minutes apart. The concurrency group prevents overlapping workflow runs. PostgreSQL handles duplicate claims.

Inspect Actions run history and the stockbrief.weekly_deliveries table after the first Sunday. A successful process can also indicate a skipped delivery. Provider error output is suppressed on scheduled runs to avoid printing portfolio data in Actions logs.

To pause cloud scheduling, set WEEKLY_ENABLED to false. This does not cancel a running job. Check delivery history before restarting any other sender.
