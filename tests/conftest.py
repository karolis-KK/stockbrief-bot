import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base, database_url, get_db
from app.main import app

if database_url.host not in {"127.0.0.1", "localhost", "::1"}:
    raise pytest.UsageError("Tests require a local PostgreSQL connection. Use STOCKBRIEF_ENV=local.")

test_database_url = database_url.set(
    database="stockbrief_test"
)

test_engine = create_engine(test_database_url)

@pytest.fixture(scope="session")
def setup_database():
    Base.metadata.create_all(test_engine)

    yield

    test_engine.dispose()

@pytest.fixture
def db_connection(setup_database):
    with test_engine.connect() as connection:
        transaction = connection.begin()
        try:
            yield connection
        finally:
            transaction.rollback()



@pytest.fixture
def client(db_connection):

    def override_get_db():
        with Session(
            bind=db_connection,
            join_transaction_mode="create_savepoint",
        ) as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)

@pytest.fixture
def populated_client(client):
    assets = [
        {"ticker": "AMD", "asset_type": "STOCK"},
        {"ticker": "NVDA", "asset_type": "STOCK"},
        {"ticker": "MSFT", "asset_type": "STOCK"},
        {"ticker": "VOO", "asset_type": "ETF"},
        {"ticker": "QQQ", "asset_type": "ETF"},
    ]

    for asset in assets:
        response = client.post("/stocks", json=asset)
        assert response.status_code == 201

    return client
