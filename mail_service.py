"""Shared IMAP, message preview and SMTP operations for the CLI and MCP."""

import base64
import email
import email.policy
import imaplib
import os
import re
import smtplib
import ssl
import sys
from contextlib import contextmanager, suppress
from email.errors import HeaderParseError
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path

from mail_config import load_config
from mail_templates import compose


def tls_context():
    # Some LibreSSL builds ignore OpenSSL's certificate environment variables.
    cafile = os.environ.get("SSL_CERT_FILE") or None
    capath = os.environ.get("SSL_CERT_DIR") or None
    if cafile or capath:
        return ssl.create_default_context(cafile=cafile, capath=capath)
    ctx = ssl.create_default_context()
    # Frozen builds carry their own CA bundle for hosts without OpenSSL roots.
    if getattr(sys, "frozen", False) and not ctx.get_ca_certs():
        ctx.load_verify_locations(cafile=str(Path(__file__).with_name("cacert.pem")))
    return ctx


def imap_connect(cfg):
    conn = imaplib.IMAP4_SSL(
        cfg["MAIL_IMAP_HOST"], cfg["MAIL_IMAP_PORT"], ssl_context=tls_context(), timeout=30
    )
    try:
        conn.login(cfg["MAIL_USER"], cfg["MAIL_PASS"])
    except Exception:
        with suppress(Exception):
            conn.logout()
        raise
    return conn


