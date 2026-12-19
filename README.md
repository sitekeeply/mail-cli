# mail-cli

[English](README.md) | [简体中文](README.zh-CN.md)

Manage multiple IMAP/SMTP accounts from a CLI or MCP. Read messages, create plain-text templates, and preview outgoing mail before sending. No provider settings are preconfigured.

Detailed command and configuration examples: [Mail command reference (Chinese)](USAGE.zh-CN.md).

## Installation

The releases contain native executables (Windows PE, macOS Mach-O, Linux ELF). The Python runtime is bundled; installing and running the binaries does not require Python, pip, or a virtual environment.

[Private releases](https://github.com/sitekeeply/mail-cli/releases): sign in to a GitHub account with repository access. Compare downloaded packages to the SHA-256 hashes in `SHA256SUMS`.

### Windows x64 · MSI

Download and double-click **mail-cli-0.0.1-x64.msi**. The installer adds the CLI to the system PATH and creates an icon-bearing **mail-cli** desktop shortcut for the GUI. You can also launch the installer from PowerShell in your downloads directory:

```powershell
msiexec.exe /i ".\mail-cli-0.0.1-x64.msi"
```

After installation, open a new Command Prompt or PowerShell:

```text
mail-cli --version
mail-cli --help
```

A Windows x64 ZIP is also available. Windows ARM64 is supplied as a ZIP, not MSI. Extract the whole ZIP and run `.\install.ps1` for a per-user install. Windows may prompt for these unsigned packages.

### macOS · Homebrew (Apple Silicon / Intel)

Requires Homebrew and GitHub access to this repository and the private tap. Configure Git authentication with the signed-in GitHub CLI. Homebrew selects Apple Silicon or Intel, downloads a verified prebuilt package, and does not clone or compile the CLI source.

```bash
brew install gh  # if needed
gh auth status
gh auth setup-git
brew tap sitekeeply/private-tools
brew trust --formula sitekeeply/private-tools/mail-cli
brew install sitekeeply/private-tools/mail-cli
mail-cli --version
mail-cli --help
```

### Linux · Debian / Ubuntu (APT)

Download a DEB for your CPU architecture. Example for x86-64:

```bash
gh auth status
gh release download 0.0.1 -R sitekeeply/mail-cli -p mail-cli_0.0.1_amd64.deb
sudo apt install ./mail-cli_0.0.1_amd64.deb
mail-cli --version
mail-cli --help
```

### Linux · Fedora / RHEL (DNF)

```bash
gh release download 0.0.1 -R sitekeeply/mail-cli -p mail-cli-0.0.1-1.x86_64.rpm
sudo dnf install ./mail-cli-0.0.1-1.x86_64.rpm
mail-cli --version
mail-cli --help
```

On ARM64, select the `arm64.deb` or `aarch64.rpm` asset from Releases.

## CLI and GUI

Run `mail-cli account list` for local account entries. The Windows GUI shows command help and opens the local configuration directory; account editing is done in the CLI. Start with `mail-cli --help`. Preview sends with `--dry-run`; MCP starts in read-only mode.

## Agent skill and MCP

Install the CLI first. In your Codex project run `gh skill install sitekeeply/mail-cli skills/mail-cli --agent codex --scope project`. To pin a version, add `--pin 0.0.1`. See [SKILLS.md](SKILLS.md). For MCP, configure `mail-cli-mcp` as a stdio command; it does not require a background service.

## Releases

Open a PR against `main`. A merged PR triggers GitHub Actions: test, build and smoke-test packages, then publish the GitHub Release and its matching tag for the tested commit. Failed builds publish neither. No release branch is created.
