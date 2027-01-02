"""python -m app.send_weekly --help"""
import argparse
import asyncio
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from email.headerregistry import Address
from email.message import EmailMessage
from email.errors import HeaderParseError
from pathlib import Path

from pydantic import SecretStr
from sqlalchemy import exc
from sqlalchemy.orm import Session

from app.config import settings
from app.telemetry import event
from app.database import engine
from app.dependencies import get_analyst_provider, get_news_provider, get_watchlist_symbols
from app.schemas.report import WeeklyReport
from app.models.delivery import Delivery, Status
from app.services.delivery import Bind, claim_week, finish_week, import_markers
from app.services.mail import DeliveryError, DeliveryUnconfirmed, TemporaryFailure, compose_message, send_gmail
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
    bind: Bind, *, previous_attempt: int | None = None,
) -> None:
    if report.status in {"empty", "unavailable"}:
        raise DeliveryError(f"Report is {report.status}. No email sent.")

    subject = f"StockBrief | {report.period_start} to {report.period_end}"
    if report.status == "partial":
        subject += " (partial)"
    message = compose_message(account, account, subject, render_text(report), render_html(report))

    week = report.period_start
    attempt = claim_week(bind, week, previous_attempt=previous_attempt)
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

def scheduled_run(account: Address, send: Callable[[EmailMessage], None], bind: Bind) -> bool:
    # Only run on sunday from 18:00 until midnight (local pc time)
    now = datetime.now().astimezone()
    if now.weekday() != 6 or now.hour < 18:
        event("outside_window")
        return False

    # Go back 6 days to Monday (primary key for this week's delivery)
    week = now.date() - timedelta(days=6)
    # Check before fetching market data. deliver_weekly still claims the week atomically
    with Session(bind) as db:
        existing = db.get(Delivery, week)
        if existing:
            if existing.status == Status.ACCEPTED:
                event("already_accepted")
                return True
            # A new scheduled run shouldn't retry a previous run's failure automatically
            raise DeliveryError(f"Existing delivery is {existing.status}. Check delivery history.")

    # Build the report once and reuse it for any retries
    report = load_report()
    event("report_built", status=report.status)

    # Make sure the report's UTC week matches the local week we checked above
    if report.period_start != week:
        raise DeliveryError("Report week changed. Skipping scheduled delivery.")

    # previous counts attempts already made (0, 1, 2), 3 attempts total
    for previous in range(3):
        # A 15 minute wait could go past midnight
        if datetime.now().astimezone().date() != now.date():
            raise DeliveryError("Sunday ended. Skipping late delivery.")
        try:
            # On retry, the DB checks that the last failed attempt matches
            deliver_weekly(report, account, send, bind, previous_attempt=previous)
        except TemporaryFailure:
            # Only retry temporary failures. After the third attempt, pass the error to main()
            if previous == 2:
                raise
            # FAILED is already committed, so we can wait 15 minutes without holding a DB connection
            event("retry_pending", attempt=previous + 1, delay_seconds=900)
            time.sleep(15 * 60)
        else:
            event("gmail_accepted", attempt=previous + 1)
            return True

def main() -> int:
    # cli
    parser = argparse.ArgumentParser(description="Send one message to your configured Gmail account.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--test", action="store_true", help="Send a test without any watchlist data")
    mode.add_argument("--send", action="store_true", help="Collect and email this week's report")
    mode.add_argument("--import-markers", action="store_true", help="Import old local delivery records")
    mode.add_argument("--scheduled", action="store_true", help="Run the Sunday evening delivery job")
    args = parser.parse_args()
    if args.scheduled:
        event("delivery_started")

    try:
        if args.import_markers:
            print(f"Imported {import_markers(engine, LEGACY_DIR)} delivery records.")
            return 0
        account, password = credentials()

        def send(message: EmailMessage) -> None:
            send_gmail(message, password)

        # Select execution path
        if args.scheduled:
            return 0 if scheduled_run(account, send, engine) else 2
        if args.test:
            # --test
            body = "Your StockBrief email connection works."
            send(compose_message(account, account, "StockBrief delivery test", body, f"<p>{body}</p>"))
        else:
            # --send
            deliver_weekly(load_report(), account, send, engine)
    except Exception as error:
        if args.scheduled:
            event("delivery_failed", error_type=type(error).__name__)
            return 1
        if isinstance(error, exc.SQLAlchemyError):
            print("Database error. Check migrations, delivery status and Gmail Sent before retrying.")
            return 1
        if isinstance(error, OSError):
            print("File or network error. Check delivery status and Gmail Sent before retrying.")
            return 1
        if not isinstance(error, DeliveryError):
            raise
        print(error)
        return 1
    print("Gmail accepted the message.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
