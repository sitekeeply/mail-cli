import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import mail_mcp
from mail_config import VERSION, list_accounts, load_config, save_account, show_account
from mail_templates import list_templates, save_template
from tests.support import MailTest


class MCP(MailTest):
    def setUp(self):
        super().setUp()
        self.server = mail_mcp.Server()
        save_account(
            "work",
            user="work@example.net",
            password="private-work",
            smtp_host="smtp.example.net",
            smtp_mode="ssl",
            smtp_port=465,
        )
        save_account(
            "personal",
            user="home@example.net",
            password="private-home",
            imap_host="imap.example.net",
            imap_port=993,
            smtp_host="out.example.net",
            smtp_mode="ssl",
            smtp_port=1465,
        )
        save_template("review", subject="Review {{project}}", body="检查 {{project}}")

    def request(self, name, arguments, *, server=None, fails=False):
        server = server or self.server
        reply = server.handle(
            {
                "jsonrpc": "2.0",
                "id": 15,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            }
        )
        self.assertEqual(reply["id"], 15)
        self.assertNotIn("private-work", str(reply))
        self.assertNotIn("private-home", str(reply))
        result = reply["result"]
        self.assertEqual(result["isError"], fails, result)
        text = result["content"][0]["text"]
        return text if fails else json.loads(text)

    def test_default_tools_read_only_and_preview(self):
        tools = self.server.handle({"id": 1, "method": "tools/list"})["result"]["tools"]
        self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in tools))
        self.assertEqual(
            {t["name"] for t in tools},
            {
                "mail_account_list",
                "mail_account_show",
                "mail_whoami",
                "mail_list",
                "mail_read",
                "mail_search",
                "mail_template_list",
                "mail_template_show",
                "mail_template_render",
                "mail_preview",
            },
        )
        self.assertEqual(len(self.request("mail_account_list", {})), 2)
        self.assertEqual(self.request("mail_template_list", {})[0]["name"], "review")
        self.assertEqual(self.request("mail_template_show", {"name": "review"})["variables"], ["project"])
        variables = {"project": "测试项目"}
        self.assertEqual(
            self.request("mail_template_render", {"name": "review", "variables": variables}),
            {"subject": "Review 测试项目", "body": "检查 测试项目"},
        )
        preview = self.request(
            "mail_preview",
            {"account": "personal", "to": "test@example.net", "template": "review", "variables": variables},
        )
        self.assertTrue(preview["dry_run"])
        self.assertEqual(preview["from"], "home@example.net")
        self.assertEqual(preview["subject"], "Review 测试项目")
        for tool in ("mail_send", "mail_template_remove", "mail_account_use", "unknown"):
            self.request(tool, {"name": "personal", "confirm": True}, fails=True)

    def test_bad_calls_never_bypass_validation_or_kill_server(self):
        for name, args in (
            ("mail_list", {"limit": 0}),
            ("mail_list", {"limit": True}),
            ("mail_list", {"unread": "false"}),
            ("mail_read", {}),
            ("mail_list", []),
            ("mail_template_render", {"name": "review", "variables": {"project": 1}}),
            ("mail_preview", {"to": "x@example.org", "dry_run": False}),
            ("mail_preview", {"to": "x@example.org", "body_file": "/etc/passwd"}),
            ("mail_preview", {"to": "x@example.org", "subject": "Hi", "body": 2}),
            ("mail_account_list", {"allow_send": True}),
        ):
            self.request(name, args, fails=True)
        self.assertEqual(self.request("mail_account_show", {})["name"], "work")

    @patch("mail_service.imaplib.IMAP4_SSL")
    def test_mail_calls_use_selected_account(self, factory):
        conn = factory.return_value
        conn.select.return_value = ("OK", [b"42"])
        conn.uid.return_value = ("OK", [b""])
        for name, options in (
            ("mail_whoami", {}),
            ("mail_list", {"limit": 1}),
            ("mail_search", {"keyword": "活动"}),
        ):
            self.request(name, {"account": "personal", **options})
            conn.login.assert_called_with("home@example.net", "private-home")
            conn.select.assert_called_with("INBOX", readonly=True)
        conn.uid.return_value = ("OK", [None])
        self.request("mail_read", {"account": "personal", "uid": "1"}, fails=True)
        conn.uid.assert_called_with("fetch", "1", "(BODY.PEEK[])")
        self.assertEqual(self.request("mail_account_show", {})["name"], "work")

    @patch("mail_service.smtplib.SMTP_SSL")
    def test_pinned_account_and_opt_in_send(self, factory):
        smtp = factory.return_value.__enter__.return_value
        smtp.send_message.return_value = {}
        pinned = mail_mcp.Server(account="personal", allow_send=True, allow_manage=True)
        accounts = self.request("mail_account_list", {}, server=pinned)
        self.assertEqual([a["name"] for a in accounts], ["personal"])
        self.assertNotIn("mail_account_use", pinned.tools)
        self.assertNotIn("mail_account_remove", pinned.tools)
        self.request("mail_account_show", {"account": "work"}, server=pinned, fails=True)
        payload = {"to": "review@example.org", "template": "review", "variables": {"project": "X"}}
        for extra in (
            {},
            {"confirm": False},
            {"confirm": 1},
            {"confirm": "true"},
            {"confirm": True, "account": "work"},
            {"confirm": True, "dry_run": False},
        ):
            self.request("mail_send", {**payload, **extra}, server=pinned, fails=True)
        factory.assert_not_called()
        result = self.request("mail_send", {**payload, "confirm": True}, server=pinned)
        self.assertEqual(result["account"], "personal")
        smtp.login.assert_called_once_with("home@example.net", "private-home")
        smtp.send_message.assert_called_once()
        self.assertEqual(str(smtp.send_message.call_args.args[0]["Subject"]), "Review X")
        self.assertNotIn("mail_template_add", mail_mcp.Server(allow_send=True).tools)

    def test_opt_in_management(self):
        self.server = mail_mcp.Server(allow_manage=True)
        self.assertNotIn("mail_send", self.server.tools)
        self.request("mail_account_use", {"name": "personal"})
        self.assertEqual(show_account()["name"], "personal")
        profile = {"name": "bot", "user": "bot@example.com", "password_env": "MAIL_CLI_PASSWORD_BOT"}
        for extra in (
            {"password_env": "UNRELATED_SECRET"},
            {"password": "bad"},
            {"imap_host": "other.example.org"},
        ):
            self.request("mail_account_add", {**profile, **extra}, fails=True)
        saved = self.request("mail_account_add", profile)
        self.assertNotIn("imap_host", saved)
        self.assertNotIn("smtp_host", saved)
        os.environ["MAIL_CLI_PASSWORD_BOT"] = "only-via-environment"
        self.assertEqual(load_config("bot")["MAIL_PASS"], "only-via-environment")
        self.request("mail_account_update", {"name": "bot", "user": "new@example.com"})
        self.assertEqual(show_account("bot")["user"], "new@example.com")
        self.request("mail_account_remove", {"name": "bot"}, fails=True)
        self.request("mail_account_remove", {"name": "bot", "confirm": True})
        self.assertEqual(len(list_accounts()), 2)
        self.request("mail_template_add", {"name": "note", "subject": "{{title}}", "body": "abc"})
        self.request("mail_template_update", {"name": "note", "body": "xyz"})
        self.assertEqual(self.request("mail_template_show", {"name": "note"})["body"], "xyz")
        self.request("mail_template_remove", {"name": "note", "confirm": False}, fails=True)
        self.request("mail_template_remove", {"name": "note", "confirm": True})
        self.assertEqual(len(list_templates()), 1)

    def test_managed_hosts_are_explicit_and_restricted(self):
        self.server = mail_mcp.Server(allow_manage=True, allow_host=["in.example.org", "out.example.org"])
        profile = {
            "name": "bot",
            "user": "bot@example.org",
            "password_env": "MAIL_CLI_PASSWORD_BOT",
            "imap_host": "in.example.org",
            "imap_port": 1993,
            "smtp_host": "out.example.org",
            "smtp_port": 1587,
            "smtp_mode": "starttls",
        }
        saved = self.request("mail_account_add", profile)
        self.assertEqual(saved["imap_host"], "in.example.org")
        self.assertEqual(saved["smtp_port"], 1587)
        for change in ({"imap_host": "unknown.example.org"}, {"smtp_mode": "plain"}, {"imap_port": 65536}):
            self.request("mail_account_update", {"name": "bot", **change}, fails=True)
        self.assertEqual(show_account("bot"), saved)

    @patch("mail_service.smtplib.SMTP_SSL")
    def test_partial_delivery_reports_failure_without_retry(self, factory):
        smtp = factory.return_value.__enter__.return_value
        smtp.send_message.return_value = {"bad@example.com": (550, b"rejected")}
        text = self.request(
            "mail_send",
            {"to": "ok@example.com,bad@example.com", "subject": "s", "body": "b", "confirm": True},
            server=mail_mcp.Server(allow_send=True),
            fails=True,
        )
        self.assertEqual(json.loads(text)["refused"], ["bad@example.com"])
        smtp.send_message.assert_called_once()

    def test_notifications_do_not_invoke_tools(self):
        allowed = mail_mcp.Server(allow_manage=True)
        req = {
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {"name": "mail_account_use", "arguments": {"name": "personal"}},
        }
        self.assertIsNone(allowed.handle(req))
        self.assertIn("error", allowed.handle({**req, "id": None}))
        self.assertEqual(show_account()["name"], "work")

    def test_stdio_roundtrip_after_invalid_requests(self):
        inputs = [
            {"jsonrpc": "2.0", "method": "initialize", "params": {"protocolVersion": "2024-11-05"}, "id": 0},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {
                "jsonrpc": "2.0",
                "method": "tools/call",
                "id": 1,
                "params": {"name": "mail_template_render", "arguments": {"name": "unknown"}},
            },
            {"jsonrpc": "2.0", "method": "ping", "id": 2},
            {
                "jsonrpc": "2.0",
                "method": "tools/call",
                "id": 3,
                "params": {
                    "name": "mail_template_render",
                    "arguments": {"name": "review", "variables": {"project": "排期"}},
                },
            },
        ]
        script = Path(mail_mcp.__file__).resolve()
        result = subprocess.run(
            [sys.executable, script],
            cwd=self.root,
            check=True,
            capture_output=True,
            encoding="utf-8",
            timeout=30,
            input="{\n" + "\n".join(json.dumps(v, ensure_ascii=False) for v in inputs) + "\n",
        )
        self.assertEqual(result.stderr, "")
        malformed, init, failure, ping, render = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(malformed["error"]["code"], -32700)
        self.assertEqual(init["result"]["protocolVersion"], "2024-11-05")
        self.assertEqual(init["result"]["serverInfo"]["version"], VERSION)
        self.assertTrue(failure["result"]["isError"])
        self.assertEqual(ping["result"], {})
        self.assertIn("检查 排期", render["result"]["content"][0]["text"])
