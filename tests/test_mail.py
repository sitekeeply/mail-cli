import imaplib
import os
import smtplib
import ssl
from email.message import EmailMessage
from unittest.mock import ANY, call, patch

from mail_config import save_account
from mail_service import list_mail, read_mail, search_mail, send_mail, tls_context
from mail_templates import save_template
from tests.support import MailTest


class TransportSecurity(MailTest):
    @patch("mail_service.ssl.create_default_context")
    def test_explicit_trust_roots_take_precedence(self, create):
        with patch.dict(os.environ, {"SSL_CERT_FILE": "/custom/ca.pem", "SSL_CERT_DIR": ""}):
            tls_context()
        create.assert_called_once_with(cafile="/custom/ca.pem", capath=None)
        create.return_value.load_verify_locations.assert_not_called()

    @patch("mail_service.ssl.create_default_context")
    def test_frozen_program_uses_its_ca_bundle_if_system_has_no_roots(self, create):
        create.return_value.get_ca_certs.return_value = []
        with (
            patch("mail_service.sys.frozen", True, create=True),
            patch.dict(os.environ, {"SSL_CERT_FILE": "", "SSL_CERT_DIR": ""}),
        ):
            tls_context()
        load = create.return_value.load_verify_locations
        load.assert_called_once()
        self.assertTrue(load.call_args.kwargs["cafile"].endswith("cacert.pem"))


class Inbox(MailTest):
    def setUp(self):
        super().setUp()
        save_account(
            "old", user="old@example.com", password="old-pass", imap_host="imap.example.com", imap_port=993
        )
        save_account(
            "work",
            user="work@example.net",
            password="work-pass",
            imap_host="imap.example.net",
            imap_port=1993,
        )
        imap = patch("mail_service.imaplib.IMAP4_SSL")
        self.factory = imap.start()
        self.addCleanup(imap.stop)
        self.conn = self.factory.return_value
        self.conn.select.return_value = "OK", [b"8"]

    def test_whoami_and_alias(self):
        self.conn.uid.return_value = "OK", [b"10 20"]
        info = self.cli_json("whoami", "-a", "work")
        self.assertEqual(
            info,
            {
                "account": "work",
                "user": "work@example.net",
                "login": "ok",
                "inbox_total": 8,
                "unread": 2,
                "imap": "imap.example.net:1993",
            },
        )
        self.factory.assert_called_once_with("imap.example.net", 1993, ssl_context=ANY, timeout=30)
        self.conn.login.assert_called_once_with("work@example.net", "work-pass")
        self.conn.select.assert_called_once_with("INBOX", readonly=True)
        self.conn.logout.assert_called_once_with()
        self.assertIn("login ok", self.cli("test"))

    def test_unread_list_peek_and_limit(self):
        headers = b"From: Name <a@example.com>\r\nSubject: =?UTF-8?b?5L2g5aW9?=\r\n\r\n"
        self.conn.uid.side_effect = [
            ("OK", [b"3 6 8 9"]),
            ("OK", [(b"9 FLAGS ()", headers)]),
            ("OK", [(b"8 FLAGS (\\Seen)", headers)]),
        ]
        result = list_mail(limit=2, unread=True, account="work")
        self.assertEqual([r["uid"] for r in result], ["9", "8"])
        self.assertEqual(result[0]["subject"], "你好")
        self.assertTrue(result[0]["unread"])
        self.assertFalse(result[1]["unread"])
        self.assertEqual(self.conn.uid.call_args_list[0], call("search", None, "UNSEEN"))
        for request in self.conn.uid.call_args_list[1:]:
            self.assertIn("BODY.PEEK[HEADER.FIELDS", request.args[2])

    def test_read_no_seen_with_attachment(self):
        message = EmailMessage()
        message["From"] = "from@example.net"
        message["Subject"] = "中文邮件"
        message.set_content("消息正文")
        message.add_alternative("<p>HTML</p>", subtype="html")
        message.add_attachment(b"data", maintype="text", subtype="plain", filename="数据.txt")
        self.conn.uid.return_value = "OK", [(b"4 BODY[]", message.as_bytes())]
        result = read_mail("4", folder="Sent Items", account="work")
        self.assertEqual(result["body"], "消息正文")
        self.assertEqual(result["attachments"], ["数据.txt"])
        self.assertEqual(result["subject"], "中文邮件")
        self.conn.select.assert_called_once_with('"Sent Items"', readonly=True)
        self.conn.uid.assert_called_once_with("fetch", "4", "(BODY.PEEK[])")

    def test_search_ascii_and_utf8(self):
        self.conn.uid.return_value = "OK", [b""]
        self.assertEqual(search_mail('a"b\\c'), [])
        self.conn.uid.assert_called_with("search", None, "TEXT", '"a\\"b\\\\c"')
        self.assertEqual(search_mail("会议", folder="收件箱"), [])
        self.assertEqual(self.conn.literal, "会议".encode())
        self.conn.uid.assert_called_with("search", "CHARSET", "UTF-8", "TEXT")
        self.conn.select.assert_called_with('"&ZTZO9nux-"', readonly=True)

    def test_reject_invalid_requests_before_login(self):
        for run in (
            lambda: list_mail(limit=0),
            lambda: search_mail("foo", limit=-1),
            lambda: read_mail("1:*"),
            lambda: read_mail("1\r\n2"),
            lambda: list_mail(folder="x\r\ny"),
            lambda: search_mail("x\n"),
        ):
            with self.assertRaises(ValueError):
                run()
        self.factory.assert_not_called()

    def test_missing_uid_login_and_folder_errors(self):
        self.conn.uid.return_value = "OK", [None]
        self.assertIn("not found", self.cli("read", "999", status=1))
        self.conn.select.return_value = "NO", []
        self.assertIn("cannot open", self.cli("list", status=1))
        self.conn.login.side_effect = imaplib.IMAP4.error("login old-pass failed")
        error = self.cli("test", status=1)
        self.assertIn("IMAP", error)
        self.assertNotIn("old-pass", error)
        self.assertEqual(self.conn.logout.call_count, 3)


