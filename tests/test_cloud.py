from email.headerregistry import Address
from unittest.mock import Mock, patch

import pytest
from pydantic import SecretStr

from app import check_cloud


def test_reject_local_environment(monkeypatch):
    monkeypatch.setattr(check_cloud, "environment", "local")
    with pytest.raises(SystemExit, match="Supabase environment"):
        check_cloud.main()


@pytest.mark.parametrize("ready", [True, False])
def test_check_never_submits_email(monkeypatch, ready):
    monkeypatch.setattr(check_cloud, "environment", "supabase")
    account = Address(addr_spec="demo@example.org")
    monkeypatch.setattr(check_cloud, "credentials", lambda: (account, SecretStr("fake")))
    monkeypatch.setattr(check_cloud, "ScriptDirectory", Mock())
    check_cloud.ScriptDirectory.from_config.return_value.get_current_head.return_value = "head"
    with patch.object(check_cloud, "engine") as engine, patch("app.check_cloud.smtplib.SMTP_SSL") as smtp:
        db = engine.connect.return_value.__enter__.return_value
        db.execute.return_value.one.return_value = ("head", ready, True)
        if ready:
            assert check_cloud.main() == 0
            session = smtp.return_value.__enter__.return_value
            session.login.assert_called_once()
            session.send_message.assert_not_called()
        else:
            with pytest.raises(SystemExit, match="watchlist"):
                check_cloud.main()
            smtp.assert_not_called()
        db.exec_driver_sql.assert_called_once_with("SET TRANSACTION READ ONLY")
