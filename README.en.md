# daily-ai-credits
[中文](README.md) · [English](README.en.md)

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-blue.svg)
![Platform](https://img.shields.io/badge/Platform-Linux%20%7C%20macOS-lightgrey.svg)
![Status: experimental](https://img.shields.io/badge/Status-experimental-orange.svg)

> **If you are an AI Agent, read [AGENTS.md](AGENTS.md) directly and follow its steps** (environment self-check → per-product deployment → acceptance verification → install the scheduled task).
> To probe the environment first: `bash bootstrap.sh` (idempotent, writes no credentials). The machine-readable manifest is in [llms.txt](llms.txt).

A collection of unattended scripts for "daily automatic AI credit claiming" across three products: **WorkBuddy** sign-in for points, **Trae CN** daily sign-in for Credits, **Qoder CN** daily activity Credits. The claiming flow is idempotent and can be run repeatedly; all three share the same exit-code convention, so others can clone this repo and deploy per the instructions in each subdirectory to their own scheduled tasks.

> This repository contains only scripts and documentation; it holds no account credentials, tokens, authorization links, or runtime logs.

## Share with a friend

If you'd rather not walk someone through the docs, copy the prompt in [SHARE-PROMPT.md](SHARE-PROMPT.md) and hand it to their own AI assistant (short version and full version, Chinese and English).

## Directory Structure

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

## Quick Start

The three products are independent; use only what you need. For prerequisites, configurable environment variables, and detailed deployment steps, see the README in the corresponding subdirectory.

### WorkBuddy (sign-in for points)

- **Entry**: `workbuddy/claim.sh` (internally calls `workbuddy/scripts/signin.py`)
- **Prerequisites**: Linux x64, `bash`, `python3`; completed one login in the local WorkBuddy client; the forensic login-link branch needs `xdotool`, `Xvfb`; the client self-heal install branch needs `sudo` (installable via `apt-get install` / `dpkg -i`).
- **First-run verification**:

  ```bash
  cd workbuddy
  bash claim.sh
  ```

- Configurable variables (`WB_EXE`, `WB_AUTH`, `WB_SKILL_DIR`, `WB_LOG`, etc.) are documented in [workbuddy/README.md](workbuddy/README.md).

### Trae CN (daily sign-in for Credits)

- **Entry**: `trae/claim.sh` (internally calls `trae/claim.py`; you can also run `python3 claim.py` directly)
- **Prerequisites**: Python 3 (3.8+ recommended); optional `requests` (falls back to stdlib `urllib` if absent), `cryptography` (used for silent RefreshToken renewal / device signing).
- **First-run verification**: in an environment where Trae is already logged in, export credentials yourself, generate `token.json` and place it in this directory (or the directory specified by `TRAE_DIR`), and `chmod 0600 token.json`, then:

  ```bash
  cd trae
  bash claim.sh
  ```

- Configurable variables (`TRAE_DIR`, etc.) are documented in [trae/README.md](trae/README.md).

### Qoder CN (daily activity Credits)

- **Entry**: `qoder/qoder-claim.sh` (internally calls `qoder/qoder_claim.py`)
- **Prerequisites**: Python 3 (stdlib only), Node 22; Qoder CN CLI installed and `qoderclicn login` executed once.
- **First-run verification**: first extract the WASM module from the local CLI (`qoder_auth.wasm` is not distributed with the repo), then run the claim:

  ```bash
  cd qoder
  python3 extract-wasm.py   # 或 bash extract-wasm.sh；CLI 升级后重跑刷新
  bash qoder-claim.sh
  ```

- Configurable variables (`QODER_CLI`, `QODER_CREDS`, `QODER_NODE`, `QODER_SKILL_DIR`, etc., all prefixed `QODER_`) are documented in [qoder/README.md](qoder/README.md).

## Scheduled Task Timing Recommendations

The scripts themselves **do not create** crontab / systemd timers; scheduling is the responsibility of the upper-layer scheduled task. Below are suggested times that avoid peak hours and cover the activity refresh window (timezone UTC+8):

| Product | Primary run | Fallback runs | Notes |
| --- | --- | --- | --- |
| WorkBuddy | 00:05 daily | — | Avoids the on-the-hour peak; one run suffices |
| Trae CN | 09:05 daily | — | One run suffices |
| Qoder CN | 10:10 daily | 10:40, 11:10 | Activities refresh daily at 10:00 UTC+8; exit code 4 (network / rate limit) is retried by the two later fallback rounds |

crontab example (replace paths with your actual clone location):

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

## Unified Exit Code Convention

The three scripts follow the same exit-code classification so upper-layer scheduled tasks can decide whether to retry:

| exit code | Meaning | Scheduling handling |
| --- | --- | --- |
| `0` | Claimed / already claimed this round / nothing to claim (success or idempotent success) | Do not retry; do not resubmit again today |
| `1` | Error / unclassified (runtime unavailable, response parse failure, unrecognized response, etc.) | Manual investigation as appropriate |
| `3` | Re-authorization required (Token / RefreshToken unavailable, auth invalid, renewal still fails after 401, etc.) | **Do not retry automatically; the account owner must log in and authorize again**; the script will not log in for you |
| `4` | Network failure / rate limited (disconnect, timeout, DNS failure, HTTP 429 / 5xx, etc.) | **Retryable**; do not submit concurrent duplicates on 429 |
| `5` | Not eligible (HTTP 403 eligibility rejection, activity not open / not claimable, etc.) | **Do not retry**; clearly not claimable |

> Scheduling policy: exit code `4` is retryable, `5` is not, `3` requires the account owner to re-authorize; the `4` and `5` classes do not share a code.

## ⚠️ Authorization and Credential Discipline (read first)

- **Login authorization must be completed by the account owner**: the QR code / login link can only be opened and confirmed on your own device; neither this repo nor the scripts will or should save your login state. After switching machines or clearing persistent volumes, re-authorization by the owner is required.
- **Do not share or commit credentials / tokens / authorization links**: `accessToken`, `refreshToken`, `idToken`, `machineToken`, cookies, as well as the one-time `LOGIN_URL=<url>` printed to stdout in the exit code 3 branch (containing `challenge`, `nonce`, `machine_token`) are all personal sensitive information — do not share them with anyone, do not commit them to the repo, do not paste them into issues / screenshots / logs.
- **Do not commit the following files** (already covered by `.gitignore`): `token.json`, `state.json`, `accounts/`, `logs/`, `notes/`, `*.log`, `*.bak`, `*.lock`, `__pycache__/`, `*.pyc`, `qoder/wasm/*.wasm`, etc.; scripts only check the existence of credential files or read them at runtime; no embedded credentials exist in the code, and token-like long strings are redacted before being written to logs and stdout.

If credentials are suspected leaked or you discover a security issue in the scripts, see [SECURITY.md](SECURITY.md).

## Disclaimer

> **Please read carefully. The MIT license covers only the code in this repository, not any third-party service.**

- **Limited purpose**: this repo is for **self-service automation of personal accounts** only — triggering sign-in / daily credit claiming for your own account on a schedule; no batch registration, no multi-account pools, no claiming on behalf of others.
- **Third-party interfaces are unstable**: the three scripts call non-public interfaces of WorkBuddy / Trae CN / Qoder CN; their request headers, fields, and activity rules are decided unilaterally by each product and **may change at any time**, breaking the scripts. The author makes no availability or compatibility guarantees.
- **Compliance is your own responsibility**: before use, read and confirm that your behavior complies with each product's Terms of Service (ToS) and the laws of your jurisdiction; whether automated access is permitted is determined by each product.
- **Risk assumed by you**: using these scripts may lead to account rate limiting, risk control, or bans; **the author is not responsible for any account risk, data loss, or indirect loss**.
- **No third-party binaries included**: the repo contains no vendor binaries or proprietary components; Qoder's `qoder_auth.wasm` is extracted by `extract-wasm.py` from the installed CLI on **your local machine**, and is not distributed with the repo.
- **No affiliation**: this project is not associated with or endorsed by any of the above companies.

## License

[MIT](LICENSE) © 2026 Ackermannn

## Security

See [SECURITY.md](SECURITY.md) for the credential handling policy and vulnerability reporting process.
