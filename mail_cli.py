#!/usr/bin/env python3
"""mail-cli: small CLI for a Feishu mailbox via IMAP/SMTP.

Stdlib only. Credentials come from an env file (never hardcode):
  ~/.config/mail-cli/env   (preferred)
  /etc/mail-cli.env        (fallback)
Keys: MAIL_USER, MAIL_PASS (the IMAP/SMTP password from Feishu admin),
optional MAIL_IMAP_HOST/PORT, MAIL_SMTP_HOST/PORT, MAIL_SMTP_MODE (ssl|starttls).
Real environment variables override the file.
"""
import argparse
import email
import email.policy
import imaplib
import json
import os
import smtplib
import ssl
import sys
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import formatdate, parseaddr

ENV_PATHS = [
    os.path.expanduser("~/.config/mail-cli/env"),
    "/etc/mail-cli.env",
]
DEFAULTS = {
    "MAIL_USER": "",
    "MAIL_IMAP_HOST": "imap.feishu.cn",
    "MAIL_IMAP_PORT": "993",
    "MAIL_SMTP_HOST": "smtp.feishu.cn",
    "MAIL_SMTP_PORT": "465",
    "MAIL_SMTP_MODE": "ssl",  # ssl (465) | starttls (587)
}


def load_config():
    cfg = dict(DEFAULTS)
    for path in ENV_PATHS:
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    cfg[k.strip()] = v.strip().strip('"').strip("'")
            break
    for k in list(cfg) + ["MAIL_PASS"]:
        if os.environ.get(k):
            cfg[k] = os.environ[k]
    if not cfg.get("MAIL_USER") or not cfg.get("MAIL_PASS") or cfg["MAIL_PASS"].startswith("REPLACE_WITH"):
        sys.exit(
            "MAIL_PASS not set. Create ~/.config/mail-cli/env "
            "(see env.example) with MAIL_USER and MAIL_PASS "
            "(Feishu IMAP/SMTP password). chmod 600 it."
        )
    return cfg


def imap_connect(cfg):
    ctx = ssl.create_default_context()
    conn = imaplib.IMAP4_SSL(cfg["MAIL_IMAP_HOST"], int(cfg["MAIL_IMAP_PORT"]),
                             ssl_context=ctx, timeout=30)
    conn.login(cfg["MAIL_USER"], cfg["MAIL_PASS"])
    return conn


def _decode(value):
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def _fetch_headers(conn, uids):
    out = []
    for uid in uids:
        typ, data = conn.uid(
            "fetch", uid,
            "(FLAGS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
        if typ != "OK" or not data or data[0] is None:
            continue
        raw = data[0][1] if isinstance(data[0], tuple) else b""
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        flags = data[0][0].decode(errors="ignore") if isinstance(data[0], tuple) else ""
        out.append({
            "uid": uid.decode() if isinstance(uid, bytes) else str(uid),
            "from": _decode(str(msg.get("From", ""))),
            "subject": _decode(str(msg.get("Subject", "(no subject)"))),
            "date": str(msg.get("Date", "")),
            "unread": "\\Seen" not in flags,
        })
    return out


def list_mail(limit=20, unread=False, folder="INBOX"):
    cfg = load_config()
    conn = imap_connect(cfg)
    try:
        conn.select(folder, readonly=True)
        typ, data = conn.uid("search", None, "UNSEEN" if unread else "ALL")
        if typ != "OK":
            return []
        uids = data[0].split() if data and data[0] else []
        uids = uids[-limit:][::-1]  # newest first
        return _fetch_headers(conn, uids)
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def read_mail(uid, folder="INBOX"):
    cfg = load_config()
    conn = imap_connect(cfg)
    try:
        conn.select(folder, readonly=True)
        typ, data = conn.uid("fetch", str(uid), "(BODY.PEEK[])")
        if typ != "OK" or not data or data[0] is None:
            raise SystemExit(f"uid {uid} not found in {folder}")
        raw = data[0][1]
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        body = ""
        if msg.is_multipart():
            part = msg.get_body(preferencelist=("plain", "html"))
            if part is not None:
                body = part.get_content()
        else:
            try:
                body = msg.get_content()
            except Exception:
                payload = msg.get_payload(decode=True) or b""
                body = payload.decode(errors="replace")
        atts = [p.get_filename() for p in msg.iter_attachments()
                if p.get_filename()]
        return {
            "uid": str(uid),
            "from": _decode(str(msg.get("From", ""))),
            "to": _decode(str(msg.get("To", ""))),
            "subject": _decode(str(msg.get("Subject", "(no subject)"))),
            "date": str(msg.get("Date", "")),
            "body": body.strip(),
            "attachments": atts,
        }
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def search_mail(keyword, limit=20, folder="INBOX"):
    cfg = load_config()
    conn = imap_connect(cfg)
    try:
        conn.select(folder, readonly=True)
        # TEXT searches headers+body; quote-escape the keyword.
        kw = keyword.replace("\\", "\\\\").replace('"', '\\"')
        typ, data = conn.uid("search", None, f'TEXT "{kw}"')
        if typ != "OK":
            return []
        uids = data[0].split() if data and data[0] else []
        uids = uids[-limit:][::-1]
        return _fetch_headers(conn, uids)
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def send_mail(to, subject, body, cc=None):
    cfg = load_config()
    msg = EmailMessage()
    msg["From"] = cfg["MAIL_USER"]
    msg["To"] = to
    if cc:
        msg["Cc"] = cc
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg.set_content(body)
    ctx = ssl.create_default_context()
    host, port = cfg["MAIL_SMTP_HOST"], int(cfg["MAIL_SMTP_PORT"])
    if cfg.get("MAIL_SMTP_MODE", "ssl").lower() == "starttls":
        with smtplib.SMTP(host, port, timeout=30) as s:
            s.starttls(context=ctx)
            s.login(cfg["MAIL_USER"], cfg["MAIL_PASS"])
            s.send_message(msg)
    else:
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=30) as s:
            s.login(cfg["MAIL_USER"], cfg["MAIL_PASS"])
            s.send_message(msg)
    return {"sent_to": to, "subject": subject}


