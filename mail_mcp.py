#!/usr/bin/env python3
"""MCP over stdio. Sending and management are independent, opt-in permissions."""

import argparse
import json
import sys

from mail_config import (
    VERSION,
    list_accounts,
    remove_account,
    save_account,
    show_account,
    use_account,
)
from mail_service import (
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

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
STRING = {"type": "string"}
BOOLEAN = {"type": "boolean"}
ACCOUNT = {"account": {"type": "string", "description": "Named account. Defaults to the selected account."}}
FOLDER = {"folder": {"type": "string", "default": "INBOX", "description": "IMAP folder name in the selected account; defaults to INBOX."}}
LIMIT = {"limit": {"type": "integer", "minimum": 1, "default": 20, "description": "Maximum number of messages to return; defaults to 20."}}
VARIABLES = {"type": "object", "additionalProperties": STRING, "description": "Object mapping template placeholder names to string values."}
CONFIRM = {"type": "boolean", "const": True, "description": "Only set true after explicit user approval."}
MESSAGE = {
    **ACCOUNT,
    "to": {**STRING, "description": "Recipient addresses; separate multiple recipients with commas."},
    "cc": {**STRING, "description": "Optional carbon-copy addresses, separated by commas."},
    "subject": {**STRING, "description": "Literal email subject; supply with body when not using a template."},
    "body": {**STRING, "description": "Plain-text email body; supply with subject when not using a template."},
    "template": {**STRING, "description": "Saved template name; use with variables instead of a literal subject and body."},
    "variables": VARIABLES,
}
PROFILE = {
    "name": {**STRING, "description": "Local saved account name."},
    "user": {**STRING, "description": "Username used to sign in to the mail server."},
    "default": {**BOOLEAN, "description": "Make this the default account when true."},
    "password_env": {
        "type": "string",
        "description": "A MAIL_CLI_PASSWORD_* variable name, never its value.",
    },
}


def _validate(schema, args):
    if not isinstance(args, dict):
        raise TypeError("arguments must be an object")
    properties = schema["properties"]
    if args.keys() - properties.keys():
        raise ValueError("unexpected tool argument")
    for name in schema.get("required", []):
        if name not in args:
            raise ValueError(f"missing argument: {name}")
    types = {"string": str, "boolean": bool, "integer": int, "object": dict}
    for name, value in args.items():
        spec = properties[name]
        if type(value) is not types[spec["type"]]:
            raise ValueError(f"{name} must be a {spec['type']}")
        if "minimum" in spec and value < spec["minimum"]:
            raise ValueError(f"{name} must be at least {spec['minimum']}")
        if "maximum" in spec and value > spec["maximum"]:
            raise ValueError(f"{name} must be at most {spec['maximum']}")
        if "enum" in spec and value not in spec["enum"]:
            raise ValueError(f"unsupported {name}")
        if "const" in spec and value != spec["const"]:
            raise ValueError(f"{name} must be true")
        if spec["type"] == "object" and not all(isinstance(v, str) for v in value.values()):
            raise ValueError(f"{name} values must be strings")


def _save_profile(name, update=False, **options):
    # Never read arbitrary process variables as account credentials.
    if "password_env" in options and not options["password_env"].startswith("MAIL_CLI_PASSWORD_"):
        raise ValueError("MCP password references must start with MAIL_CLI_PASSWORD_")
    if update and not options:
        raise ValueError("provide a setting to update")
    return save_account(name, update=update, **options)


class Server:
    def __init__(self, *, account=None, allow_send=False, allow_manage=False, allow_host=None):
        self.account = account
        self.tools = {}
        self.handlers = {}
        self._register(
            "mail_account_list",
            "List account names and public settings, never passwords.",
            self._list_accounts,
            {},
        )
        self._register(
            "mail_account_show",
            "Show a selected account without credentials.",
            lambda account=None: show_account(account),
            ACCOUNT,
        )
        self._register("mail_whoami", "Test IMAP login and count inbox messages.", whoami, ACCOUNT)
        self._register(
            "mail_list",
            "List messages, newest first. Does not mark mail as read.",
            list_mail,
            {**ACCOUNT, **FOLDER, **LIMIT, "unread": {**BOOLEAN, "description": "When true, list only unread messages. Defaults to false."}},
        )
        self._register(
            "mail_read",
            "Read a UID from mail_list or mail_search without marking it read.",
            read_mail,
            {**ACCOUNT, **FOLDER, "uid": {**STRING, "description": "String IMAP UID from mail_list or mail_search for the same account and folder."}},
            ["uid"],
        )
        self._register(
            "mail_search",
            "Search headers and body without marking mail as read.",
            search_mail,
            {**ACCOUNT, **FOLDER, **LIMIT, "keyword": {**STRING, "description": "Text to search for in message headers and body."}},
            ["keyword"],
        )
        self._register(
            "mail_template_list", "List template names, subjects and variables.", list_templates, {}
        )
        self._register(
            "mail_template_show", "Show a saved message template.", show_template, {"name": {**STRING, "description": "Name of the saved message template."}}, ["name"]
        )
        self._register(
            "mail_template_render",
            "Render a subject and body locally. Never sends mail.",
            render_template,
            {"name": {**STRING, "description": "Name of the saved message template."}, "variables": VARIABLES},
            ["name"],
        )
        self._register(
            "mail_preview",
            "Preview locally. Supply subject and body, or template and variables.",
            lambda **kw: send_mail(dry_run=True, **kw),
            MESSAGE,
            ["to"],
        )
        if allow_send:
            self._register(
                "mail_send",
                "Send mail via SMTP. Preview first and obtain explicit user approval. "
                "Supply subject and body, or template and variables.",
                send_mail,
                {**MESSAGE, "confirm": CONFIRM},
                ["to", "confirm"],
                write=True,
            )
        if allow_manage:
            profile = dict(PROFILE)
            if allow_host:
                # A tool must not redirect a saved password to an untrusted server.
                host = {"type": "string", "enum": sorted(set(allow_host))}
                port = {"type": "integer", "minimum": 1, "maximum": 65535}
                profile.update(
                    imap_host={**host, "description": "IMAP server hostname from the configured allowlist."},
                    imap_port={**port, "description": "IMAP server port."},
                    smtp_host={**host, "description": "SMTP server hostname from the configured allowlist."},
                    smtp_port={**port, "description": "SMTP server port."},
                    smtp_mode={"type": "string", "enum": ["ssl", "starttls"], "description": "SMTP TLS mode: ssl for implicit TLS or starttls for an explicit TLS upgrade."},
                )
            for action, update in (("add", False), ("update", True)):
                self._register(
                    f"mail_template_{action}",
                    f"{action.title()} a local message template without sending email. Ask the user before changing saved settings.",
                    lambda update=update, **kw: save_template(update=update, **kw),
                    {"name": {**STRING, "description": "Name of the local message template."}, "subject": {**STRING, "description": "Template subject; may contain named placeholders."}, "body": {**STRING, "description": "Template body; may contain named placeholders."}},
                    ["name"] if update else ["name", "subject", "body"],
                    write=True,
                )
                if account is None:
                    self._register(
                        f"mail_account_{action}",
                        f"{action.title()} a local account. "
                        "Ask the user before changing saved settings. No server settings are inferred. Configure hosts via CLI or --allow-host.",
                        lambda update=update, **kw: _save_profile(update=update, **kw),
                        profile,
                        ["name"] if update else ["name", "user", "password_env"],
                        write=True,
                    )
            self._register(
                "mail_template_remove",
                "Delete a local template.",
                remove_template,
                {"name": {**STRING, "description": "Name of the local message template."}, "confirm": CONFIRM},
                ["name", "confirm"],
                write=True,
            )
            if account is None:
                self._register(
                    "mail_account_use",
                    "Change the saved default account. Ask the user before changing it.",
                    use_account,
                    {"name": {**STRING, "description": "Name of the saved local entry."}},
                    ["name"],
                    write=True,
                )
                self._register(
                    "mail_account_remove",
                    "Delete local account settings, not remote mail.",
                    remove_account,
                    {"name": {**STRING, "description": "Local saved account name."}, "confirm": CONFIRM},
                    ["name", "confirm"],
                    write=True,
                )

    def _list_accounts(self):
        return [show_account(self.account)] if self.account is not None else list_accounts()

    def _register(self, name, description, handler, properties, required=None, *, write=False):
        self.handlers[name] = handler
        self.tools[name] = {
            "name": name,
            "description": description,
            "inputSchema": {
                "type": "object",
                "properties": properties,
                "required": required or [],
                "additionalProperties": False,
            },
            "annotations": {"readOnlyHint": not write, "destructiveHint": write},
        }

    def call_tool(self, name, args):
        if not isinstance(name, str) or name not in self.tools:
            raise ValueError("unknown or disabled tool")
        schema = self.tools[name]["inputSchema"]
        _validate(schema, args)
        kwargs = dict(args)
        kwargs.pop("confirm", None)
        if self.account is not None and "account" in schema["properties"]:
            if kwargs.get("account", self.account) != self.account:
                raise ValueError("account is not available in this server")
            kwargs["account"] = self.account
        return self.handlers[name](**kwargs)

    def handle(self, req):
        if not isinstance(req, dict) or not isinstance(req.get("method"), str):
            return _error(None, -32600, "Invalid Request")
        # Notifications must never trigger tool side effects.
        if "id" not in req or req["method"].startswith("notifications/"):
            return None
        rid, method, params = req["id"], req["method"], req.get("params", {})
        if type(rid) not in (int, str) or req.get("jsonrpc", "2.0") != "2.0":
            return _error(None, -32600, "Invalid Request")
        if not isinstance(params, dict):
            return _error(rid, -32602, "Invalid params")
        if method == "initialize":
            requested = params.get("protocolVersion")
            result = {
                "protocolVersion": requested if requested in PROTOCOLS else PROTOCOLS[0],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "mail-cli", "version": VERSION},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": list(self.tools.values())}
        elif method == "tools/call":
            try:
                data = self.call_tool(params.get("name"), params.get("arguments", {}))
                result = {
                    "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                    "isError": bool(isinstance(data, dict) and data.get("refused")),
                }
            except Exception as exc:  # noqa: BLE001 - one failed tool must not stop the stdio server
                result = {"content": [{"type": "text", "text": error_message(exc)}], "isError": True}
        else:
            return _error(rid, -32601, "Method not found")
        return {"jsonrpc": "2.0", "id": rid, "result": result}


def _error(rid, code, message):
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


# Keep the original importable API read-only as well.
_read_only = Server()
TOOLS = list(_read_only.tools.values())
call_tool = _read_only.call_tool
handle = _read_only.handle


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["service"]:
        from mcp_local_service import command
        raise SystemExit(command("mail-cli", 18061, args[1:], _read_only.handle))
    parser = argparse.ArgumentParser(prog="mail-cli-mcp", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    parser.add_argument("--account", help="restrict mailbox operations to one account")
    parser.add_argument("--allow-send", action="store_true", help="enable mail_send with confirm=true")
    parser.add_argument("--allow-manage", action="store_true", help="enable local template and account edits")
    parser.add_argument(
        "--allow-host",
        action="append",
        metavar="HOST",
        help="permit this server in managed account settings (repeatable)",
    )
    server = Server(**vars(parser.parse_args(argv)))
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        try:
            response = server.handle(json.loads(line.decode("utf-8")))
        except (ValueError, RecursionError):
            response = _error(None, -32700, "Parse error")
        if response is not None:
            # Escape unpaired surrogates from malformed input instead of breaking the pipe.
            sys.stdout.buffer.write((json.dumps(response) + "\n").encode("ascii"))
            sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
