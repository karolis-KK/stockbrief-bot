"""Check the hosted sender without fetching quotes, claiming a week or sending mail"""
import smtplib
import ssl

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import environment
from app.database import engine
from app.send_weekly import credentials


def main() -> int:
    if environment != "supabase":
        raise SystemExit("Use the Supabase environment for this check.")
    account, password = credentials()
    head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
    try:
        with engine.connect() as db:
            db.exec_driver_sql("SET TRANSACTION READ ONLY")
            version, has_stocks, can_claim = db.execute(text("""
                SELECT version_num, EXISTS (SELECT 1 FROM stocks),
                    has_table_privilege('weekly_deliveries', 'SELECT')
                    AND has_table_privilege('weekly_deliveries', 'INSERT')
                    AND has_table_privilege('weekly_deliveries', 'UPDATE')
                FROM alembic_version
            """)).one()
    except SQLAlchemyError:
        raise SystemExit("Supabase check failed. Verify the connection and schema.") from None
    if version != head or not has_stocks or not can_claim:
        raise SystemExit("Check database migrations, watchlist and delivery permissions.")
    print("Supabase check passed.")

    try:
        with smtplib.SMTP_SSL(
            "smtp.gmail.com", 465, timeout=20, context=ssl.create_default_context(),
        ) as smtp:
            smtp.login(account.addr_spec, password.get_secret_value())
    except OSError:
        raise SystemExit("Gmail connection or authentication failed.") from None
    print("Gmail login passed. No email sent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
