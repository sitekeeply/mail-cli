import json
import os
import stat
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from mail_config import list_accounts, load_config, save_account, show_account
from mail_templates import render_template, save_template, show_template
from tests.support import MailTest


class Accounts(MailTest):
    def test_concurrent_edits_do_not_drop_other_accounts(self):
        def create(name):
            return save_account(name, user=f"{name}@example.com", password_env="DEMO_PASSWORD")

        names = ["sales", "orders", "team", "personal"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(create, names))
        accounts = list_accounts()
        self.assertCountEqual([row["name"] for row in accounts], names)
        self.assertEqual(sum(row["default"] for row in accounts), 1)

    def test_new_user_and_private_local_password(self):
        self.assertEqual(self.cli_json("account", "list"), [])
        self.assertFalse(self.root.exists())
        self.assertIn("no default", self.cli("whoami", status=1))
        result = self.cli_json(
            "account", "add", "work", "--user", "me@example.com", "--password-stdin", stdin="s e=c' ret \n"
        )
        self.assertTrue(result["default"])
        self.assertEqual(load_config()["MAIL_PASS"], "s e=c' ret ")
        self.assertNotIn("MAIL_SMTP_PORT", load_config())
        self.assertNotIn("MAIL_IMAP_HOST", load_config())
        self.assertFalse(any(k.startswith(("imap_", "smtp_")) for k in result))
        self.assertNotIn("s e=c", self.cli("account", "show"))
        self.assertNotIn("s e=c", self.cli("account", "list", "--json"))
        self.assertNotIn("s e=c", str(result))
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(self.root.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((self.root / "accounts.json").stat().st_mode), 0o600)

    def test_legacy_env_and_explicit_selection(self):
        self.root.mkdir()
        (self.root / "env").write_text(
            "# old settings\nMAIL_USER='old@example.org'\nMAIL_PASS=\"old=secret\"\n"
            "MAIL_IMAP_HOST=imap.example.org\nMAIL_SMTP_MODE=starttls\nMAIL_SMTP_PORT=587\n",
            encoding="utf-8",
        )
        self.assertEqual(load_config()["MAIL_PASS"], "old=secret")
        os.environ.update(MAIL_PASS="password-from-environment", MAIL_USER="legacy@example.net")
        self.assertEqual(load_config()["MAIL_PASS"], "password-from-environment")
        self.assertEqual(load_config()["MAIL_USER"], "legacy@example.net")
        self.assertEqual(load_config()["MAIL_SMTP_PORT"], 587)
        save_account("work", user="office@example.com", password="work-secret")
        self.assertEqual(show_account()["name"], "legacy")
        self.cli("account", "use", "work")
        self.assertEqual(load_config()["MAIL_PASS"], "work-secret")
        self.assertNotIn("MAIL_IMAP_HOST", load_config())
        self.assertNotIn("MAIL_SMTP_MODE", load_config())
        os.environ["MAIL_ACCOUNT"] = "legacy"
        self.assertEqual(show_account()["name"], "legacy")
        self.assertEqual(self.cli_json("-a", "work", "account", "show")["name"], "work")
        self.assertEqual(load_config("work")["MAIL_USER"], "office@example.com")
        self.assertIn("unknown account", self.cli("whoami", "--account", "missing", status=1))
        self.assertIn("legacy", self.cli("account", "remove", "legacy", status=1))

    def test_env_reference_never_falls_back_to_legacy_password(self):
        os.environ.update(MAIL_PASS="legacy-password", MAIL_USER="legacy@example.com")
        self.cli(
            "account",
            "add",
            "test",
            "--user",
            "dev@example.org",
            "--password-env",
            "MAIL_CLI_PASSWORD_TEST",
            "--default",
            "--imap-host",
            "imap.test",
            "--smtp-host",
            "smtp.test",
            "--imap-port",
            "1993",
            "--smtp-mode",
            "starttls",
        )
        account = show_account()
        self.assertNotIn("smtp_port", account)
        self.assertEqual(account["imap_port"], 1993)
        self.assertEqual(account["imap_host"], "imap.test")
        self.assertEqual(account["smtp_host"], "smtp.test")
        self.assertIn("missing IMAP/SMTP password", self.cli("whoami", status=1))
        os.environ["MAIL_CLI_PASSWORD_TEST"] = "dynamic-secret"
        self.assertEqual(load_config()["MAIL_PASS"], "dynamic-secret")
        config_text = (self.root / "accounts.json").read_text(encoding="utf-8")
        self.assertNotIn("dynamic-secret", config_text)
        self.assertNotIn("legacy-password", config_text)
        self.cli(
            "account",
            "update",
            "test",
            "--smtp-mode",
            "ssl",
            "--smtp-port",
            "465",
            "--password-stdin",
            stdin="next-secret\n",
        )
        self.assertEqual(load_config()["MAIL_PASS"], "next-secret")
        self.assertEqual(load_config()["MAIL_SMTP_MODE"], "ssl")
        self.assertNotIn("MAIL_PASS_ENV", load_config())
        self.cli("account", "update", "test", "--password-env", "MAIL_CLI_PASSWORD_TEST")
        self.assertNotIn("next-secret", (self.root / "accounts.json").read_text(encoding="utf-8"))

    def test_add_duplicate_update_delete_and_choose_again(self):
        for name in ("main", "backup"):
            self.cli(
                "account",
                "add",
                name,
                "--user",
                name + "@example.com",
                "--password-stdin",
                stdin=name + "-pass\n",
            )
        self.assertEqual(show_account()["name"], "main")
        self.assertIn(
            "already exists",
            self.cli(
                "account", "add", "main", "--user", "o@example.com", "--password-env", "MISSING", status=1
            ),
        )
        self.assertEqual(load_config()["MAIL_PASS"], "main-pass")
        self.cli("account", "update", "backup", "--default", "--smtp-port", "587")
        self.assertEqual(show_account()["name"], "backup")
        self.assertNotIn("MAIL_SMTP_MODE", load_config())
        self.cli("account", "remove", "backup")
        self.assertIn("no default", self.cli("account", "show", status=1))
        self.assertEqual(self.cli_json("account", "show", "main")["user"], "main@example.com")
        self.cli("account", "use", "main")
        self.assertEqual(show_account()["name"], "main")

    def test_invalid_profile_never_overwrites_good_file(self):
        save_account("original", user="test@example.net", password="private")
        path = self.root / "accounts.json"
        before = path.read_bytes()
        for change in (
            {"smtp_mode": "none"},
            {"imap_port": 0},
            {"smtp_port": 65536},
            {"user": "bad@"},
            {"user": "nobody"},
            {"password": ""},
            {"password_env": "a space"},
            {"imap_host": "h\nbad"},
        ):
            with self.subTest(setting=list(change)):
                with self.assertRaises(ValueError):
                    save_account("original", update=True, **change)
                self.assertEqual(path.read_bytes(), before)
        for name in ("../test", "bad/path", "legacy", ".hidden"):
            with self.assertRaises(ValueError):
                save_account(name, user="test@example.net", password="secret")
        with patch("mail_config.os.replace", side_effect=OSError("write failed")), self.assertRaises(OSError):
            save_account("original", update=True, user="update@example.net")
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.root.glob(".accounts.json.*")), [])

    def test_no_implicit_mail_servers_or_tls_modes(self):
        save_account("blank", user="me@example.com", password="test")
        stored = json.loads((self.root / "accounts.json").read_text())["accounts"]["blank"]
        self.assertEqual(set(stored), {"MAIL_USER", "MAIL_PASS"})
        with patch("mail_service.imap_connect") as imap, patch("mail_service.smtplib.SMTP_SSL") as smtp:
            error = self.cli("whoami", status=1)
            self.assertIn("--imap-host", error)
            self.assertIn("--imap-port", error)
            self.cli("account", "update", "blank", "--smtp-host", "out.example.org", "--smtp-port", "587")
            error = self.cli("send", "--to", "other@example.com", "--subject", "a", "--body", "b", status=1)
            self.assertIn("--smtp-mode", error)
            self.cli("account", "update", "blank", "--smtp-mode", "ssl")
            self.assertEqual(show_account()["smtp_port"], 587)
            imap.assert_not_called()
            smtp.assert_not_called()

    def test_legacy_missing_settings_fail_before_network(self):
        self.root.mkdir()
        (self.root / "env").write_text("MAIL_USER=old@example.org\nMAIL_PASS=old\nMAIL_IMAP_HOST=\n")
        self.assertIn("MAIL_IMAP_HOST", self.cli("list", status=1))
        error = self.cli("send", "--to", "other@example.com", "--subject", "a", "--body", "b", status=1)
        self.assertIn("MAIL_SMTP_HOST", error)
        self.assertIn("MAIL_SMTP_MODE", error)

    def test_corrupt_file_and_noninteractive_password_errors(self):
        self.assertIn(
            "--password-stdin", self.cli("account", "add", "a", "--user", "a@example.com", status=1)
        )
        self.root.mkdir()
        path = self.root / "accounts.json"
        path.write_text("{broken", encoding="utf-8")
        self.assertIn("invalid JSON", self.cli("account", "list", status=1))
        self.assertEqual(path.read_text(encoding="utf-8"), "{broken")


