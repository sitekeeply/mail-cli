# mail-cli

[English](README.md) | [简体中文](README.zh-CN.md)

Manage multiple IMAP/SMTP accounts from a CLI or MCP. Read messages, create plain-text templates, and preview outgoing mail before sending. No provider settings are preconfigured.

Detailed command and configuration examples: [Mail command reference (Chinese)](USAGE.zh-CN.md).

## Install

Use a GitHub account with access to the private [releases](https://github.com/sitekeeply/mail-cli/releases). Match the OS and CPU architecture, then check the asset against `SHA256SUMS`.

- **Windows:** Extract the whole ZIP, open PowerShell in that folder, and run `.\install.ps1`. Open a new Command Prompt or PowerShell and run `mail-cli --version`. The desktop **mail-cli** shortcut opens the management GUI. Unsigned builds can show a Windows SmartScreen warning. The x64 MSI is an alternative.

- **macOS (Homebrew):** With Homebrew, Python 3, and an authenticated GitHub CLI, run `gh repo clone sitekeeply/mail-cli`, then `cd mail-cli` and `bash packaging/brew-install.sh 0.0.1`. The script verifies and installs the authenticated asset with a local tap; nothing is made public.

- **Debian / Ubuntu (apt):** Download the matching DEB and run `sudo apt install ./mail-cli_0.0.1_amd64.deb` (substitute the actual filename).

- **RPM:** Install the matching RPM with `sudo dnf install ./mail-cli-0.0.1-1.x86_64.rpm`.

## CLI and GUI

Run `mail-cli account list` for local account entries. The Windows GUI shows command help and opens the local configuration directory; account editing is done in the CLI. Start with `mail-cli --help`. Preview sends with `--dry-run`; MCP starts in read-only mode.

## Agent skill and MCP

Install the CLI first. In your Codex project run `gh skill install sitekeeply/mail-cli skills/mail-cli --agent codex --scope project`. To pin a version, add `--pin 0.0.1`. See [SKILLS.md](SKILLS.md). For MCP, configure `mail-cli-mcp` as a stdio command; it does not require a background service.

## Releases

Open a PR against `main`. A merged PR triggers GitHub Actions: test, build and smoke-test packages, then publish the GitHub Release and its matching tag for the tested commit. Failed builds publish neither. No release branch is created.
