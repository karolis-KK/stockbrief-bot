# Runtime setup

## Weekly monitor

Create a [Healthchecks](https://healthchecks.io/docs/http_api/) cron check for
`15 18 * * 0` in Europe/Vilnius with a two-hour grace period. Attach and test an
email integration. Store the base HTTPS ping URL as the GitHub Actions secret
`WEEKLY_PING_URL`. Confirm the first scheduled ping arrives and the check is active.
Pause the check when disabling the schedule. Manual connection checks never ping it.

A scheduled failure signals `/fail`. A missing run triggers the monitor after the
grace period. Without this secret the workflow warns and skips notification.
If only the heartbeat job fails, check Gmail Sent and weekly_deliveries before
any retry. Gmail acceptance does not guarantee inbox delivery. A partial report
counts as delivered if accepted. Filter the report step's JSON output by event
to see retries, report quality and acceptance. Exit code 2 means outside the window.

## Production permissions

Run [roles.sql](roles.sql) once as the migration owner after migrations on the
dedicated database. Review the PUBLIC revocations first if sharing the schema.
Use psql's interactive `\password stockbrief_sender` and `\password stockbrief_api`
to set independent random passwords. Keep owner credentials for migrations only.
Use each role's session pooler username, including the project suffix.

Replace only POSTGRES_USER and POSTGRES_PASSWORD in GitHub Actions with the
sender credentials and manually dispatch Weekly report to verify access.
The API gets its own credentials and no Gmail secrets. The Dependency audit
workflow checks locked packages on relevant PRs and every Monday on Linux.

## Single-user API

Build with `docker build -t stockbrief-api:local .`. Deploy the Dockerfile to
a container host with HTTPS termination and internal port 8000. Keep the
container port private. Limit requests at the proxy and redact authorization
headers, URLs and query strings in upstream logs.

Set POSTGRES_HOST, POSTGRES_USER, POSTGRES_PASSWORD and API_TOKEN in the
host's secret store. Generate the token with
`python -c "import secrets; print(secrets.token_urlsafe(32))"`.
The image defaults to Supabase with certificate verification. Keep that setting.
For local smoke testing, put these four entries in an ignored .env.api file
and run the following command.

```sh
docker run --rm --env-file .env.api -p 127.0.0.1:8000:8000 stockbrief-api:local
```

Use GET /healthz for public liveness. Send `Authorization: Bearer <token>`
for GET /readyz (checks database read access), GET /stocks and all other
application requests. Confirm unauthenticated GET /stocks returns 401.
Interactive docs are disabled with a token. The token grants full watchlist
access. Rotate it by replacing the secret and restarting all instances.
