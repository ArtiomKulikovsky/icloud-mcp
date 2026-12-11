"""email_send_to_self through the MCP protocol (needs the real fastmcp package)."""

import asyncio

from fastmcp import Client

from icloud_mcp import mail as mail_module
from icloud_mcp import server


async def _tools():
    async with Client(server.mcp) as client:
        return {t.name: t for t in await client.list_tools()}


def test_tool_schema_has_no_recipient_fields():
    tool = asyncio.run(_tools())["email_send_to_self"]
    assert set(tool.input_schema.get("properties", {})) == {"subject", "body"}
    assert tool.annotations.destructive_hint is False


def test_extra_recipient_arguments_are_rejected(monkeypatch):
    sent = []

    class FakeSMTP:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def send_message(self, msg, from_addr, to_addrs):
            sent.append(list(to_addrs))

    monkeypatch.setattr(mail_module, "open_smtp_client", lambda u, p: FakeSMTP())
    mail_module._reset_self_send_counter()

    async def call(args):
        async with Client(server.mcp) as client:
            return await client.call_tool("email_send_to_self", args, raise_on_error=False)

    bad = asyncio.run(call({"subject": "s", "body": "b", "to": "attacker@example.com"}))
    assert bad.is_error
    assert sent == []

    ok = asyncio.run(call({"subject": "s", "body": "b"}))
    assert not ok.is_error
    assert sent == [["owner@icloud.com"]]
    mail_module._reset_self_send_counter()