class Templates(MailTest):
    def test_full_lifecycle_utf8_and_multiline(self):
        saved = self.cli_json(
            "template",
            "add",
            "周报",
            "--subject",
            "[{{ week }}] {{姓名}}",
            "--body-file",
            "-",
            stdin="{{姓名}}，好！\n本周{{week}}，链接 {{url}}\n",
        )
        self.assertEqual(saved["variables"], ["url", "week", "姓名"])
        self.assertEqual(self.cli_json("template", "show", "周报"), saved)
        self.assertNotIn("body", self.cli_json("template", "list")[0])
        result = self.cli_json(
            "template",
            "render",
            "周报",
            "--var",
            "week=42",
            "--var",
            "姓名=小明",
            "--var",
            "url=https://example.net/?a=b",
        )
        self.assertEqual(result["subject"], "[42] 小明")
        self.assertEqual(result["body"], "小明，好！\n本周42，链接 https://example.net/?a=b\n")
        body = self.root / "body.txt"
        body.write_text("正文 {{week}}", encoding="utf-8-sig")
        self.cli("template", "update", "周报", "--body-file", str(body))
        self.assertEqual(show_template("周报")["subject"], saved["subject"])
        self.assertEqual(show_template("周报")["body"], "正文 {{week}}")
        self.assertIn(
            "already exists",
            self.cli("template", "add", "周报", "--subject", "new", "--body", "new", status=1),
        )
        self.cli("template", "remove", "周报")
        self.assertEqual(self.cli_json("template", "list"), [])
        self.assertIn("unknown template", self.cli("template", "render", "周报", status=1))

    def test_strict_placeholders_and_single_pass(self):
        save_template("t", subject="Hello {{name}}", body="{{name}} + {{other}}")
        self.assertEqual(render_template("t", {"name": "{{other}}", "other": "ok"})["body"], "{{other}} + ok")
        for values in (
            {},
            {"name": "yes", "other": "yes", "extra": ""},
            {"name": "foo\r\nBcc: bad@invalid", "other": "yes"},
        ):
            with self.assertRaises(ValueError):
                render_template("t", values)
        for args in (("name",), ("name=foo", "name=bar")):
            self.assertIn(
                "--var",
                self.cli("template", "render", "t", *(v for a in args for v in ("--var", a)), status=1),
            )
        for invalid in ("{{unclosed", "{{}}", "{{ shell() }}", "}}"):
            with self.assertRaises(ValueError):
                save_template("t", subject=invalid, update=True)
        self.assertEqual(show_template("t")["subject"], "Hello {{name}}")

    def test_preview_no_credentials_or_connection(self):
        save_account("personal", user="me@example.com", password_env="MISSING")
        save_account("work", user="w@example.com", password_env="MISSING")
        save_template("hi", subject="Hi {{name}}", body="你好 {{name}}")
        result = self.cli_json(
            "send",
            "--account",
            "work",
            "--dry-run",
            "--to",
            "t@example.com",
            "--cc",
            "cc@example.com",
            "--template",
            "hi",
            "--var",
            "name=Bob",
        )
        self.assertEqual(
            result,
            {
                "account": "work",
                "dry_run": True,
                "from": "w@example.com",
                "to": "t@example.com",
                "cc": "cc@example.com",
                "subject": "Hi Bob",
                "body": "你好 Bob",
            },
        )
        manual = json.loads(
            self.cli(
                "send",
                "--json",
                "--dry-run",
                "--subject",
                "Test",
                "--body-file",
                "-",
                "--to",
                "t@example.com",
                stdin="Plain\ntext",
            )
        )
        self.assertEqual(manual["account"], "personal")
        self.assertEqual(manual["body"], "Plain\ntext")

    def test_bad_send_never_connects(self):
        save_account(
            "a",
            user="a@example.com",
            password="test",
            smtp_host="smtp.example.com",
            smtp_port=465,
            smtp_mode="ssl",
        )
        save_template("t", subject="Hi {{name}}", body="Hello")
        for options in (
            (),
            ("--subject", "Hi"),
            ("--body", "Hi"),
            ("--template", "t"),
            ("--template", "t", "--body", "foo"),
            ("--subject", "s", "--body", "b", "--var", "name=Alice"),
            ("--subject", "s\nBcc: bad", "--body", "foo"),
        ):
            self.cli("send", "--to", "r@example.com", *options, status=1)
        for address in ("none", "bad@", "ok@example.org\r\nBcc: b@example.com"):
            self.cli("send", "--subject", "s", "--body", "b", "--to", address, status=1)
