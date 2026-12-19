#!/usr/bin/env python3
"""Command line interface for mail-cli."""

import argparse
import getpass
import json
import sys
from email.utils import parseaddr
from pathlib import Path

from mail_config import (
    VERSION,
    list_accounts,
    remove_account,
    save_account,
    show_account,
    use_account,
)
from mail_service import (
    MAIL_ERRORS,
    error_message,
    list_mail,
    read_mail,
    search_mail,
    send_mail,
    whoami,
)
from mail_templates import (
    list_templates,
    remove_template,
    render_template,
    save_template,
    show_template,
)


def _output_flags(parser, account=False):
    # A subcommand must not overwrite flags already parsed before it.
    parser.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="print JSON")
    if account:
        parser.add_argument(
            "-a",
            "--account",
            metavar="NAME",
            default=argparse.SUPPRESS,
            help="override MAIL_ACCOUNT and the saved default",
        )


def _body_flags(parser, required=False):
    group = parser.add_mutually_exclusive_group(required=required)
    group.add_argument("--body", help="plain text body")
    group.add_argument("--body-file", metavar="PATH", help="UTF-8 text file, or - for stdin")


def _var_flag(parser):
    parser.add_argument(
        "--var",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="template variable, repeat for multiple variables",
    )


def _management_parser(sub, kind):
    is_account = kind == "account"
    description = (
        "Configure IMAP and SMTP separately. No host, port or SMTP mode is inferred."
        if is_account
        else "Manage plain text templates with {{name}} placeholders."
    )
    group = sub.add_parser(kind, help=f"manage {kind}s", description=description)
    _output_flags(group)
    actions = group.add_subparsers(dest="action", required=True)
    commands = {
        "list": f"list {kind}s",
        "show": "show settings without the password" if is_account else "show template text and variables",
        "add": f"create a new {kind}",
        "update": f"change settings for an existing {kind}",
        "remove": f"delete this local {kind}",
    }
    if is_account:
        commands["use"] = "set the saved default account"
    else:
        commands["render"] = "preview a template locally, without an account"
    for action, help_text in commands.items():
        cmd = actions.add_parser(action, help=help_text)
        _output_flags(cmd)
        if action == "list":
            continue
        if is_account and action == "show":
            cmd.add_argument("name", nargs="?", help="defaults to the selected account")
        else:
            cmd.add_argument("name")
        if action == "render":
            _var_flag(cmd)
        if action not in ("add", "update"):
            continue
        if is_account:
            cmd.add_argument("--user", required=action == "add", help="mailbox address")
            auth = cmd.add_mutually_exclusive_group()
            auth.add_argument(
                "--password-stdin", action="store_true", help="read one password line from stdin"
            )
            auth.add_argument(
                "--password-env", metavar="VAR", help="store a reference to an environment variable"
            )
            auth.add_argument(
                "--password-prompt", action="store_true", help="prompt for a new password (default for add)"
            )
            cmd.add_argument("--imap-host", help="server for reading mail over TLS")
            cmd.add_argument("--imap-port", type=int, help="required for IMAP")
            cmd.add_argument("--smtp-host", help="server for sending mail")
            cmd.add_argument("--smtp-port", type=int, help="required for SMTP")
            cmd.add_argument("--smtp-mode", choices=("ssl", "starttls"), help="required for SMTP")
            cmd.add_argument("--default", action="store_true", help="make this the default account")
        else:
            cmd.add_argument("--subject", required=action == "add")
            _body_flags(cmd, required=action == "add")


def parser():
    root = argparse.ArgumentParser(
        prog="mail-cli", description="Multi-account IMAP/SMTP mail with message templates"
    )
    root.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    _output_flags(root, account=True)
    sub = root.add_subparsers(dest="cmd", required=True)
    _management_parser(sub, "account")
    _management_parser(sub, "template")
    for name, help_text in (
        ("list", "list recent mail, newest first"),
        ("read", "read a UID without marking it read"),
        ("search", "search mail headers and body"),
    ):
        cmd = sub.add_parser(name, help=help_text)
        _output_flags(cmd, account=True)
        cmd.add_argument("--folder", default="INBOX")
        if name == "read":
            cmd.add_argument("uid")
        else:
            cmd.add_argument("--limit", type=int, default=20)
        if name == "list":
            cmd.add_argument("--unread", action="store_true")
        if name == "search":
            cmd.add_argument("keyword")
    login = sub.add_parser("whoami", aliases=["test"], help="test login and show inbox counts")
    _output_flags(login, account=True)
    send = sub.add_parser(
        "send",
        help="send plain text or a template, or preview with --dry-run",
        description="Provide --subject with --body or --body-file, or use --template. "
        "Add --dry-run to preview without sending.",
    )
    _output_flags(send, account=True)
    send.add_argument("--to", required=True, help="one or more comma-separated email addresses")
    send.add_argument("--cc", help="comma-separated copy recipients")
    send.add_argument("--subject", help="subject for a plain text message")
    _body_flags(send)
    send.add_argument("--template", metavar="NAME", help="use a saved subject and body")
    _var_flag(send)
    send.add_argument("--dry-run", action="store_true", help="preview locally, without SMTP")
    return root


