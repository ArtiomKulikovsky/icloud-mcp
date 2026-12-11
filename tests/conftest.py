import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

os.environ.setdefault("ICLOUD_EMAIL", "tester@icloud.com")
os.environ.setdefault("ICLOUD_APP_SPECIFIC_PASSWORD", "aaaa-bbbb-cccc-dddd")
os.environ.setdefault("DEFAULT_TIMEZONE", "Europe/Berlin")
# The existing suite exercises the send paths; tests/test_sending_policy.py covers the
# default (sending disabled) by switching config.ALLOW_SENDING off per test.
os.environ.setdefault("ICLOUD_MCP_ALLOW_SENDING", "true")
# Register email_send_to_self so it can be tested through the MCP protocol.
os.environ.setdefault("ICLOUD_MCP_ALLOW_SEND_TO_SELF", "true")
os.environ.setdefault("ICLOUD_MCP_SELF_ADDRESS", "owner@icloud.com")
