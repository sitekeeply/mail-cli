#!/usr/bin/env python3
"""Read-only MCP server (stdio, JSON-RPC 2.0) for a Feishu mailbox.

Tools: mail_list, mail_read, mail_search. Send is intentionally NOT exposed.
Stdlib only; credentials via the same env file as mail_cli.py.
Run: python3 mail_mcp.py   (speaks MCP over stdin/stdout, logs to stderr)
"""
import json
import sys

from mail_cli import list_mail, read_mail, search_mail

TOOLS = [
    {
        "name": "mail_list",
        "description": "List recent mail in the mailbox (newest first). Read-only.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "default": 20},
                "unread": {"type": "boolean", "default": False},
                "folder": {"type": "string", "default": "INBOX"},
            },
        },
    },
    {
        "name": "mail_read",
        "description": "Read one mail by uid (from mail_list/mail_search). Read-only, does not mark as read.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "uid": {"type": "string"},
                "folder": {"type": "string", "default": "INBOX"},
            },
            "required": ["uid"],
        },
    },
    {
        "name": "mail_search",
        "description": "Search mail by keyword in headers and body. Read-only.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string"},
                "limit": {"type": "integer", "default": 20},
                "folder": {"type": "string", "default": "INBOX"},
            },
            "required": ["keyword"],
        },
    },
]


def call_tool(name, args):
    if name == "mail_list":
        return list_mail(int(args.get("limit", 20)), bool(args.get("unread", False)),
                         args.get("folder", "INBOX"))
    if name == "mail_read":
        return read_mail(str(args["uid"]), args.get("folder", "INBOX"))
    if name == "mail_search":
        return search_mail(str(args["keyword"]), int(args.get("limit", 20)),
                           args.get("folder", "INBOX"))
    raise ValueError(f"unknown tool: {name}")


def handle(req):
    method = req.get("method", "")
    rid = req.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": req.get("params", {}).get("protocolVersion", "2024-11-05"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "mail-cli", "version": "1.0.0"},
        }}
    if method.startswith("notifications/"):
        return None
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = req.get("params", {})
        try:
            result = call_tool(params.get("name", ""), params.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text",
                             "text": json.dumps(result, ensure_ascii=False, indent=2)}],
                "isError": False,
            }}
        except Exception as e:  # surface as tool error, keep server alive
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": f"error: {e}"}],
                "isError": True,
            }}
    if rid is None:
        return None
    return {"jsonrpc": "2.0", "id": rid,
            "error": {"code": -32601, "message": f"method not found: {method}"}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
