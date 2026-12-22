# mail-cli

[English](README.md) | [简体中文](README.zh-CN.md)

This project is licensed under the [MIT + NO CLAUDE License (MITNC-1.0)](https://github.com/sitekeeply/mail-cli/blob/main/LICENSE).

Manage multiple IMAP/SMTP accounts from a CLI or MCP. Read messages, create plain-text templates, and preview outgoing mail before sending. No provider settings are preconfigured.

Detailed command and configuration examples: [Mail command reference (Chinese)](USAGE.zh-CN.md).

## Installation

These are prebuilt native executables: Windows PE, macOS Mach-O, and Linux ELF. The runtime is bundled; no system Python, pip, or virtual environment is needed.

No GitHub sign-in is needed. Choose a version and architecture on the [public Releases page](https://github.com/sitekeeply/mail-cli/releases) and verify against that version's [SHA256SUMS](https://github.com/sitekeeply/mail-cli/releases/latest/download/SHA256SUMS). The commands below resolve the latest release tag automatically.

### Windows x64 · MSI

Download `mail-cli-<version>-x64.msi` from the [latest release](https://github.com/sitekeeply/mail-cli/releases/latest), then double-click it. The installer sets PATH and creates an icon-bearing desktop GUI shortcut. Open a new Command Prompt or PowerShell when finished:

```text
mail-cli --version
mail-cli --help
```

On Windows ARM64, download the ARM64 ZIP and run its `.\install.ps1`; ARM64 is not an MSI.

### macOS · Homebrew (Apple Silicon / Intel)

The public tap selects your architecture and verifies the prebuilt archive. No CLI source checkout or GitHub sign-in is needed.

```bash
brew tap sitekeeply/tap
brew trust --formula sitekeeply/tap/mail-cli
brew install sitekeeply/tap/mail-cli
mail-cli --version
mail-cli --help
```

### Linux · Debian / Ubuntu (APT)

The commands below target x86-64. On ARM64 choose the `arm64.deb` asset.

```bash
repo="https://github.com/sitekeeply/mail-cli"
release="$(curl -fsSL -o /dev/null -w '%{url_effective}' "$repo/releases/latest")"
version="${release##*/}"
curl -fLO "$repo/releases/download/$version/mail-cli_${version}_amd64.deb"
sudo apt install "./mail-cli_${version}_amd64.deb"
mail-cli --version
mail-cli --help
```

### Linux · Fedora / RHEL (DNF)

On ARM64 choose the `aarch64.rpm` asset.

```bash
repo="https://github.com/sitekeeply/mail-cli"
release="$(curl -fsSL -o /dev/null -w '%{url_effective}' "$repo/releases/latest")"
version="${release##*/}"
curl -fLO "$repo/releases/download/$version/mail-cli-${version}-1.x86_64.rpm"
sudo dnf install "./mail-cli-${version}-1.x86_64.rpm"
mail-cli --version
mail-cli --help
```

## CLI and GUI

Run `mail-cli account list` for local account entries. The Windows GUI shows command help and opens the local configuration directory; account editing is done in the CLI. Start with `mail-cli --help`. Preview sends with `--dry-run`; MCP starts in read-only mode.

## Agent skill and MCP

Install the CLI first. In your Codex project run `gh skill install sitekeeply/mail-cli skills/mail-cli --agent codex --scope project`. To pin a version, add `--pin <release-tag>`. See [SKILLS.md](SKILLS.md). For MCP, configure `mail-cli-mcp` as a stdio command; it does not require a background service.

## Releases

In GitHub Actions, select **test** or **Release CLI** and click **Run workflow**. Pushes and pull requests do not trigger workflows. For a release, select `main`. The default is a patch bump. Use either `release:minor` or `release:major` on the merged PR matching that commit to change the bump. The workflow publishes the tag and release only after platform tests, packaging and smoke tests pass.

### Optional background MCP service

Run the installed `mail-cli-mcp service start` to keep MCP running after closing the terminal. Agent Streamable HTTP URL: `http://<host-ip>:18061/mcp`. The default bind is `0.0.0.0`; anyone who can reach the port can invoke tools. Do not expose it to the public Internet.

```sh
mail-cli-mcp service status
mail-cli-mcp service restart
mail-cli-mcp service stop
mail-cli-mcp service start --host 127.0.0.1 --port 18061
```

Pass the same `--port` to status, stop or restart if customized; specify `--host` again on restart. This does not auto-start at boot.