def whoami():
    cfg = load_config()
    conn = imap_connect(cfg)
    try:
        typ, data = conn.select("INBOX", readonly=True)
        total = int(data[0]) if typ == "OK" and data and data[0] else 0
        typ, data = conn.uid("search", None, "UNSEEN")
        unread = len(data[0].split()) if typ == "OK" and data and data[0] else 0
        return {"user": cfg["MAIL_USER"], "imap": f'{cfg["MAIL_IMAP_HOST"]}:{cfg["MAIL_IMAP_PORT"]}',
                "inbox_total": total, "unread": unread, "login": "ok"}
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def _print_list(rows, as_json):
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    if not rows:
        print("(no mail)")
        return
    for r in rows:
        mark = "*" if r["unread"] else " "
        print(f'{mark} uid={r["uid"]:<8} {r["date"][:31]:<31} '
              f'{parseaddr(r["from"])[1] or r["from"]:<32} {r["subject"]}')


def main(argv=None):
    p = argparse.ArgumentParser(prog="mail-cli",
                                description="Feishu IMAP/SMTP mail CLI")
    p.add_argument("--json", action="store_true", help="JSON output")
    sub = p.add_subparsers(dest="cmd", required=True)

    pl = sub.add_parser("list", help="list recent mail (newest first)")
    pl.add_argument("--limit", type=int, default=20)
    pl.add_argument("--unread", action="store_true")
    pl.add_argument("--folder", default="INBOX")

    pr = sub.add_parser("read", help="read one mail by uid")
    pr.add_argument("uid")
    pr.add_argument("--folder", default="INBOX")

    ps = sub.add_parser("search", help="search mail by keyword (headers+body)")
    ps.add_argument("keyword")
    ps.add_argument("--limit", type=int, default=20)
    ps.add_argument("--folder", default="INBOX")

    pw = sub.add_parser("whoami", help="login check + inbox counts")
    pw2 = sub.add_parser("test", help="alias of whoami")

    pse = sub.add_parser("send", help="send mail (explicit invocation only)")
    pse.add_argument("--to", required=True)
    pse.add_argument("--subject", required=True)
    pse.add_argument("--body-file", required=True,
                     help="file containing the body text ('-' for stdin)")
    pse.add_argument("--cc")

    args = p.parse_args(argv)
    try:
        if args.cmd == "list":
            _print_list(list_mail(args.limit, args.unread, args.folder), args.json)
        elif args.cmd == "read":
            r = read_mail(args.uid, args.folder)
            if args.json:
                print(json.dumps(r, ensure_ascii=False, indent=2))
            else:
                print(f'From: {r["from"]}\nTo: {r["to"]}\nDate: {r["date"]}\n'
                      f'Subject: {r["subject"]}\n')
                print(r["body"])
                if r["attachments"]:
                    print("\nAttachments:", ", ".join(r["attachments"]))
        elif args.cmd == "search":
            _print_list(search_mail(args.keyword, args.limit, args.folder), args.json)
        elif args.cmd in ("whoami", "test"):
            r = whoami()
            print(json.dumps(r, ensure_ascii=False, indent=2) if args.json
                  else f'{r["user"]} via {r["imap"]}: login ok, '
                       f'inbox {r["inbox_total"]} total, {r["unread"]} unread')
        elif args.cmd == "send":
            body = sys.stdin.read() if args.body_file == "-" else \
                open(args.body_file, encoding="utf-8").read()
            r = send_mail(args.to, args.subject, body, args.cc)
            print(json.dumps(r, ensure_ascii=False) if args.json
                  else f'sent to {r["sent_to"]}: {r["subject"]}')
    except imaplib.IMAP4.error as e:
        sys.exit(f"IMAP error: {e} (check MAIL_PASS is the IMAP/SMTP password, "
                 "IMAP/SMTP service enabled in Feishu admin)")
    except smtplib.SMTPException as e:
        sys.exit(f"SMTP error: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
