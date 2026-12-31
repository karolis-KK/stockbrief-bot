import argparse
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, select, text

from app.config import SupabaseSettings, environment
from app.database import engine, make_engine
from app.models.delivery import Delivery, Status
from app.models.stock import Stock


def snapshot(conn: Connection):
    stocks = conn.execute(select(Stock).order_by(Stock.id)).mappings().all()
    deliveries = conn.execute(select(Delivery).order_by(Delivery.period_start)).mappings().all()
    return stocks, deliveries


def transfer(conn: Connection, data, schema: str = "stockbrief"):
    # Keep DDL, both tables and the final check in one transaction
    if not schema.isidentifier() or not schema.startswith("stockbrief"):
        raise ValueError("Invalid target schema")
    conn.exec_driver_sql(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
    conn.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
    cfg = Config("alembic.ini")
    cfg.attributes["connection"] = conn
    command.upgrade(cfg, "head")
    conn.exec_driver_sql("LOCK TABLE stocks, weekly_deliveries IN SHARE ROW EXCLUSIVE MODE")
    existing = snapshot(conn)
    if existing == data:
        return "Already identical"
    if any(existing):
        raise ValueError("Destination contains different data. No rows were changed.")

    stocks, deliveries = data
    if stocks:
        # Keep the original IDs, including gaps left by deleted tickers
        conn.execute(text("""
            INSERT INTO stocks (id, ticker, asset_type, provider_symbol, created_at)
            OVERRIDING SYSTEM VALUE
            VALUES (:id, :ticker, :asset_type, :provider_symbol, :created_at)
        """), [dict(row) for row in stocks])
        next_id = max(row["id"] for row in stocks) + 1
        conn.exec_driver_sql(f"ALTER TABLE stocks ALTER COLUMN id RESTART WITH {next_id}")
    if deliveries:
        conn.execute(Delivery.__table__.insert(), [dict(row) for row in deliveries])
    if snapshot(conn) != data:
        raise ValueError("Verification failed. Rolling back the transfer.")
    return "Verified"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Commit to the configured Supabase project")
    args = parser.parse_args()
    if environment != "local" or engine.url.host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("Run from the local Docker environment.")
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as source:
        source.exec_driver_sql("SET TRANSACTION READ ONLY")
        data = snapshot(source)
    if any(row["status"] == Status.PENDING for row in data[1]):
        raise SystemExit("Check pending deliveries before copying.")
    counts = f"Watchlist rows: {len(data[0])}, delivery records: {len(data[1])}"
    if not args.apply:
        with engine.connect() as conn:
            transfer(conn, data, "stockbrief_check_" + uuid4().hex)
            conn.rollback()
        print(f"Local rehearsal verified and rolled back. {counts}")
        return

    target = make_engine(SupabaseSettings())
    with target.begin() as conn:
        result = transfer(conn, data)
    print(f"{result} on Supabase. {counts}")


if __name__ == "__main__":
    main()
