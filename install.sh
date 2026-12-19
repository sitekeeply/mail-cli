#!/usr/bin/env bash
# Install mail-cli CLI + MCP server. No pip needed (stdlib only).
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="${MAIL_CLI_HOME:-$HOME/.local/lib/mail-cli}"
BIN="${MAIL_CLI_BIN:-$HOME/.local/bin}"

mkdir -p "$DEST" "$BIN" "$HOME/.config/mail-cli"
cp "$SRC/mail_cli.py" "$SRC/mail_mcp.py" "$DEST/"
chmod +x "$DEST/mail_cli.py" "$DEST/mail_mcp.py"

cat > "$BIN/mail-cli" <<EOF
#!/usr/bin/env bash
exec python3 "$DEST/mail_cli.py" "\$@"
EOF
cat > "$BIN/mail-cli-mcp" <<EOF
#!/usr/bin/env bash
cd "$DEST" && exec python3 "$DEST/mail_mcp.py" "\$@"
EOF
chmod +x "$BIN/mail-cli" "$BIN/mail-cli-mcp"

ENV_FILE="$HOME/.config/mail-cli/env"
if [ ! -f "$ENV_FILE" ]; then
  cp "$SRC/env.example" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  echo "Created $ENV_FILE — edit it and set MAIL_PASS (Feishu IMAP/SMTP password)."
else
  echo "$ENV_FILE already exists, left untouched."
fi
echo "Installed: $BIN/mail-cli, $BIN/mail-cli-mcp"
echo "Next: fill MAIL_PASS in $ENV_FILE, then run: mail-cli whoami"
