# mail-cli

[English](README.md) | [简体中文](README.zh-CN.md)

用 CLI 或 MCP 管理多个 IMAP/SMTP 邮箱，查信、制作纯文本模板、预览后再发送。服务器地址、端口和加密方式均需按服务商要求配置。

账号、模板、发信预览和 MCP 的完整命令示例见[命令手册](USAGE.zh-CN.md)。

## 安装

预编译程序是目标平台的原生可执行文件：Windows PE、macOS Mach-O、Linux ELF。运行库已随包分发，无需装 Python、pip 或虚拟环境。

无需登录：在[公开 Releases](https://github.com/sitekeeply/mail-cli/releases)选择版本与架构；可用同版本的 [SHA256SUMS](https://github.com/sitekeeply/mail-cli/releases/latest/download/SHA256SUMS) 校验。下方命令会自动读取最新版 tag。

### Windows x64 · MSI

[下载最新版](https://github.com/sitekeeply/mail-cli/releases/latest)中的 `mail-cli-<版本>-x64.msi` 并双击。安装器设置 PATH 并创建带图标的桌面 GUI 快捷方式。安装后打开新的 cmd 或 PowerShell：

```text
mail-cli --version
mail-cli --help
```

Windows ARM64 请下载对应 ZIP 并运行其中的 `.\install.ps1`；没有 ARM64 MSI。

### macOS · Homebrew (Apple Silicon / Intel)

公开 Tap 自动选择架构并验证预编译包，不拉取 CLI 源码，无需 GitHub 登录。

```bash
brew tap sitekeeply/tap
brew trust --formula sitekeeply/tap/mail-cli
brew install sitekeeply/tap/mail-cli
mail-cli --version
mail-cli --help
```

### Linux · Debian / Ubuntu (APT)

以下是 x86-64；ARM64 选 `arm64.deb`。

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

ARM64 请选择 `aarch64.rpm`。

```bash
repo="https://github.com/sitekeeply/mail-cli"
release="$(curl -fsSL -o /dev/null -w '%{url_effective}' "$repo/releases/latest")"
version="${release##*/}"
curl -fLO "$repo/releases/download/$version/mail-cli-${version}-1.x86_64.rpm"
sudo dnf install "./mail-cli-${version}-1.x86_64.rpm"
mail-cli --version
mail-cli --help
```

## CLI 与 GUI

运行 `mail-cli account list` 查看本地账号条目。Windows GUI 可查看命令帮助、打开本地配置目录；编辑账号走 CLI。初次可运行 `mail-cli --help`。发信使用 `--dry-run` 预览；MCP 默认只读。

## Agent Skill 与 MCP

先安装 CLI，再在 Codex 项目内运行 `gh skill install sitekeeply/mail-cli skills/mail-cli --agent codex --scope project`。要固定版本可加 `--pin <release-tag>`。详见 [SKILLS.md](SKILLS.md)。MCP 以 `mail-cli-mcp` 为 stdio 命令，无需常驻服务。

## 发布

合并到 `main` 后自动按 SemVer 计算版本：不加标签升补丁（例如 `1.0.0 → 1.0.1`）；加 `release:minor` 升次版本（`1.0.1 → 1.1.0`）；加 `release:major` 升大版本（`1.1.0 → 2.0.0`）。不要同时加两个标签。直接推送不触发发布；手动从 `main` 启动时沿用对应 PR 标签，无对应 PR 则升补丁。发布前必须通过平台测试、打包和安装冒烟；通过后为验证过的提交发布同名 tag 和 Release，不建发布分支。

### 常驻 MCP（可选）

使用已安装的 `mail-cli-mcp service start` 启动，退出终端后继续运行。Agent 的 Streamable HTTP URL：`http://<运行机器的IP>:18061/mcp`。默认监听 `0.0.0.0`；可访问端口的任何设备都能直接调用，不建议暴露到公网。

```sh
mail-cli-mcp service status
mail-cli-mcp service restart
mail-cli-mcp service stop
mail-cli-mcp service start --host 127.0.0.1 --port 18061
```

使用自定义端口时，查看、停止或重启也需指定同一个 `--port`；重启时可重新指定 `--host`。不自动开机启动。
