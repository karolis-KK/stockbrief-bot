from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import smtplib
import ssl
from datetime import UTC, datetime
from email import policy
from email.headerregistry import Address
from email.parser import BytesParser
from unittest.mock import patch

from sqlalchemy import select
from sqlalchemy.schema import CreateSchema, DropSchema

import pytest
from pydantic import SecretStr

from app import send_weekly as command
from app.models.delivery import Delivery, Status
from app.services.delivery import claim_week, import_markers
from app.schemas.market import StockSummary
from app.schemas.report import WeeklyItem
from app.services.mail import DeliveryError, DeliveryUnconfirmed, compose_message, send_gmail
from app.services.report import build_weekly_report

ACCOUNT = Address(addr_spec="demo@example.org")
NOW = datetime(2026, 12, 30, 12, tzinfo=UTC)


def example():
    quote = StockSummary(
        ticker="TEST", latest_close=123, previous_close=120,
        latest_valid_price_date=NOW.date(), currency="EUR", weekly_change_percent=2.5,
    )
    return build_weekly_report(
        [WeeklyItem(ticker="TEST", quote=quote)], as_of=NOW, generated_at=NOW,
    )


def test_weekly_message_and_duplicate_guard(db_connection):
    inbox = []
    report = example()
    command.deliver_weekly(report, ACCOUNT, inbox.append, db_connection)
    with pytest.raises(DeliveryError, match="already claimed"):
        command.deliver_weekly(report, ACCOUNT, inbox.append, db_connection)
    assert len(inbox) == 1
    assert delivery_state(db_connection, report.period_start) == (Status.ACCEPTED, 1)
    message = BytesParser(policy=policy.default).parsebytes(inbox[0].as_bytes())
    assert message["To"] == message["From"] == ACCOUNT.addr_spec
    assert message.get_content_type() == "multipart/alternative"
    assert [part.get_content_type() for part in message.iter_parts()] == ["text/plain", "text/html"]
    for part in message.iter_parts():
        assert "€123.00" in part.get_content() and "TEST" in part.get_content()


def test_definite_failure_allows_retry_but_uncertain_delivery_blocks_it(db_connection):
    report = example()
    inbox = []
    for failure in [DeliveryError, DeliveryUnconfirmed]:
        def fail(message):
            raise failure("failed")

        with pytest.raises(failure, match="failed"):
            command.deliver_weekly(report, ACCOUNT, fail, db_connection)
    with pytest.raises(DeliveryError, match="already claimed"):
        command.deliver_weekly(report, ACCOUNT, inbox.append, db_connection)
    assert not inbox
    assert delivery_state(db_connection, report.period_start) == (Status.UNKNOWN, 2)


@pytest.mark.parametrize("items", [[], [WeeklyItem(ticker="TEST")]])
def test_skip_without_data(items, db_connection):
    inbox = []
    report = build_weekly_report(items, as_of=NOW, generated_at=NOW)
    with pytest.raises(DeliveryError, match="No email sent"):
        command.deliver_weekly(report, ACCOUNT, inbox.append, db_connection)
    assert not inbox


def test_manual_test_mode_does_not_collect_data(monkeypatch):
    monkeypatch.setattr("sys.argv", ["send_weekly", "--test"])
    monkeypatch.setattr(command.settings, "gmail_address", ACCOUNT.addr_spec)
    monkeypatch.setattr(command.settings, "gmail_app_password", SecretStr("fake secret"))
    with patch.object(command, "load_report") as collect, patch("app.services.mail.smtplib.SMTP_SSL") as smtp:
        assert command.main() == 0
        collect.assert_not_called()
        assert smtp.call_args.args == ("smtp.gmail.com", 465)
        assert smtp.call_args.kwargs["context"].verify_mode == ssl.CERT_REQUIRED
        session = smtp.return_value.__enter__.return_value
        session.login.assert_called_once_with(ACCOUNT.addr_spec, "fakesecret")
        session.send_message.assert_called_once()
        message = session.send_message.call_args.args[0]
        assert message["To"] == ACCOUNT.addr_spec
        assert "fakesecret" not in message.as_string()


def test_missing_credentials_stop_before_collection(monkeypatch):
    monkeypatch.setattr("sys.argv", ["send_weekly", "--send"])
    monkeypatch.setattr(command.settings, "gmail_app_password", None)
    with patch.object(command, "load_report") as collect:
        assert command.main() == 1
        collect.assert_not_called()


def test_smtp_failures_do_not_leak_server_details():
    message = compose_message(ACCOUNT, ACCOUNT, "Test", "Test", "<p>Test</p>")
    with patch("app.services.mail.smtplib.SMTP_SSL") as smtp:
        session = smtp.return_value.__enter__.return_value
        session.login.side_effect = smtplib.SMTPAuthenticationError(535, b"private details")
        with pytest.raises(DeliveryError, match="login") as error:
            send_gmail(message, SecretStr("secret"))
        assert "private" not in str(error.value)
        session.send_message.assert_not_called()
        session.login.side_effect = None
        session.send_message.side_effect = TimeoutError
        with pytest.raises(DeliveryUnconfirmed):
            send_gmail(message, SecretStr("secret"))
        session.send_message.assert_called_once()


def delivery_state(connection, week):
    return connection.execute(
        select(Delivery.status, Delivery.attempts).where(Delivery.period_start == week)
    ).one()


def test_import_old_markers(db_connection, tmp_path):
    week = example().period_start
    (tmp_path / f"{week}.delivery").write_bytes(b"accepted\r\n")
    (tmp_path / "2026-12-21.delivery").touch()
    assert import_markers(db_connection, tmp_path) == 2
    assert import_markers(db_connection, tmp_path) == 0
    assert delivery_state(db_connection, week) == (Status.ACCEPTED, 1)
    assert delivery_state(db_connection, week.replace(day=21)) == (Status.UNKNOWN, 1)
    assert claim_week(db_connection, week) is None


def test_crash_leaves_pending_claim(db_connection):
    def crash(message):
        raise RuntimeError("interrupted")

    report = example()
    with pytest.raises(RuntimeError, match="interrupted"):
        command.deliver_weekly(report, ACCOUNT, crash, db_connection)
    assert delivery_state(db_connection, report.period_start) == (Status.PENDING, 1)
    assert claim_week(db_connection, report.period_start) is None


def test_two_senders_one_submission(db_connection):
    # Independent connections need real commits. Keep those out of shared test tables.
    schema = "race_" + uuid4().hex
    bind = db_connection.engine.execution_options(schema_translate_map={None: schema})
    with bind.begin() as conn:
        conn.execute(CreateSchema(schema))
        Delivery.__table__.create(conn)

    try:
        report = example()
        inbox = []
        start = Barrier(2)

        def run():
            start.wait(timeout=5)
            try:
                command.deliver_weekly(report, ACCOUNT, inbox.append, bind)
            except DeliveryError as error:
                assert "already claimed" in str(error)
                return "blocked"
            return "submitted"

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(run) for _ in range(2)]
            assert sorted(job.result() for job in jobs) == ["blocked", "submitted"]
        assert len(inbox) == 1
        with bind.connect() as conn:
            assert delivery_state(conn, report.period_start) == (Status.ACCEPTED, 1)
    finally:
        with bind.begin() as conn:
            Delivery.__table__.drop(conn)
            conn.execute(DropSchema(schema))
