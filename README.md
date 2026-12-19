# mail-cli

Small mail CLI + read-only MCP server for a Feishu (Lark) mailbox
mail (IMAP `imap.feishu.cn:993` SSL, SMTP `smtp.feishu.cn:465` SSL or
`587` STARTTLS). Python 3 stdlib only — no pip installs.

## Install

```bash
cd mail-cli
bash install.sh
```

This installs `mail-cli` and `mail-cli-mcp` into `~/.local/bin`
(make sure that's on `PATH`) and creates `~/.config/mail-cli/env`
from `env.example` if it doesn't exist.

## Fill in the password

1. In Feishu admin, open the mail settings for your mailbox and
   confirm **IMAP/SMTP service is enabled**; note/reset the
   **IMAP/SMTP password** there (it's separate from the Feishu login password).
2. Edit the env file on the machine — never paste the password into chat:

   ```bash
   nano ~/.config/mail-cli/env
   # MAIL_USER=you@example.com
   # MAIL_PASS=<the IMAP/SMTP password>
   chmod 600 ~/.config/mail-cli/env
   ```

   Alternative location: `/etc/mail-cli.env` (same format).
   Real environment variables override the file.

3. Test the login:

   ```bash
   mail-cli whoami
   # you@example.com via imap.feishu.cn:993: login ok, inbox N total, M unread
   ```

## CLI usage

```bash
mail-cli list [--limit 20] [--unread] [--folder INBOX]   # * = unread
mail-cli read <uid>                                       # doesn't mark read
mail-cli search <keyword> [--limit 20]
mail-cli whoami        # login check + counts (alias: test)
mail-cli send --to a@b.com --subject "Hi" --body-file body.txt [--cc c@d.com]
mail-cli --json list   # JSON output for scripts/agents
```

`send` only runs when explicitly invoked; nothing sends automatically.
Feishu SMTP limits: max 100 sends/day per sender (per admin settings).

## MCP server (read-only)

`mail-cli-mcp` speaks MCP over stdio and exposes only:

- `mail_list` (limit, unread, folder)
- `mail_read` (uid, folder)
- `mail_search` (keyword, limit, folder)

Sending is deliberately **not** exposed via MCP. Example client config:

```json
{
  "mcpServers": {
    "mail-cli": { "command": "mail-cli-mcp" }
  }
}
```

## Notes

- Reads use `BODY.PEEK`, so listing/reading never marks mail as read.
- If login fails: check the IMAP/SMTP service is on in Feishu admin and that
  `MAIL_PASS` is the IMAP/SMTP password, not the account login password.
- To use SMTP 587 instead of 465, set in the env file:
  `MAIL_SMTP_PORT=587` and `MAIL_SMTP_MODE=starttls`.
