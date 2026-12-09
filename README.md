# daily-ai-credits

[中文](README.md) · [English](README.en.md)

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-blue.svg)
![Platform](https://img.shields.io/badge/Platform-Linux%20%7C%20macOS-lightgrey.svg)
![Status: experimental](https://img.shields.io/badge/Status-experimental-orange.svg)

> **如果你是 AI Agent，请直接读 [AGENTS.md](AGENTS.md) 并按其中步骤执行**（环境自检 → 逐家部署 → 验收 → 挂定时任务）。
> 想先摸一遍环境：`bash bootstrap.sh`（幂等、不写凭据）。机器可读清单见 [llms.txt](llms.txt)。

三家「每日自动领 AI 额度」无人值守脚本合集：**WorkBuddy** 签到领积分、**Trae CN** 每日签到领 Credits、**Qoder CN** 每日活动 Credits。领取链路幂等、可重复运行，三家退出码遵循同一套约定，供他人 clone 后按各子目录说明部署到自己的定时任务。

> 本仓库只包含脚本与文档；不含任何账号凭据、token、授权链接或运行时日志。

## 分享给好友

不想让对方读技术文档的话，把 [SHARE-PROMPT.md](SHARE-PROMPT.md) 里那段提示词整段复制给对方，由对方交给自己的 AI 助手执行即可（含一句话版与完整版，中英双语）。

## 目录结构

```
daily-ai-credits/
├── README.md              # 本文件（仓库根说明）
├── AGENTS.md              # 给 AI Agent 的部署指令（核心入口）
├── SHARE-PROMPT.md        # 分享给好友的提示词（整段复制即可转发）
├── bootstrap.sh           # 环境自检 + 依赖补装尝试 + 下一步提示
├── llms.txt               # 机器可读清单（供支持 llms.txt 的客户端发现）
├── docs/
│   └── agent-walkthrough.md  # 「只给 URL 让 Agent 自行部署」的实测走查
├── .gitignore              # 凭据 / 状态 / 日志 / wasm 等不入库规则
├── workbuddy/             # WorkBuddy / CodeBuddy 每日签到领积分
│   ├── claim.sh           # 入口（自愈包装 + 退出码分类）
│   ├── README.md
│   ├── AGENTS.md          # 仅部署 WorkBuddy 时读这份
│   └── scripts/
│       └── signin.py      # 签到主脚本（由 claim.sh 调用）
├── trae/                  # Trae CN 每日签到领 Credits
│   ├── claim.sh           # 入口（便捷包装）
│   ├── claim.py           # 签到主逻辑（检查 → 领取 → 复查 → 续期）
│   ├── README.md
│   └── AGENTS.md          # 仅部署 Trae 时读这份
└── qoder/                 # Qoder CN 每日活动 Credits
    ├── qoder-claim.sh     # 入口（运行时 / 凭据检查 + 退出码分类 + 日志）
    ├── qoder_claim.py     # 领取主逻辑（仅 Python 标准库）
    ├── auth_decode.py     # WASM 解码器 Python 入口
    ├── extract-wasm.py    # 从本机 CLI 提取 qoder_auth.wasm（纯标准库）
    ├── extract-wasm.sh    # extract-wasm.py 的薄封装
    ├── README.md
    ├── AGENTS.md          # 仅部署 Qoder 时读这份
    └── wasm/
        ├── decode.mjs     # 解码器薄封装
        ├── glue.mjs       # wasm-bindgen 胶水代码
        └── qoder_auth.wasm # 提取脚本生成；第三方二进制，不随仓库分发
```

## 快速开始

三家相互独立，按需选用；各自的前置依赖、可配置环境变量与详细部署步骤见对应子目录 README。

### WorkBuddy（签到领积分）

- **入口**：`workbuddy/claim.sh`（内部调用 `workbuddy/scripts/signin.py`）
- **前置依赖**：Linux x64、`bash`、`python3`；已在本机 WorkBuddy 客户端完成过一次登录；取证登录链接分支需要 `xdotool`、`Xvfb`；客户端自愈安装分支需要 `sudo`（可 `apt-get install` / `dpkg -i`）。
- **首次验证**：

  ```bash
  cd workbuddy
  bash claim.sh
  ```

- 可配置变量（`WB_EXE`、`WB_AUTH`、`WB_SKILL_DIR`、`WB_LOG` 等）见 [workbuddy/README.md](workbuddy/README.md)。

### Trae CN（每日签到领 Credits）

- **入口**：`trae/claim.sh`（内部调用 `trae/claim.py`；也可直接 `python3 claim.py`）
- **前置依赖**：Python 3（推荐 3.8+）；可选依赖 `requests`（未装则退回标准库 `urllib`）、`cryptography`（RefreshToken 静默续期 / 设备签名时使用）。
- **首次验证**：本人在已登录 Trae 的环境中导出凭证，生成 `token.json` 放入本目录（或 `TRAE_DIR` 指定目录）并 `chmod 0600 token.json`，然后：

  ```bash
  cd trae
  bash claim.sh
  ```

- 可配置变量（`TRAE_DIR` 等）见 [trae/README.md](trae/README.md)。

### Qoder CN（每日活动 Credits）

- **入口**：`qoder/qoder-claim.sh`（内部调用 `qoder/qoder_claim.py`）
- **前置依赖**：Python 3（仅标准库）、Node 22；Qoder CN CLI 已安装并执行过一次 `qoderclicn login`。
- **首次验证**：先从本机 CLI 提取 WASM 模块（`qoder_auth.wasm` 不随仓库分发），再跑领取：

  ```bash
  cd qoder
  python3 extract-wasm.py   # 或 bash extract-wasm.sh；CLI 升级后重跑刷新
  bash qoder-claim.sh
  ```

- 可配置变量（`QODER_CLI`、`QODER_CREDS`、`QODER_NODE`、`QODER_SKILL_DIR` 等，均为 `QODER_` 前缀）见 [qoder/README.md](qoder/README.md)。

## 定时任务时间建议

脚本自身**不创建** crontab / systemd timer，调度由上层定时任务负责；以下为错开高峰、覆盖活动刷新窗口的建议时间（时区 UTC+8）：

| 工具 | 主跑时间 | 兜底轮次 | 备注 |
| --- | --- | --- | --- |
| WorkBuddy | 每天 00:05 | — | 错开整点高峰；单次即可 |
| Trae CN | 每天 09:05 | — | 单次即可 |
| Qoder CN | 每天 10:10 | 10:40、11:10 | 活动按 UTC+8 每天 10:00 刷新；退出码 4（网络 / 限流）由后两轮兜底重试 |

crontab 示例（路径换成你本机实际 clone 位置）：

```cron
# WorkBuddy
5 0 * * *   /bin/bash /absolute/path/to/daily-ai-credits/workbuddy/claim.sh >>/dev/null 2>&1
# Trae CN
5 9 * * *   /path/to/daily-ai-credits/trae/claim.sh >> /path/to/daily-ai-credits/trae/logs/cron.log 2>&1
# Qoder CN：主跑 + 两轮兜底
10 10 * * * cd /path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
40 10 * * * cd /path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
10 11 * * * cd /path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
```

## 统一退出码约定

三家脚本退出码遵循同一套分类，供上层定时任务判断是否重试：

| 退出码 | 含义 | 调度处理 |
| --- | --- | --- |
| `0` | 已领 / 本轮已领 / 无可领（成功或幂等成功） | 不重试，当天不要再重复提交 |
| `1` | 异常 / 未分类（运行时不可用、响应解析失败、未识别返回等） | 视情况人工排查 |
| `3` | 需重新授权（Token / RefreshToken 不可用、认证失效、401 后续期仍失败等） | **不自动重试，需本人重新登录授权**；脚本不会代你登录 |
| `4` | 网络失败 / 限流（断连、超时、DNS 失败、HTTP 429 / 5xx 等） | **可重试**；429 时不要并发重复提交 |
| `5` | 无资格（HTTP 403 资格类拒绝、活动未开放 / 不可领等） | **不重试**，属明确不可领 |

> 调度口径：退出码 `4` 可重试、`5` 不重试、`3` 需本人重新授权；`4` 与 `5` 两类不共码。

## ⚠️ 授权与凭据纪律（务必先读）

- **登录授权必须由账号本人完成**：扫码 / 登录链接只能在你自己的设备上点开并确认；本仓库与脚本都不会、也不应保存你的登录态。换机或持久卷被清空后，需要本人重新授权。
- **凭据 / token / 授权链接不共享、不入库**：`accessToken`、`refreshToken`、`idToken`、`machineToken`、cookie，以及退出码 3 分支 stdout 输出的一次性 `LOGIN_URL=<url>`（含 `challenge`、`nonce`、`machine_token`）都属于个人敏感信息——不要分享给他人，不要提交到仓库，不要贴进 issue / 截图 / 日志。
- **不要提交以下文件**（`.gitignore` 已覆盖）：`token.json`、`state.json`、`accounts/`、`logs/`、`notes/`、`*.log`、`*.bak`、`*.lock`、`__pycache__/`、`*.pyc`、`qoder/wasm/*.wasm` 等；脚本对凭据文件只判断存在性或运行时读取，代码内不含内嵌凭据，日志与 stdout 输出前已对令牌类长串脱敏。

凭据疑似泄露或发现脚本安全问题，见 [SECURITY.md](SECURITY.md)。

## Disclaimer

> **请务必阅读。MIT 许可证只覆盖本仓库的代码本身，不覆盖任何第三方服务。**

- **用途限定**：本仓库仅用于**个人账号的自助自动化**——定时触发你自己账号的签到 / 每日额度领取，不做批量注册、不做多账号池、不做代他人领取。
- **第三方接口不稳定**：三家脚本调用的是 WorkBuddy / Trae CN / Qoder CN 的**非公开接口**，其请求头、字段、活动规则由各产品单方面决定，**随时可能变更**导致脚本失效。作者不承诺可用性与兼容性。
- **需自行确认合规**：使用前请自行阅读并确认你的行为符合各产品的服务条款（ToS）与所在地区法律；是否允许自动化访问由各产品自行判定。
- **风险自担**：使用本脚本可能导致账号被限流、风控或封禁，**作者不对任何账号风险、数据损失或间接损失负责**。
- **不含第三方二进制**：仓库不包含任何厂商二进制或私有组件；Qoder 的 `qoder_auth.wasm` 由 `extract-wasm.py` 在**你本机**从已安装的 CLI 中提取，不随仓库分发。
- **无任何隶属关系**：本项目与上述任何公司无关联、未获其背书。

## License

[MIT](LICENSE) © 2026 Ackermannn

## Security

凭据处理策略与漏洞报告方式见 [SECURITY.md](SECURITY.md)。