def _body(args):
    if args.body_file == "-":
        return sys.stdin.read()
    if args.body_file is not None:
        return Path(args.body_file).read_text(encoding="utf-8-sig")
    return args.body


def _variables(args):
    result = {}
    for value in args.var:
        key, eq, text = value.partition("=")
        if not eq or not key or key in result:
            raise ValueError("use --var KEY=VALUE once per variable")
        result[key] = text
    return result


def _account(args, account):
    if args.action == "list":
        return list_accounts()
    if args.action == "show":
        return show_account(args.name or account)
    if args.action == "use":
        return use_account(args.name)
    if args.action == "remove":
        return remove_account(args.name)

    fields = ("user", "imap_host", "imap_port", "smtp_host", "smtp_port", "smtp_mode", "password_env")
    options = {key: getattr(args, key) for key in fields if getattr(args, key) is not None}
    if args.password_stdin:
        options["password"] = sys.stdin.readline().rstrip("\r\n")
    elif args.password_prompt or (args.action == "add" and args.password_env is None):
        if not sys.stdin.isatty():
            raise ValueError("use --password-stdin or --password-env VAR outside a terminal")
        options["password"] = getpass.getpass("IMAP/SMTP password: ")
    if not options and not args.default:
        raise ValueError("provide an account setting to update")
    return save_account(args.name, update=args.action == "update", default=args.default, **options)


def _template(args):
    if args.action == "list":
        return list_templates()
    if args.action == "show":
        return show_template(args.name)
    if args.action == "remove":
        return remove_template(args.name)
    if args.action == "render":
        return render_template(args.name, _variables(args))
    return save_template(args.name, subject=args.subject, body=_body(args), update=args.action == "update")


def run(args):
    account = getattr(args, "account", None)
    if args.cmd == "account":
        return _account(args, account)
    if args.cmd == "template":
        return _template(args)
    if args.cmd == "list":
        return list_mail(args.limit, args.unread, args.folder, account)
    if args.cmd == "read":
        return read_mail(args.uid, args.folder, account)
    if args.cmd == "search":
        return search_mail(args.keyword, args.limit, args.folder, account)
    if args.cmd in ("whoami", "test"):
        return whoami(account)
    if args.cmd == "send":
        return send_mail(
            args.to,
            args.subject,
            _body(args),
            args.cc,
            account,
            template=args.template,
            variables=_variables(args),
            dry_run=args.dry_run,
        )
    raise ValueError("unknown command")


def display(args, result):
    if getattr(args, "json", False):
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.cmd in ("list", "search"):
        if not result:
            print("(no mail)")
        for row in result:
            mark = "*" if row["unread"] else " "
            print(
                f"{mark} uid={row['uid']:<8} {row['date'][:31]:<31} "
                f"{parseaddr(row['from'])[1] or row['from']:<32} {row['subject']}"
            )
    elif args.cmd in ("whoami", "test"):
        print(
            f"{result['user']} via {result['imap']}: login ok, "
            f"inbox {result['inbox_total']} total, {result['unread']} unread"
        )
    elif args.cmd == "send" and not args.dry_run:
        if result.get("refused"):
            print("Partial delivery. Refused recipients:", ", ".join(result["refused"]), file=sys.stderr)
        else:
            print(f"sent to {result['sent_to']}: {result['subject']}")
    elif args.cmd == "read" or args.cmd == "send":
        if args.cmd == "send":
            print(f"Dry run (account: {result['account']}, not sent)")
        for field in ("from", "to", "cc", "date"):
            if result.get(field):
                print(f"{field.title()}: {result[field]}")
        print(f"Subject: {result['subject']}\n\n{result['body']}")
        if result.get("attachments"):
            print("\nAttachments:", ", ".join(result["attachments"]))
    elif args.action == "remove":
        print(f"Removed {args.cmd} {result['removed']}")
    elif args.cmd == "account":
        if not result:
            print("(no accounts)")
        for row in result if args.action == "list" else [result]:
            mark = "*" if row["default"] else " "
            print(f"{mark} {row['name']}  {row['user']}")
            if args.action != "list":
                for protocol in ("imap", "smtp"):
                    fields = ("host", "port", "mode") if protocol == "smtp" else ("host", "port")
                    settings = [f"{k}={row[protocol + '_' + k]}" for k in fields if protocol + "_" + k in row]
                    if settings:
                        print(f"  {protocol.upper()} {', '.join(settings)}")
                print(f"  password source: {row['password_source']}")
    elif args.action == "list":
        if not result:
            print("(no templates)")
        for row in result:
            print(f"{row['name']}  {row['subject']}  {', '.join(row['variables'])}")
    else:
        if "name" in result:
            print(f"Template: {result['name']}\nVariables: {', '.join(result['variables'])}")
        print(f"Subject: {result['subject']}\n\n{result['body']}")


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = run(args)
        display(args, result)
        return 1 if isinstance(result, dict) and result.get("refused") else 0
    except MAIL_ERRORS as exc:
        print(f"mail-cli: {error_message(exc)}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("mail-cli: cancelled", file=sys.stderr)
        return 130


if __name__ == "__main__":
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if stream is not None:
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