def _quote(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _mailbox_name(folder):
    if not folder or re.search(r"[\x00-\x1f\x7f]", folder):
        raise ValueError("invalid folder name")
    if folder == "INBOX":
        return folder

    # IMAP4rev1 uses modified UTF-7 for non-ASCII folder names.
    def encode(match):
        raw = match[0].encode("utf-16-be")
        return "&" + base64.b64encode(raw).decode("ascii").rstrip("=").replace("/", ",") + "-"

    return _quote(re.sub(r"[^\x20-\x7e]+", encode, folder.replace("&", "&-")))


@contextmanager
def _mailbox(account, folder):
    mailbox = _mailbox_name(folder)
    cfg = load_config(account, protocol="imap")
    conn = imap_connect(cfg)
    try:
        typ, data = conn.select(mailbox, readonly=True)
        if typ != "OK":
            raise ValueError(f"cannot open folder: {folder}")
        yield conn, cfg, data
    finally:
        with suppress(Exception):
            conn.logout()


def _fetch_headers(conn, uids):
    out = []
    for uid in uids:
        typ, data = conn.uid("fetch", uid, "(FLAGS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
        if typ != "OK" or not data or not isinstance(data[0], tuple):
            continue
        flags, raw = data[0]
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        out.append(
            {
                "uid": uid.decode() if isinstance(uid, bytes) else str(uid),
                "from": str(msg.get("From", "")),
                "subject": str(msg.get("Subject", "(no subject)")),
                "date": str(msg.get("Date", "")),
                "unread": b"\\Seen" not in flags,
            }
        )
    return out


def _search(conn, *criteria):
    typ, data = conn.uid("search", *criteria)
    if typ != "OK":
        raise ValueError("IMAP search failed")
    return data[0].split() if data and data[0] else []


def list_mail(limit=20, unread=False, folder="INBOX", account=None):
    if limit < 1:
        raise ValueError("limit must be positive")
    with _mailbox(account, folder) as (conn, _, _):
        uids = _search(conn, None, "UNSEEN" if unread else "ALL")
        return _fetch_headers(conn, uids[-limit:][::-1])


def read_mail(uid, folder="INBOX", account=None):
    if not re.fullmatch(r"[1-9][0-9]*", str(uid)):
        raise ValueError("uid must be a positive number")
    with _mailbox(account, folder) as (conn, _, _):
        typ, data = conn.uid("fetch", str(uid), "(BODY.PEEK[])")
        if typ != "OK" or not data or not isinstance(data[0], tuple):
            raise ValueError(f"uid {uid} not found in {folder}")
        msg = email.message_from_bytes(data[0][1], policy=email.policy.default)
        part = msg.get_body(preferencelist=("plain", "html"))
        body = ""
        if part is not None:
            try:
                body = part.get_content()
            except (LookupError, UnicodeError):
                body = (part.get_payload(decode=True) or b"").decode(errors="replace")
        return {
            "uid": str(uid),
            "from": str(msg.get("From", "")),
            "to": str(msg.get("To", "")),
            "subject": str(msg.get("Subject", "(no subject)")),
            "date": str(msg.get("Date", "")),
            "body": body.strip(),
            "attachments": [p.get_filename() for p in msg.iter_attachments() if p.get_filename()],
        }


def search_mail(keyword, limit=20, folder="INBOX", account=None):
    if limit < 1:
        raise ValueError("limit must be positive")
    if not keyword or any(c in keyword for c in "\x00\r\n"):
        raise ValueError("keyword must be a non-empty single line")
    with _mailbox(account, folder) as (conn, _, _):
        if keyword.isascii():
            uids = _search(conn, None, "TEXT", _quote(keyword))
        else:
            # imaplib encodes string arguments as ASCII. Use a UTF-8 IMAP literal.
            conn.literal = keyword.encode("utf-8")
            uids = _search(conn, "CHARSET", "UTF-8", "TEXT")
        return _fetch_headers(conn, uids[-limit:][::-1])


def whoami(account=None):
    with _mailbox(account, "INBOX") as (conn, cfg, data):
        total = int(data[0]) if data and data[0] else 0
        return {
            "account": cfg["name"],
            "user": cfg["MAIL_USER"],
            "imap": f"{cfg['MAIL_IMAP_HOST']}:{cfg['MAIL_IMAP_PORT']}",
            "inbox_total": total,
            "unread": len(_search(conn, None, "UNSEEN")),
            "login": "ok",
        }


def _recipients(msg, field, value):
    if not value or any(c in value for c in "\x00\r\n"):
        raise ValueError(f"invalid {field} address")
    try:
        msg[field] = value
        header = msg[field]
        if (
            header.defects
            or not header.addresses
            or not all(a.username and a.domain for a in header.addresses)
        ):
            raise ValueError
    except (ValueError, IndexError, HeaderParseError) as exc:
        raise ValueError(f"invalid {field} address") from exc


def send_mail(
    to, subject=None, body=None, cc=None, account=None, *, template=None, variables=None, dry_run=False
):
    text = compose(subject, body, template, variables)
    cfg = load_config(account, protocol=None if dry_run else "smtp", require_password=not dry_run)
    msg = EmailMessage()
    msg["From"] = cfg["MAIL_USER"]
    _recipients(msg, "To", to)
    if cc is not None:
        _recipients(msg, "Cc", cc)
    msg["Subject"] = text["subject"]
    msg["Date"] = formatdate(localtime=True)
    msg.set_content(text["body"])
    if dry_run:
        return {"dry_run": True, "account": cfg["name"], "from": cfg["MAIL_USER"], "to": to, "cc": cc, **text}

    ctx = tls_context()
    host, port = cfg["MAIL_SMTP_HOST"], cfg["MAIL_SMTP_PORT"]
    starttls = cfg["MAIL_SMTP_MODE"] == "starttls"
    transport = (
        smtplib.SMTP(host, port, timeout=30)
        if starttls
        else smtplib.SMTP_SSL(host, port, context=ctx, timeout=30)
    )
    with transport as smtp:
        if starttls:
            smtp.starttls(context=ctx)
        smtp.login(cfg["MAIL_USER"], cfg["MAIL_PASS"])
        refused = smtp.send_message(msg)
    result = {"account": cfg["name"], "sent_to": to, "subject": text["subject"]}
    if refused:
        result["refused"] = list(refused)
    return result


def error_message(exc):
    """Do not echo untrusted server replies (they can contain login data)."""
    if isinstance(exc, imaplib.IMAP4.error):
        return "IMAP error: check the mailbox settings, service and IMAP/SMTP password"
    if isinstance(exc, smtplib.SMTPException):
        return "SMTP error: check the recipients, server, TLS mode and IMAP/SMTP password"
    if isinstance(exc, UnicodeError):
        return "encoding error: use UTF-8 text and check your mailbox settings"
    if isinstance(exc, (TypeError, ValueError, OSError)):
        return str(exc)
    return "mail operation failed"


MAIL_ERRORS = (TypeError, ValueError, OSError, imaplib.IMAP4.error, HeaderParseError)
