# Security Policy

[中文](SECURITY.md) · [English](SECURITY.en.md)

## 本仓库不存凭据

本仓库**只包含脚本与文档**，不包含任何账号凭据、token、cookie、私钥、授权链接或运行时日志。仓库内的 `.gitignore` 已显式拦截：

```
token.json  state.json  accounts/  logs/  notes/
*.log  *.bak  *.lock  __pycache__/  *.pyc  .qoder-cn/
qoder/wasm/*.wasm        # 第三方二进制，由本机 CLI 提取生成
```

## 凭据只落本机、尽量收紧权限

- **Qoder CN**：登录态由 Qoder CLI 自己维护在 `~/.qoder-cn/.auth/user`，脚本只读不写；派生出的 `token.json`（如有）由脚本以 `0600` 写入。
- **Trae CN**：凭据为 `$TRAE_DIR/token.json`，**请确保 `chmod 0600`**；脚本内不含任何内嵌令牌，运行期才读取。
- **WorkBuddy**：凭据文件只做**存在性判断**，脚本不读取其内容。
- 三家脚本的日志与 stdout 输出前都会对令牌类长串做脱敏（`<redacted>` / `***`），退出码 3 分支的一次性 `LOGIN_URL=<url>` 只走 stdout，不写入持久化日志。

## 不要做的事

- 不要把 `token.json`、`state.json`、`logs/`、`accounts/` 提交到任何仓库或粘贴进 issue / PR / 截图。
- 不要分享 `LOGIN_URL=` 授权链接（含 `challenge`、`nonce`、`machine_token`）——它是一次性凭据。
- 不要提交从 CLI 提取出来的 `qoder_auth.wasm`（第三方二进制，且依赖具体 CLI 版本）。

## 报告漏洞或泄露

- **凭据疑似泄露**：立即停止使用该机器上的脚本，删除本地 `token.json` / `~/.qoder-cn/.auth/user`，然后在对应产品内**重新登录授权**使旧令牌失效——仅删除文件不保证服务端令牌已撤销。
- **脚本安全问题**（如日志脱敏遗漏、意外将令牌写入磁盘、路径穿越等）：请通过 GitHub 仓库的 **Security → Report a vulnerability**（Private vulnerability reporting）私下报告，或在 issue 中只描述现象、**不要附带任何真实令牌**。
- 报告时请给出：受影响文件与行号、复现步骤、以及你已做的脱敏处理说明。

## 支持范围

本仓库为个人自助自动化脚本，**不承诺**第三方接口稳定性与安全边界；第三方接口随时可能变更。详见 README 的 Disclaimer 一节。
