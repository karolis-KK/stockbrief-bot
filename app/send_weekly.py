"""python -m app.send_weekly --help"""
import argparse
import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from email.headerregistry import Address
from email.message import EmailMessage
from email.errors import HeaderParseError
from pathlib import Path

from pydantic import SecretStr
from sqlalchemy import exc
from sqlalchemy.orm import Session

from app.config import settings
from app.database import engine
from app.dependencies import get_analyst_provider, get_news_provider, get_watchlist_symbols
from app.schemas.report import WeeklyReport
from app.models.delivery import Status
from app.services.delivery import Bind, claim_week, finish_week, import_markers
from app.services.mail import DeliveryError, DeliveryUnconfirmed, compose_message, send_gmail
from app.services.render import render_html, render_text
from app.services.report import build_weekly_report
from app.services.weekly import collect_weekly_data

LEGACY_DIR = Path(__file__).resolve().parents[1] / ".stockbrief"

# Load credentials
def credentials() -> tuple[Address, SecretStr]:
    address = (settings.gmail_address or "").strip()
    password = settings.gmail_app_password
    secret = password.get_secret_value().replace(" ", "") if password else ""
    if not address or not secret:
        raise DeliveryError("Set GMAIL_ADDRESS and GMAIL_APP_PASSWORD in .env first.")
    try:
        account = Address(addr_spec=address)
        if not account.domain or not account.username or not address.isascii():
            raise ValueError
    except (ValueError, HeaderParseError):
        raise DeliveryError("GMAIL_ADDRESS must be one plain email address.") from None
    return account, SecretStr(secret)


def load_report() -> WeeklyReport:
    # Release the database connection before waiting for market data
    with Session(engine) as db:
        symbols = get_watchlist_symbols(db)
    as_of = datetime.now(UTC)
    items = asyncio.run(collect_weekly_data(
        symbols, get_news_provider(), get_analyst_provider(), as_of=as_of,
    ))
    return build_weekly_report(items, as_of=as_of, generated_at=datetime.now(UTC))

# Idempotency and prevent race conditions
def deliver_weekly(
    report: WeeklyReport, account: Address, send: Callable[[EmailMessage], None],
    bind: Bind,
) -> None:
    if report.status in {"empty", "unavailable"}:
        raise DeliveryError(f"Report is {report.status}. No email sent.")

    subject = f"StockBrief | {report.period_start} to {report.period_end}"
    if report.status == "partial":
        subject += " (partial)"
    message = compose_message(account, account, subject, render_text(report), render_html(report))

    week = report.period_start
    attempt = claim_week(bind, week)
    if attempt is None:
        raise DeliveryError(f"Week {week} already claimed. Check weekly_deliveries and Gmail Sent.")

    # The claim has committed. Other senders can see it while SMTP is running
    try:
        send(message)
    except DeliveryUnconfirmed:
        finish_week(bind, week, attempt, Status.UNKNOWN)
        raise
    except DeliveryError:
        finish_week(bind, week, attempt, Status.FAILED)
        raise
    else:
        finish_week(bind, week, attempt, Status.ACCEPTED)


def main() -> int:
    # cli
    parser = argparse.ArgumentParser(description="Send one message to your configured Gmail account.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--test", action="store_true", help="Send a test without any watchlist data")
    mode.add_argument("--send", action="store_true", help="Collect and email this week's report")
    mode.add_argument("--import-markers", action="store_true", help="Import old local delivery records")
    args = parser.parse_args()

    try:
        if args.import_markers:
            print(f"Imported {import_markers(engine, LEGACY_DIR)} delivery records.")
            return 0
        account, password = credentials()

        def send(message: EmailMessage) -> None:
            send_gmail(message, password)

        # Select execution path
        if args.test:
            # --test
            body = "Your StockBrief email connection works."
            send(compose_message(account, account, "StockBrief delivery test", body, f"<p>{body}</p>"))
        else:
            # --send
            deliver_weekly(load_report(), account, send, engine)
    except DeliveryError as error:
        print(error)
        return 1
    except exc.SQLAlchemyError:
        print("Database error. Check migrations, delivery status and Gmail Sent before retrying.")
        return 1
    except OSError:
        print("File or network error. Check delivery status and Gmail Sent before retrying.")
        return 1
    print("Gmail accepted the message.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