class Outbox(MailTest):
    def setUp(self):
        super().setUp()
        save_account(
            "main",
            user="me@example.org",
            password="base-secret",
            smtp_host="smtp.example.org",
            smtp_port=465,
            smtp_mode="ssl",
        )
        save_account(
            "work",
            user="work@example.net",
            password="work-secret",
            smtp_mode="starttls",
            smtp_host="mail.example.net",
            smtp_port=587,
        )

    @patch("mail_service.smtplib.SMTP_SSL")
    def test_plain_message_ssl(self, transport):
        smtp = transport.return_value.__enter__.return_value
        smtp.send_message.return_value = {}
        result = self.cli_json(
            "send",
            "--to",
            "r@example.org",
            "--cc",
            "b@example.org",
            "--subject",
            "你好",
            "--body-file",
            "-",
            stdin="正文",
        )
        transport.assert_called_once_with("smtp.example.org", 465, context=ANY, timeout=30)
        self.assertEqual(transport.call_args.kwargs["context"].verify_mode, ssl.CERT_REQUIRED)
        smtp.login.assert_called_once_with("me@example.org", "base-secret")
        msg = smtp.send_message.call_args.args[0]
        self.assertEqual(str(msg["From"]), "me@example.org")
        self.assertEqual(str(msg["Cc"]), "b@example.org")
        self.assertEqual(msg.get_content().strip(), "正文")
        self.assertEqual(result["sent_to"], "r@example.org")
        self.assertEqual(result["subject"], "你好")

    @patch("mail_service.smtplib.SMTP")
    def test_template_uses_starttls_before_authentication(self, transport):
        save_template("invite", subject="Hi {{name}}", body="Join {{name}}.")
        smtp = transport.return_value.__enter__.return_value
        smtp.send_message.return_value = {}
        result = self.cli_json(
            "--account", "work", "send", "--to", "r@example.org", "--template", "invite", "--var", "name=Bob"
        )
        self.assertEqual(result["account"], "work")
        transport.assert_called_once_with("mail.example.net", 587, timeout=30)
        self.assertEqual(
            smtp.method_calls,
            [
                call.starttls(context=ANY),
                call.login("work@example.net", "work-secret"),
                call.send_message(ANY),
            ],
        )
        msg = smtp.send_message.call_args.args[0]
        self.assertEqual(str(msg["From"]), "work@example.net")
        self.assertEqual(str(msg["Subject"]), "Hi Bob")
        self.assertEqual(msg.get_content().strip(), "Join Bob.")

    @patch("mail_service.smtplib.SMTP_SSL")
    def test_smtp_failure_and_partial_delivery(self, transport):
        smtp = transport.return_value.__enter__.return_value
        smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b"base-secret")
        error = self.cli("send", "--to", "r@example.com", "--subject", "s", "--body", "b", status=1)
        self.assertIn("SMTP", error)
        self.assertNotIn("base-secret", error)
        smtp.send_message.assert_not_called()
        smtp.login.side_effect = None
        smtp.send_message.return_value = {"x@example.org": (550, b"failed")}
        status = send_mail("a@example.org, x@example.org", "test", "text")
        self.assertEqual(status["refused"], ["x@example.org"])
