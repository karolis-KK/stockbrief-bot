# Supabase setup

Keep .env for Docker development. Fill in .env.supabase locally using Connect → Session pooler on the dedicated Supabase project. Use the exact host and user, port 5432, database postgres and raw database password in quotes. Keep the stockbrief schema outside the exposed Data API schemas. TLS uses verify-full with system roots. If necessary set POSTGRES_SSLROOTCERT to the correct trusted CA bundle path.

From the project directory with Docker running and STOCKBRIEF_ENV unset, rehearse with `uv run python -m app.migrate_watchlist`. This runs all migrations in a temporary local schema, verifies both tables and rolls back.

Before cutover, pause watchlist edits and deliveries. Check the destination. Run `uv run python -m app.migrate_watchlist --apply` to create the stockbrief schema, migrate it and copy the data in one hosted transaction. Different existing data blocks the copy. Repeating an identical transfer verifies it. No email is sent.

After import, check the hosted revision from PowerShell.

```powershell
$env:STOCKBRIEF_ENV = 'supabase'
uv run alembic current
Remove-Item Env:STOCKBRIEF_ENV
```

Use alembic upgrade head with the hosted environment selected for later migrations. Tests require local PostgreSQL. The transfer is a one-time snapshot. Disable the local scheduled task before activating hosted scheduling, since independent databases cannot deduplicate each other's deliveries.

[Supabase database connections](https://supabase.com/docs/guides/database/connecting-to-postgres)
