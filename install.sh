#!/usr/bin/env bash
# Offline install from an extracted archive or a local build.
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
bin="${MAIL_CLI_BIN:-$HOME/.local/bin}"
if [[ ! -f "$src/mail-cli" && -d "$src/dist/bin" ]]; then
  src="$src/dist/bin"
fi
for name in mail-cli mail-cli-mcp; do
  if [[ ! -f "$src/$name" ]]; then
    echo "Missing $name. Extract the matching release archive or build it first (see README.md)." >&2
    exit 1
  fi
done
mkdir -p "$bin"
for name in mail-cli mail-cli-mcp; do
  if [[ ! "$src/$name" -ef "$bin/$name" ]]; then
    install -m 755 "$src/$name" "$bin/$name"
  fi
done
echo "Installed $bin/mail-cli and $bin/mail-cli-mcp"
case ":${PATH}:" in
  *":$bin:"*) ;;
  *) echo "Add $bin to your PATH to run mail-cli." ;;
esac
