from datetime import UTC, datetime, timedelta
from email.headerregistry import Address
from smtplib import SMTPDataError
from unittest.mock import Mock, patch

import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app import send_weekly as job
from app.models.delivery import Delivery, Status
from app.schemas.market import StockSummary
from app.schemas.report import WeeklyItem
from app.services.mail import DeliveryError, DeliveryUnconfirmed, TemporaryFailure, send_gmail
from app.services.report import build_weekly_report

ACCOUNT = Address(addr_spec="demo@example.org")
SUNDAY = datetime(2027, 1, 3, 18, tzinfo=UTC)


@pytest.fixture
def scheduled(monkeypatch):
    clock = Mock()
    clock.now.return_value.astimezone.return_value = SUNDAY
    monkeypatch.setattr(job, "datetime", clock)
    quote = StockSummary(ticker="ABC", latest_close=100, previous_close=98,
                         latest_valid_price_date=SUNDAY.date() - timedelta(days=2),
                         weekly_change_percent=2)
    report = build_weekly_report([WeeklyItem(ticker="ABC", quote=quote)],
                                 as_of=SUNDAY, generated_at=SUNDAY)
    monkeypatch.setattr(job, "load_report", Mock(return_value=report))
    monkeypatch.setattr(job, "time", Mock())
    return clock.now.return_value.astimezone


def test_late_start_skips_new_week(scheduled, db_connection):
    scheduled.return_value = SUNDAY + timedelta(days=1)
    job.scheduled_run(ACCOUNT, Mock(), db_connection)
    job.load_report.assert_not_called()


def test_retry_then_success_and_duplicate_skip(scheduled, db_connection):
    send = Mock(side_effect=[TemporaryFailure(), TemporaryFailure(), None])
    job.scheduled_run(ACCOUNT, send, db_connection)
    job.scheduled_run(ACCOUNT, send, db_connection)
    assert send.call_count == 3
    assert [call.args for call in job.time.sleep.call_args_list] == [(900,), (900,)]
    job.load_report.assert_called_once()
    assert db_connection.execute(select(Delivery.status, Delivery.attempts)).one() == (Status.ACCEPTED, 3)


@pytest.mark.parametrize("error, count", [(TemporaryFailure, 3), (DeliveryUnconfirmed, 1), (DeliveryError, 1)])
def test_stop_after_failure(scheduled, db_connection, error, count):
    send = Mock(side_effect=error)
    with pytest.raises(error):
        job.scheduled_run(ACCOUNT, send, db_connection)
    with pytest.raises(DeliveryError, match="Existing delivery"):
        job.scheduled_run(ACCOUNT, send, db_connection)
    assert send.call_count == count
    assert job.time.sleep.call_count == count - 1


def test_retry_does_not_cross_midnight(scheduled, db_connection):
    scheduled.side_effect = [SUNDAY, SUNDAY, SUNDAY + timedelta(days=1)]
    send = Mock(side_effect=TemporaryFailure)
    with pytest.raises(DeliveryError, match="Sunday ended"):
        job.scheduled_run(ACCOUNT, send, db_connection)
    send.assert_called_once()


@pytest.mark.parametrize("error, expected", [
    (SMTPDataError(451, b"temporary"), TemporaryFailure),
    (SMTPDataError(550, b"permanent"), DeliveryError),
    (TimeoutError(), DeliveryUnconfirmed),
])
def test_smtp_classification(error, expected):
    with patch("app.services.mail.smtplib.SMTP_SSL") as smtp:
        smtp.return_value.__enter__.return_value.send_message.side_effect = error
        message = job.compose_message(ACCOUNT, ACCOUNT, "Test", "Test", "<p>Test</p>")
        with pytest.raises(DeliveryError) as caught:
            send_gmail(message, SecretStr("fake"))
        assert type(caught.value) is expected

def test_scheduled_log_redacts_failure(monkeypatch, capsys):
    import json

    monkeypatch.setattr("sys.argv", ["send_weekly", "--scheduled"])
    monkeypatch.setattr(job, "credentials", Mock(side_effect=DeliveryError("private@example.org")))
    assert job.main() == 1
    output = capsys.readouterr().out
    assert "private" not in output
    start, failure = map(json.loads, output.splitlines())
    assert start["event"] == "delivery_started"
    assert failure["event"] == "delivery_failed"
    assert failure["error_type"] == "DeliveryError"
