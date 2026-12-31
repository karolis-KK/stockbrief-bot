from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.config import SupabaseSettings
from app.database import make_url
from app.migrate_watchlist import snapshot, transfer
from app.models.stock import Stock


def test_transfer_keeps_ids_and_rejects_divergence(db_connection):
    conn = db_connection
    conn.execute(Stock.__table__.insert(), {"ticker": "EXAMPLE", "provider_symbol": "EXAMPLE.AS"})
    data = snapshot(conn)
    schema = "stockbrief_test_" + uuid4().hex
    assert transfer(conn, data, schema) == "Verified"
    assert transfer(conn, data, schema) == "Already identical"
    new_id = conn.scalar(Stock.__table__.insert().returning(Stock.id), {"ticker": "SECOND"})
    assert new_id == data[0][-1]["id"] + 1
    with pytest.raises(ValueError, match="different data"):
        transfer(conn, data, schema)
    assert conn.scalar(select(Stock.ticker).where(Stock.id == new_id)) == "SECOND"


def test_supabase_settings():
    values = dict(postgres_user="postgres.example", postgres_password="example")
    config = SupabaseSettings(_env_file=None, postgres_host="aws-0-test.pooler.supabase.com", **values)
    url = make_url(config)
    assert url.port == 5432 and url.query["sslmode"] == "verify-full"
    with pytest.raises(ValidationError):
        SupabaseSettings(_env_file=None, postgres_host="localhost", **values)
    with pytest.raises(ValidationError):
        SupabaseSettings(_env_file=None, postgres_host=config.postgres_host, postgres_port=6543, **values)
