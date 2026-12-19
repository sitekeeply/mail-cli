# mail-cli

用命令行或 MCP 管理多个邮箱，查收邮件，用带变量的纯文本模板发信。**没有预设的 IMAP 或 SMTP 服务器、端口和 SMTP 加密模式**。每个账号独立配置，可只配置收信或发信。

- `mail-cli` 负责账号、模板、查信、预览和发信，支持 `--json`。
- `mail-cli-mcp` 通过标准输入输出提供 MCP 工具，默认只读。发信和本地管理需要分别开启。
- 两个程序随 [Release](https://github.com/sitekeeply/mail-cli/releases) 一起分发，安装和首次运行都不需要下载 Python、pip 包或其他运行库。

## 三分钟上手

[安装](#安装)后，向邮箱服务商确认所需的服务器地址、端口、加密模式和客户端专用密码。下面的域名和端口仅作示例，请替换为实际设置。不要把密码粘贴到聊天窗口或命令行参数里。

```bash
mail-cli account add work --user you@example.com \
  --imap-host imap.example.com --imap-port 993 \
  --smtp-host smtp.example.com --smtp-port 465 --smtp-mode ssl
# 按提示输入密码，输入时不会显示字符
mail-cli whoami
mail-cli list --unread --limit 5

mail-cli template add hello --subject '你好，{{name}}' --body '{{name}}，欢迎加入{{team}}！'
mail-cli send --to friend@example.org --template hello \
  --var name=小明 --var team=设计组 --dry-run
```

最后一条只在本地预览。核对发件人、收件人、抄送、主题和正文后，**去掉 `--dry-run` 才会真正发信**。模板本身不保存收件人。

## 安装

从 [Releases](https://github.com/sitekeeply/mail-cli/releases) 选择对应系统和 CPU 的附件。GitHub 自动生成的 `Source code` 是开发源码。下表以 `1.1.0` 为例，其他版本请替换文件名中的版本号。

| 系统 | 压缩包，解压即可运行 | 系统安装包 |
| --- | --- | --- |
| macOS，Apple Silicon | `mail-cli-v1.1.0-macos-arm64.tar.gz` | `mail-cli-v1.1.0-macos-arm64.pkg` |
| macOS，Intel | `mail-cli-v1.1.0-macos-x64.tar.gz` | `mail-cli-v1.1.0-macos-x64.pkg` |
| Linux，x86_64 | `mail-cli-v1.1.0-linux-x64.tar.gz` | `mail-cli_1.1.0_amd64.deb` 或 `mail-cli-1.1.0-1.x86_64.rpm` |
| Linux，aarch64 | `mail-cli-v1.1.0-linux-arm64.tar.gz` | `mail-cli_1.1.0_arm64.deb` 或 `mail-cli-1.1.0-1.aarch64.rpm` |
| Windows，x64 | `mail-cli-v1.1.0-windows-x64.zip` | `mail-cli-1.1.0-x64.msi` |
| Windows，ARM64 | `mail-cli-v1.1.0-windows-arm64.zip` | 使用 ZIP 内的 `install.ps1` |

在 macOS、Linux 下可以用 `uname -m` 查看架构。Linux 包在 Ubuntu 22.04 上构建，适用于兼容的 glibc 系统。Alpine 的 musl 环境不在发布矩阵中。

### macOS 和 Linux

macOS 频繁调用 CLI 或使用 MCP 时建议安装 `.pkg`。双击安装包，命令位于 `/usr/local/bin`，随附运行库在 `/usr/local/lib/mail-cli`。这样可以减少每次启动时重复解包和检查运行库的开销。

Linux 可以直接安装本地软件包。以下是两种发行版的 x64 示例，任选对应的一条。

```bash
sudo dpkg -i ./mail-cli_1.1.0_amd64.deb          # Debian / Ubuntu
sudo rpm -Uvh ./mail-cli-1.1.0-1.x86_64.rpm      # Fedora / RHEL 系
```

也可以使用 `.tar.gz`，两个可执行文件可单独复制。以 macOS ARM64 为例，以下命令在当前用户下安装，不需要管理员权限。

```bash
tar -xzf mail-cli-v1.1.0-macos-arm64.tar.gz
cd mail-cli-v1.1.0-macos-arm64
./mail-cli --version
bash install.sh
export PATH="$HOME/.local/bin:$PATH"
mail-cli-mcp --version
```

`install.sh` 只复制两个程序到 `~/.local/bin`。可通过 `MAIL_CLI_BIN` 更改目录。要永久生效，请将对应目录加入 shell 的 `PATH`。

### Windows

x64 可双击 MSI 安装。ZIP 用户可直接运行 `mail-cli.exe` 和 `mail-cli-mcp.exe`，或解压全部文件后在对应目录的 PowerShell 中执行以下命令。

```powershell
.\mail-cli.exe --version
.\install.ps1
```

脚本默认安装到 `%LOCALAPPDATA%\Programs\mail-cli` 并更新用户 `PATH`，重开终端后可用。`-Bin D:\Tools\mail-cli` 可指定目录，`-NoPath` 可跳过 PATH 修改。

### 校验和升级

可以把同一 Release 的 `SHA256SUMS` 和下载的附件放在一起，核对文件名及 SHA-256。以 Linux x64 压缩包为例。

```bash
grep '  mail-cli-v1.1.0-linux-x64.tar.gz$' SHA256SUMS | shasum -a 256 -c -
```

Linux 也可以用 `sha256sum -c`，Windows 用 `Get-FileHash .\文件名.zip -Algorithm SHA256` 比对。安装包没有预设开发者签名或公证凭据，请确认来源和校验值。升级时重新安装同一渠道的新版本即可，安装程序不会改动邮箱配置。若以前装过 Python 启动脚本，用 `command -v mail-cli` 或 `Get-Command mail-cli` 确认正在使用新程序。

## 多账号

```bash
mail-cli account add personal --user me@example.org \
  --imap-host imap.example.org --imap-port 993 \
  --smtp-host smtp.example.org --smtp-port 587 --smtp-mode starttls
mail-cli account list                     # * 是已保存的默认账号
mail-cli account show personal            # 仅显示公开设置和密码来源
mail-cli account use work                 # 持久切换默认账号
mail-cli --account personal whoami        # 仅本次使用 personal
mail-cli account update work --password-prompt
mail-cli account update work --smtp-mode ssl --smtp-port 465
mail-cli account remove personal          # 仅删除本地账号配置
```

选择顺序为 `--account NAME`（简写 `-a`）、`MAIL_ACCOUNT` 环境变量、保存的默认账号。新配置的第一个账号自动成为默认账号。已有旧邮箱时保留原默认值，可在 `account add` 或 `account update` 时加 `--default`。删除默认账号后请显式选择下一个，程序不会擅自换发件人。

- 查信、搜索和 `whoami` 需要 `--imap-host` 与 `--imap-port`，IMAP 使用 TLS。实际发信需要 `--smtp-host`、`--smtp-port` 和 `--smtp-mode`（`ssl` 或 `starttls`），不会根据端口推断模式或反向补全端口。使用内部 CA 时可通过 `SSL_CERT_FILE` 指向受信任的 PEM 证书包。
- 账号可以先保存，之后用 `account update` 补充服务器设置。未配置对应协议时会在连接前提示缺少哪些参数，模板和本地预览仍可使用。
- 交互式录入或 `--password-stdin` 会将密码**明文保存**到本地配置文件。`--password-stdin` 读取一行，便于密码管理器通过管道提供密码。
- 不希望密码落盘时，可指定环境变量名，例如 `mail-cli account add bot --user bot@example.com --password-env MAIL_CLI_PASSWORD_BOT`。程序只保存变量名，运行时需由终端或 MCP 客户端提供变量。账号列表、详情和预览均不显示密码。

### 配置目录和旧版本兼容

默认目录是 `~/.config/mail-cli`，Windows 为 `%USERPROFILE%\.config\mail-cli`。`MAIL_CLI_CONFIG_DIR` 可指定独立目录，CLI 和 MCP 需使用相同目录才能共享设置。`accounts.json` 保存账号和默认值，`templates.json` 保存共享模板。新建目录和文件在 Unix 下分别使用 `0700` 和 `0600` 权限，请勿提交这些文件。

程序仍会读取旧版 `~/.config/mail-cli/env`，未找到时在 Unix 下尝试 `/etc/mail-cli.env`。设置自定义配置目录后只查该目录的 `env`。旧配置显示为保留账号 `legacy`，可用 `mail-cli -a legacy whoami` 验证。进程中的 `MAIL_USER`、`MAIL_PASS` 和服务器配置覆盖旧文件中的同名设置，只影响 `legacy`。

**旧版升级注意事项**　如果以前只填写了用户名和密码，需要在 [env.example](env.example) 对应的设置中补齐 `MAIL_IMAP_HOST`、`MAIL_IMAP_PORT` 才能查信。发信需要 `MAIL_SMTP_HOST`、`MAIL_SMTP_PORT` 和 `MAIL_SMTP_MODE`。修改或移除旧账号时请直接编辑该文件或环境变量。

## 查信与发信

```bash
mail-cli whoami                             # 登录检查和收件箱统计，别名 test
mail-cli list --limit 20 --unread --folder INBOX
mail-cli --json -a work search "会议纪要" --limit 5
mail-cli read 123 --folder INBOX --account work
mail-cli send --to 'a@example.com,b@example.com' --cc c@example.com \
  --subject '项目近况' --body-file body.txt --dry-run
printf '正文第一行\n第二行\n' | mail-cli send --to a@example.com \
  --subject '项目近况' --body-file - --dry-run
```

列表按 UID 从新到旧排列，`*` 表示未读。UID 只在对应账号和文件夹中有意义。搜索匹配邮件头和正文。查信使用只读文件夹和 `BODY.PEEK`，不会把未读邮件标成已读。`read` 优先显示纯文本，缺少纯文本时返回 HTML，并列出附件名。

直接发信时提供 `--subject` 加 `--body` 或 `--body-file`。文件使用 UTF-8，`-` 代表标准输入。`--json` 输出到 stdout，错误写入 stderr 并以非零状态退出。若 SMTP 只接收部分收件人，JSON 会列出 `refused`，请先核对再重试，以免重复发给已接收的地址。

## 消息模板

模板在当前配置目录内跨账号共享。主题和正文都可写 `{{name}}` 或 `{{ name }}`。变量只做一次文本替换，不执行表达式。缺少变量、重复传参、额外变量和主题中的换行都会报错，发信前即停止。

```bash
mail-cli template add notice --subject '[{{project}}] 进度更新' \
  --body '{{name}}，{{project}} 的最新进度已更新。'
mail-cli template list
mail-cli template show notice
mail-cli template render notice --var name=小李 --var project=官网
printf '{{name}}，本周进度已更新，欢迎反馈。\n' | mail-cli template update notice --body-file -
mail-cli send --account work --to li@example.org --template notice \
  --var name=小李 --var project=官网 --dry-run
mail-cli template remove notice
```

`template render` 只渲染主题和正文，无需配置邮箱。`send --dry-run` 会额外检查发件账号和收件地址，不连接 SMTP。使用模板时不能同时传入直接填写的主题或正文。账号名、模板名和变量名支持中文、英文、数字、下划线、点和连字符，首字符不能是点或连字符，长度为 1 到 64 个字符。

## MCP 调用

将以下配置加入支持 stdio 的 MCP 客户端。若图形客户端找不到命令，请改用 `mail-cli-mcp` 的绝对路径，Windows 使用 `mail-cli-mcp.exe`。不需要启动 HTTP 服务。

```json
{
  "mcpServers": {
    "mail-cli": {
      "command": "mail-cli-mcp",
      "args": ["--account", "work"]
    }
  }
}
```

`--account work` 将此服务的邮箱访问限定为 `work`。省略它时，可在每次查信、预览或发信调用中指定 `account`，未指定时沿用 CLI 的账号选择顺序。限定账号不会隔离共享模板。如需隔离模板，请为客户端单独设置 `MAIL_CLI_CONFIG_DIR`。

| 启动参数 | 提供的工具 | 行为 |
| --- | --- | --- |
| 默认 | `mail_account_list`、`mail_account_show`、`mail_whoami` | 查看公开配置，检查登录 |
| 默认 | `mail_list`、`mail_read`、`mail_search` | 列表、读信、搜索 |
| 默认 | `mail_template_list`、`mail_template_show`、`mail_template_render`、`mail_preview` | 查看模板、离线渲染和预览 |
| `--allow-send` | `mail_send` | 允许发信，必须传 `"confirm": true` |
| `--allow-manage` | `mail_template_add`、`mail_template_update`、`mail_template_remove` | 增改删共享模板 |
| `--allow-manage` 且未锁定账号 | `mail_account_add`、`mail_account_update`、`mail_account_use`、`mail_account_remove` | 管理本地账号 |

两个权限独立，默认都关闭。需要让客户端发信时，可将参数改成 `["--account", "work", "--allow-send"]`。**客户端应先调用 `mail_preview`，让用户确认完整内容后才调用 `mail_send`。** `confirm` 是调用参数，服务端不会弹出二次确认窗口。删除本地模板和账号也必须传 `"confirm": true`。

以下是一次预览的 `tools/call` 参数。`variables` 的值必须是字符串，`hello` 是上手示例中创建的模板。

```json
{
  "name": "mail_preview",
  "arguments": {
    "account": "work",
    "to": "friend@example.org",
    "template": "hello",
    "variables": {"name": "小明", "team": "设计组"}
  }
}
```

`mail_read` 接收字符串 `uid`，`mail_search` 使用 `keyword`。模板管理和渲染使用 `name`。工具结果在 `content[0].text` 中返回 JSON 文本，调用失败时 `isError` 为 `true`。

### 通过 MCP 管理账号

MCP 不接收密码明文和本地文件路径。`mail_account_add` 需要 `name`、`user` 和以 `MAIL_CLI_PASSWORD_` 开头的 `password_env` 变量名。请在服务进程的环境中提供对应密码。

可以先用 CLI 配置服务器。若要让 MCP 工具设置服务器，请在启动时用 `--allow-host` 逐个列出允许写入的主机名。该参数只限制管理操作，不会给账号自动填值，也不影响已配置账号的正常使用。

```bash
mail-cli-mcp --allow-manage --allow-host imap.example.org --allow-host smtp.example.org
```

例如调用 `mail_account_add` 时传入以下参数。只需要收信时可以省略全部 SMTP 字段。

```json
{
  "name": "team",
  "user": "team@example.org",
  "password_env": "MAIL_CLI_PASSWORD_TEAM",
  "imap_host": "imap.example.org",
  "imap_port": 993,
  "smtp_host": "smtp.example.org",
  "smtp_port": 587,
  "smtp_mode": "starttls"
}
```

## 从源码运行和发布

源码运行只需 Python 3.9+ 标准库。构建发行包建议使用与工作流相同的 Python 3.14。仅构建机器需要 PyInstaller 和证书包。源码目录的 `install.sh` 会查找本机已构建的 `dist/bin`。

```bash
python3 mail_cli.py --help
python3 mail_mcp.py --help
python3 -m unittest discover -s tests -v
python3 -m venv .venv
.venv/bin/python -m pip install -r packaging/requirements-build.txt
.venv/bin/python packaging/build_release.py
.venv/bin/python packaging/smoke_test.py
```

Windows 把 `.venv/bin/python` 换成 `.venv\Scripts\python.exe`。构建脚本只为当前平台和架构打包，两个单文件程序在 `dist/bin`，压缩包和 `SHA256SUMS` 在 `dist`。构建和验证都加 `--native` 时还会处理对应系统的安装包。

[release-all 工作流](https://github.com/sitekeeply/mail-cli/actions/workflows/release-all.yml) 可在 Actions 手动运行，生成各平台附件和校验文件，不发布版本。正式发布时更新 [VERSION](VERSION)，在相同提交上推送匹配的 `v主版本.次版本.修订号` 标签。工作流在六个原生环境运行测试、构建和离线安装验证，全部通过后才创建 GitHub Release。维护细节见 [AGENTS.md](https://github.com/sitekeeply/mail-cli/blob/main/AGENTS.md)。
