# mail-cli

[English](README.md) | [简体中文](README.zh-CN.md)

用 CLI 或 MCP 管理多个 IMAP/SMTP 邮箱，查信、制作纯文本模板、预览后再发送。服务器地址、端口和加密方式均需按服务商要求配置。

账号、模板、发信预览和 MCP 的完整命令示例见[命令手册](USAGE.zh-CN.md)。

## 安装

发布包包含各平台独立可执行文件（Windows PE、macOS Mach-O、Linux ELF）。Python 运行库已内置，日常安装和运行无需单独安装 Python、pip，也不用建虚拟环境。

[私有 Releases](https://github.com/sitekeeply/mail-cli/releases)：先用有仓库权限的 GitHub 账号登录。附件的 SHA-256 校验见同一 Release 的 `SHA256SUMS`。

### Windows x64 · MSI

下载并双击 **mail-cli-0.0.1-x64.msi**，按安装界面操作。安装器将 CLI 加入系统 PATH，并创建带图标的桌面 **mail-cli** 快捷方式，双击打开 GUI。也可在下载目录用 PowerShell 安装：

```powershell
msiexec.exe /i ".\mail-cli-0.0.1-x64.msi"
```

安装完新开 cmd 或 PowerShell 验证：

```text
mail-cli --version
mail-cli --help
```

另外提供 Windows x64 ZIP；mail-cli 的 Windows ARM64 提供 ZIP 而非 MSI。完整解压后可运行 `.\install.ps1` 做当前用户安装。安装包未签名，Windows 可能提示。

### macOS · Homebrew (Apple Silicon / Intel)

需要 Homebrew 和拥有此仓库及私有 Tap 访问权限的 GitHub 账号。先用已登录的 GitHub CLI 配置 Git 认证；Homebrew 自动选择 Apple Silicon/Intel，下载并校验预编译安装包，不拉取或编译 CLI 源码。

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

下载与系统架构一致的 DEB。下例为 x86-64：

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

ARM64 可以在 Releases 选用 `arm64.deb` 或 `aarch64.rpm` 附件。

## CLI 与 GUI

运行 `mail-cli account list` 查看本地账号条目。Windows GUI 可查看命令帮助、打开本地配置目录；编辑账号走 CLI。初次可运行 `mail-cli --help`。发信使用 `--dry-run` 预览；MCP 默认只读。

## Agent Skill 与 MCP

先安装 CLI，再在 Codex 项目内运行 `gh skill install sitekeeply/mail-cli skills/mail-cli --agent codex --scope project`。要固定版本可加 `--pin 0.0.1`。详见 [SKILLS.md](SKILLS.md)。MCP 以 `mail-cli-mcp` 为 stdio 命令，无需常驻服务。

## 发布

向 `main` 提交 PR。合并触发 GitHub Actions：先测试、构建并验证安装产物，再为实际通过检查的提交发布同名 Release 和 Git tag。构建失败不发布，也不建发布分支。
