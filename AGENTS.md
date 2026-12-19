# mail-cli 维护指南

本文件适用于整个仓库。用户文档和发布说明以中文为主，命令、参数、MCP 工具名及 JSON 字段沿用英文。仓库同时维护命令行与 stdio MCP，改动共用逻辑时检查两个入口。

## 代码位置

| 文件 | 职责 |
| --- | --- |
| `mail_cli.py` | 参数、交互式密码输入、文件和 stdin 读取、文本与 JSON 输出 |
| `mail_mcp.py` | JSON-RPC、工具参数校验、账号范围和写入权限 |
| `mail_config.py` | 版本、账号选择、旧版 env、配置文件锁与原子替换 |
| `mail_templates.py` | 模板存取、变量校验、渲染和直接撰写 |
| `mail_service.py` | 只读 IMAP、预览、SMTP 及对外错误信息 |
| `tests/` | 离线单元测试、stdio 调用和打包规则回归 |
| `packaging/`、`install.sh` | 构建、原生安装包、离线安装及发布验证 |
| `.github/workflows/` | 普通提交测试、手动构建、版本标签发布 |

## 开发与验证

源码运行使用 Python 3.9+ 标准库。先从仓库根目录运行下列命令。

```bash
python3 -m unittest discover -s tests -v
python3 mail_cli.py --help
python3 mail_mcp.py --help
```

手工验证使用独立目录和虚构账号。以下示例不需要密码，不会联网。测试结束后可移除这次创建的临时目录。

```bash
export MAIL_CLI_CONFIG_DIR="$(mktemp -d)"
unset MAIL_USER MAIL_PASS MAIL_ACCOUNT
python3 mail_cli.py account add demo --user demo@example.com --password-env DEMO_PASSWORD
python3 mail_cli.py template add hi --subject 'Hello {{name}}' --body '你好，{{name}}'
python3 mail_cli.py --json send --to reader@example.org --template hi --var name=小林 --dry-run
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | python3 mail_mcp.py
```

- 使用 `tests/support.py` 的临时配置和网络拦截，模拟 IMAP、SMTP。不要拿真实邮箱、凭据或已收邮件做测试数据。需要验证协议时只连接本机隔离的测试服务。
- 改动参数、JSON 字段、工具或安装路径时，同步修改帮助信息、README 示例和相应测试。确保 `mail-cli --json` 的 stdout 保持可解析，MCP 的 stdout 每行只能有一条 JSON-RPC 消息。
- 不提交 `env`、`accounts.json`、`templates.json`、临时目录、构建产物或包含用户数据的日志。

## 行为约定

1. 新功能优先复用共享模块。账号选择顺序为单次指定、`MAIL_ACCOUNT`、持久默认值。`MAIL_USER`、`MAIL_PASS` 与服务器环境变量仅覆盖 `legacy`。一个账号不能借用另一个账号的设置。禁止预置 IMAP/SMTP 主机、端口或 SMTP 加密模式，禁止互相推断。联网前仅校验本次操作需要的协议配置，本地预览不要求服务器设置。
2. 公开账号数据使用字段白名单。密码输入走隐藏提示、标准输入或环境变量引用，避免凭据出现在参数、异常、工具结果和日志中。编辑本地数据使用 `edit_store`，保留同目录原子替换和私有权限。
3. 查询始终使用 `readonly=True` 和 `BODY.PEEK`。SMTP 要求 TLS，STARTTLS 必须早于登录。预览、模板渲染和管理操作不能触发发信，实际发送仅限明确的 `send` 或已授权 `mail_send`。不要自动重试可能已经投递的邮件。
4. 模板使用 `{{name}}` 单次替换。检查未提供、额外和无效的变量，拒绝头部换行。模板表达式不得执行代码、读文件或隐式取环境变量。
5. MCP 默认只读。`--allow-send`、`--allow-manage` 分别控制发信和管理。受限工具既要从 `tools/list` 隐藏，也要在调用处拒绝。发信和删除需要布尔型 `confirm=true`。固定 `--account` 后拒绝跨账号请求、隐藏账号管理工具。不要允许工具参数覆盖启动权限。
6. MCP 不接收密码值或任意本地文件路径。通过 MCP 设置密码来源只允许 `MAIL_CLI_PASSWORD_*` 变量名，服务器主机名必须位于启动时显式传入的 `--allow-host` 列表内。错误请求不应终止服务，通知不能执行有副作用的工具。

## 构建与发布

`VERSION` 是版本号的唯一来源，内容为不带 `v` 的 `MAJOR.MINOR.PATCH`。CLI、MCP、压缩包和系统安装包使用同一个版本。发布流程参考 `sitekeeply/xhs-cli` 的原生平台矩阵和手动构建入口，运行库在构建阶段随程序分发。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r packaging/requirements-build.txt
.venv/bin/python packaging/build_release.py --native
.venv/bin/python packaging/smoke_test.py --native
```

- Windows 使用 `.venv\Scripts\python.exe`。只验证便携包时两条命令都省略 `--native`。构建依赖仅放进构建环境，发布安装脚本和首次运行不得安装依赖、下载运行库或调用系统 Python。
- `--target` 检查宿主平台，不能用于交叉编译。Linux 的 DEB/RPM 构建和校验需要 `dpkg-deb`、`rpmbuild`、`rpm2cpio`、`cpio` 与 `binutils`。macOS 需要 `pkgbuild`、`pkgutil`。Windows x64 需要 WiX 3 的 `candle` 和 `light`，ZIP 测试使用 PowerShell 7。
- 压缩包内的 CLI 和 MCP 分别用 PyInstaller `--onefile` 构建。macOS PKG 另用 `--onedir` 随附固定路径的运行库。RPM 不得对冻结的二进制执行 strip。检查压缩包白名单和原生包内容，确保没有用户配置、源码启动脚本或联网安装动作。
- 在 Actions 运行 `release-all` 只生成构建附件。常规检查不需要推送标签或创建 Release。准备正式版本时修改 `VERSION` 和相关示例，按发布请求在对应提交上推送匹配的 `vX.Y.Z` 标签。
- 矩阵为 Linux、macOS、Windows 各 x64 和 ARM64。维护平台时同步更新 `TARGETS`、`asset_names`、工作流、测试和 README。聚合步骤使用 `python3 packaging/build_release.py --checksums release` 拒绝缺失、多余或为空的附件。所有验证成功后才发布 13 个文件及 `SHA256SUMS`。
