from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session

from app.config import Settings, SupabaseSettings, settings

# Construct db connection url
def make_url(config: Settings) -> URL:
    options = {}
    if isinstance(config, SupabaseSettings):
        options = dict(sslmode="verify-full", sslrootcert=config.postgres_sslrootcert, connect_timeout="10")
    return URL.create(
        "postgresql+psycopg", username=config.postgres_user, password=config.postgres_password,
        host=config.postgres_host, port=config.postgres_port, database=config.postgres_db,
        query=options,
    )

# Create sqlalchemy engine
def make_engine(config: Settings):
    db = create_engine(make_url(config), pool_pre_ping=True, hide_parameters=True)
    if isinstance(config, SupabaseSettings):

        # Event listener, point to stockbrief schema
        @event.listens_for(db, "connect", insert=True)
        def select_schema(connection, _):
            connection.autocommit = True
            try:
                connection.execute("SET search_path TO stockbrief")
            finally:
                connection.autocommit = False
    return db


database_url = make_url(settings)
engine = make_engine(settings)


class Base(DeclarativeBase):
    pass

def get_db():
    with Session(engine) as session:
        yield session
