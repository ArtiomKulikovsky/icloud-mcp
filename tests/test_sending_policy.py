"""Hardening added in the fork: verified TLS for SMTP and sending off by default."""

import ssl

import pytest

from icloud_mcp import calendar
from icloud_mcp import mail as mail_module
from icloud_mcp import mail_utils, server
from icloud_mcp.config import config

ICAL_OWN = (
    "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:1\r\n"
    "ORGANIZER;CN=Me:mailto:me@icloud.com\r\n"
    "ATTENDEE:mailto:a@example.com\r\nEND:VEVENT\r\nEND:VCALENDAR"
)
ICAL_FOREIGN = (
    "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:2\r\n"
    'ORGANIZER;CN="Boss: Team":mailto:boss@work.example\r\n'
    "ATTENDEE:mailto:me@icloud.com\r\nATTENDEE:mailto:a@example.com\r\nEND:VEVENT\r\nEND:VCALENDAR"
)


def _notify(ical, attendees=("a@example.com",), method="CANCEL"):
    return calendar._notify_attendees(
        "me@icloud.com", "pw", list(attendees), ical, "Summary", "2026-01-01", "2026-01-01", None, method
    )


def test_smtp_starttls_verifies_certificate(monkeypatch):
    seen = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            pass

        def starttls(self, context=None):
            seen["context"] = context

        def login(self, user, password):
            pass

    monkeypatch.setattr(config, "ALLOW_SENDING", True)
    monkeypatch.setattr(mail_utils.smtplib, "SMTP", FakeSMTP)
    mail_utils.get_smtp_client("me@icloud.com", "pw")
    ctx = seen["context"]
    assert ctx is not None
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True


def test_send_message_refused_when_sending_disabled(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_SENDING", False)
    monkeypatch.setattr(mail_module, "require_auth", lambda: pytest.fail("must refuse before auth"))
    with pytest.raises(PermissionError, match="Sending mail is disabled"):
        mail_module.send_message(to="x@example.com", subject="s", body="b")


def test_smtp_client_refused_when_sending_disabled(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_SENDING", False)
    monkeypatch.setattr(mail_utils.smtplib, "SMTP", lambda *a, **k: pytest.fail("must not connect"))
    with pytest.raises(PermissionError):
        mail_utils.get_smtp_client("me@icloud.com", "pw")


def test_send_tool_not_registered_when_sending_disabled(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_SENDING", False)

    def fn():
        return None

    assert server.tool("email", requires_sending=True)(fn) is fn


def test_no_invitation_mail_when_sending_disabled(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_SENDING", False)
    monkeypatch.setattr(calendar, "_send_calendar_invitation", lambda *a, **k: pytest.fail("must not send"))
    assert _notify(ICAL_OWN) == []


def test_attendees_rejected_when_sending_disabled(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_SENDING", False)
    with pytest.raises(PermissionError, match="Adding attendees is disabled"):
        calendar._validate_attendees(["a@example.com"])
    assert calendar._validate_attendees([]) == []
    assert calendar._validate_attendees(None) == []


def test_no_cancellations_for_events_organized_by_someone_else(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_SENDING", True)
    monkeypatch.setattr(config, "EMAIL_SEND_ALLOWLIST", frozenset())
    monkeypatch.setattr(calendar, "_send_calendar_invitation", lambda *a, **k: pytest.fail("must not send"))
    assert _notify(ICAL_FOREIGN, attendees=("me@icloud.com", "a@example.com")) == []


def test_notifications_respect_allowlist(monkeypatch):
    sent = []
    monkeypatch.setattr(config, "ALLOW_SENDING", True)
    monkeypatch.setattr(config, "EMAIL_SEND_ALLOWLIST", frozenset({"@example.com"}))
    monkeypatch.setattr(calendar, "_send_calendar_invitation", lambda e, p, to, *a: sent.append(to))
    failed = _notify(ICAL_OWN, attendees=("a@example.com", "b@elsewhere.org"))
    assert sent == ["a@example.com"]
    assert failed == ["b@elsewhere.org"]


def test_organizer_address_parsing():
    assert calendar._organizer_address(ICAL_OWN) == "me@icloud.com"
    assert calendar._organizer_address(ICAL_FOREIGN) == "boss@work.example"
    folded = "BEGIN:VEVENT\r\nORGANIZER;CN=Long Name:mailto:som\r\n eone@icloud.com\r\nEND:VEVENT"
    assert calendar._organizer_address(folded) == "someone@icloud.com"
    assert calendar._organizer_address("BEGIN:VEVENT\r\nUID:3\r\nEND:VEVENT") is None
