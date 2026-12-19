# mail-cli

[English](README.md) | [简体中文](README.zh-CN.md)

用 CLI 或 MCP 管理多个 IMAP/SMTP 邮箱，查信、制作纯文本模板、预览后再发送。服务器地址、端口和加密方式均需按服务商要求配置。

账号、模板、发信预览和 MCP 的完整命令示例见[命令手册](USAGE.zh-CN.md)。

## 安装

使用有仓库权限的 GitHub 账号打开[私有发布页](https://github.com/sitekeeply/mail-cli/releases)。按系统和 CPU 架构下载，用 `SHA256SUMS` 校验。

- **Windows：**完整解压 ZIP，在该目录打开 PowerShell，运行 `.\install.ps1`。新开 cmd 或 PowerShell，运行 `mail-cli --version`。桌面的 **mail-cli** 快捷方式打开管理 GUI。未签名的软件可能显示 Windows SmartScreen 提示。 x64 也可用 MSI 安装。

- **macOS（Homebrew）：**准备 Homebrew 和 Python 3，用已登录的 GitHub CLI 执行 `gh repo clone sitekeeply/mail-cli`，然后 `cd mail-cli` 和 `bash packaging/brew-install.sh 0.0.1`。脚本下载并校验私有附件，走本机 tap，不公开任何文件。

- **Debian / Ubuntu（apt）：**下载对应 DEB，运行 `sudo apt install ./mail-cli_0.0.1_amd64.deb`（换成实际下载的文件名）。

- **RPM 系：**用 `sudo dnf install ./mail-cli-0.0.1-1.x86_64.rpm` 安装对应架构的 RPM。

## CLI 与 GUI

运行 `mail-cli account list` 查看本地账号条目。Windows GUI 可查看命令帮助、打开本地配置目录；编辑账号走 CLI。初次可运行 `mail-cli --help`。发信使用 `--dry-run` 预览；MCP 默认只读。

## Agent Skill 与 MCP

先安装 CLI，再在 Codex 项目内运行 `gh skill install sitekeeply/mail-cli skills/mail-cli --agent codex --scope project`。要固定版本可加 `--pin 0.0.1`。详见 [SKILLS.md](SKILLS.md)。MCP 以 `mail-cli-mcp` 为 stdio 命令，无需常驻服务。

## 发布

向 `main` 提交 PR。合并触发 GitHub Actions：先测试、构建并验证安装产物，再为实际通过检查的提交发布同名 Release 和 Git tag。构建失败不发布，也不建发布分支。
