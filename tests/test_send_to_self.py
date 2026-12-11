"""email_send_to_self: fixed recipient from the environment, nothing else reachable."""

import inspect

import pytest

from icloud_mcp import mail as mail_module
from icloud_mcp import mail_utils, server
from icloud_mcp.config import config


class FakeSMTP:
    sent: list = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def send_message(self, msg, from_addr, to_addrs):
        FakeSMTP.sent.append((msg, from_addr, list(to_addrs)))


@pytest.fixture
def self_send(monkeypatch):
    FakeSMTP.sent = []
    monkeypatch.setattr(config, "ALLOW_SEND_TO_SELF", True)
    monkeypatch.setattr(config, "ALLOW_SENDING", False)
    monkeypatch.setattr(config, "SELF_ADDRESS", "owner@icloud.com")
    monkeypatch.setattr(config, "SELF_SEND_MAX_PER_DAY", 20)
    monkeypatch.setattr(config, "SELF_SEND_SUBJECT_PREFIX", "[Claude] ")
    monkeypatch.setattr(config, "EMAIL_SEND_ALLOWLIST", frozenset())
    monkeypatch.setattr(mail_module, "require_auth", lambda: ("account@icloud.com", "pw"))
    monkeypatch.setattr(mail_module, "open_smtp_client", lambda u, p: FakeSMTP())
    monkeypatch.setattr(mail_module, "_today", lambda: "2026-12-11")
    mail_module._reset_self_send_counter()
    yield FakeSMTP.sent
    mail_module._reset_self_send_counter()


def test_takes_only_subject_and_body():
    assert list(inspect.signature(mail_module.send_to_self).parameters) == ["subject", "body"]


def test_sends_only_to_configured_address(self_send):
    result = mail_module.send_to_self("Morning briefing", "3 meetings today.")
    msg, from_addr, to_addrs = self_send[0]
    assert to_addrs == ["owner@icloud.com"]
    assert result["to"] == "owner@icloud.com"
    assert msg["To"] == "owner@icloud.com"
    assert msg["Cc"] is None and msg["Bcc"] is None and msg["In-Reply-To"] is None
    assert from_addr == "account@icloud.com"
    assert msg["Subject"] == "[Claude] Morning briefing"
    assert msg["X-iCloud-MCP"] == "email_send_to_self"
    assert msg.get_content_type() == "text/plain"
    text = msg.get_payload(decode=True).decode("utf-8")
    assert text.startswith("3 meetings today.") and "email_send_to_self" in text


def test_works_while_general_sending_is_off(self_send, monkeypatch):
    mail_module.send_to_self("s", "b")
    assert len(self_send) == 1
    monkeypatch.setattr(mail_utils.smtplib, "SMTP", lambda *a, **k: pytest.fail("must not connect"))
    with pytest.raises(PermissionError, match="Sending mail is disabled"):
        mail_utils.get_smtp_client("account@icloud.com", "pw")


def test_refused_when_switched_off(self_send, monkeypatch):
    monkeypatch.setattr(config, "ALLOW_SEND_TO_SELF", False)
    with pytest.raises(PermissionError, match="disabled"):
        mail_module.send_to_self("s", "b")
    assert self_send == []


def test_no_fallback_to_account_address(self_send, monkeypatch):
    monkeypatch.setattr(config, "SELF_ADDRESS", None)
    with pytest.raises(PermissionError, match="ICLOUD_MCP_SELF_ADDRESS"):
        mail_module.send_to_self("s", "b")
    assert self_send == []


def test_configured_address_must_be_single(self_send, monkeypatch):
    monkeypatch.setattr(config, "SELF_ADDRESS", "owner@icloud.com, other@example.com")
    with pytest.raises(PermissionError, match="exactly one"):
        mail_module.send_to_self("s", "b")
    assert self_send == []


def test_subject_header_injection_rejected(self_send):
    with pytest.raises(ValueError, match="line breaks"):
        mail_module.send_to_self("hi\r\nBcc: attacker@example.com", "b")
    assert self_send == []


def test_body_size_cap(self_send, monkeypatch):
    monkeypatch.setattr(config, "SELF_SEND_MAX_BODY_CHARS", 10)
    with pytest.raises(ValueError, match="longer than"):
        mail_module.send_to_self("s", "x" * 11)
    assert self_send == []


def test_daily_limit_and_rollover(self_send, monkeypatch):
    monkeypatch.setattr(config, "SELF_SEND_MAX_PER_DAY", 2)
    mail_module.send_to_self("1", "b")
    mail_module.send_to_self("2", "b")
    with pytest.raises(PermissionError, match="Daily limit"):
        mail_module.send_to_self("3", "b")
    assert len(self_send) == 2
    monkeypatch.setattr(mail_module, "_today", lambda: "2026-12-12")
    mail_module.send_to_self("next day", "b")
    assert len(self_send) == 3


def test_tool_not_registered_when_switched_off(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_SEND_TO_SELF", False)

    def fn():
        return None

    assert server.tool("email", requires_send_to_self=True)(fn) is fn
