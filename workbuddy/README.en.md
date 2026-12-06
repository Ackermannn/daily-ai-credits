# WorkBuddy Daily Auto-Claim AI Credits (claim.sh)

[中文](README.md) · [English](README.en.md)

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Status: experimental](https://img.shields.io/badge/Status-experimental-orange.svg)

An unattended daily sign-in / points-claiming script: it automatically locates the client runtime, calls the main sign-in script `scripts/signin.py`,
classifies the result and exits with the agreed exit codes; when authentication fails, it additionally captures a login link forensically so a human can complete authorization.

> ⚠️ **Authorization and credential reminder (read first)**
>
> - **Login authorization must be completed by the account owner**: the QR code / login link can only be opened and confirmed on your own device; neither this repository nor the script will or should store your login state.
> - **Do not share or commit credentials / tokens**: the login credential file (encrypted envelope), `token.json`, `state.json`, the log directory, and any file containing refreshToken / private key / account password must **never** be committed to the repository; the README also contains no real token or authorization link.
> - The script **only checks whether credential files exist and never reads their contents**; the captured login link goes only to stdout and is not written to a persistent log.

## Directory layout

```
workbuddy/
├── claim.sh          # 本脚本（入口）
├── README.md
└── scripts/
    └── signin.py     # 签到主脚本（由 claim.sh 调用，需与本目录同级的 scripts/ 下）
```

The script defaults to its **own directory** as the skill / script directory (`WB_SKILL_DIR`), i.e. `scripts/signin.py`
should live in the `scripts/` subdirectory next to claim.sh; this can be overridden with the `WB_SKILL_DIR` environment variable.

## Prerequisites

- Linux (x64), `bash`, `python3`
- The login-link forensic branch requires: `xdotool`, `Xvfb`
- The client self-healing install branch requires: `sudo` privileges and the ability to run `apt-get install` / `dpkg -i`
- WorkBuddy client has already been signed in on this machine (credential file exists); on first use, sign in manually in the client once first

## Deployment steps

1. Clone the repository and enter this directory:

   ```bash
   git clone <repo-url>
   cd daily-ai-credits/workbuddy
   ```

2. Confirm `scripts/signin.py` is in place, and adjust configurable environment variables as needed (see the list below).
3. Run once manually to verify:

   ```bash
   bash claim.sh
   ```

   - The last line is a human-readable conclusion; the auth-failure branch additionally outputs a `LOGIN_URL=<url>` line — open it on your own device to complete authorization.
4. Once the exit code matches expectations, wire it into the scheduled task (see below).

## Scheduled task recommendation

WorkBuddy is recommended to run daily at **00:05** (off the hour peak). crontab example:

```cron
# 分 时 日 月 周
5 0 * * * /bin/bash /absolute/path/to/daily-ai-credits/workbuddy/claim.sh >>/dev/null 2>&1
```

- The script itself **does not create** a crontab / systemd timer; scheduling is the responsibility of the upper-layer scheduler.
- To specify the client path, log path, etc., inject environment variables before the crontab line, e.g.:

  ```cron
  5 0 * * * WB_EXE=/opt/WorkBuddy/workbuddy /bin/bash /absolute/path/to/claim.sh >>/dev/null 2>&1
  ```

## Exit codes

The agreed convention aligns with the other two scripts in the repository; the script's exit code follows the classification result of the main flow:

Already aligned to the cross-vendor unified convention; the script's exit code follows the classification result of the main flow:

| exit code | Meaning | Retriable? | Current mapping |
| --- | --- | --- | --- |
| `0` | Already claimed / claimed this round / nothing to claim (success or idempotent success) | — | `CLAIMED`, `ALREADY` → 0 ✅ |
| `1` | Error / unclassified | Manual investigation as appropriate | `UNKNOWN` (runtime unavailable, unrecognized response, fallback unclassified, etc.) → 1 ✅ |
| `3` | Re-authorization required | Owner must sign in again | `AUTH` (auth / login state expired, 401, etc.) → 3 ✅ |
| `4` | Network failure / rate limiting | Retriable | `NETWORK` (disconnect, timeout, 429 rate limit, etc.) → 4 ✅ |
| `5` | Not eligible (no retry) | Do not retry | `NO_QUALIFY` (HTTP 403 / `FORBIDDEN`, account permission or campaign conditions not met) → 5 ✅ |

> Note: 403/FORBIDDEN is an eligibility-type rejection; per the unified convention it falls under `5` (no retry) and no longer maps to `1`; other `UNKNOWN` errors remain `1`, and `0/3/4` stay unchanged.

## Configurable environment variables

All variables can be overridden via the environment before invocation; when unset, the default in the table below applies (defaults are based on `$HOME` and the script's own directory, portable).

| Variable | Purpose | Default |
| --- | --- | --- |
| `WB_EXE` | Client executable; highest priority when explicitly set and executable | Unset → falls back to `WB_OPT_EXE` |
| `WB_AUTH` | Login credential file path (script only checks existence, never reads content) | `$HOME/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info` |
| `WB_SKILL_DIR` | Script directory, under which `scripts/signin.py` is the main sign-in script | The script's own directory (located via `dirname`) |
| `WB_LOG` | Persistent log file | `$HOME/workbuddy-claim.log` |
| `WB_XVFB_DISPLAY` | X display used for forensics | `:99` |
| `WB_CLIENT_LOG` | stdout log when the client is launched in the background | `$HOME/.local/share/workbuddy/claim-client.log` |
| `WB_FETCH_TIMEOUT` | Total timeout for the whole login-link forensic flow (seconds) | `90` |
| `STALE_OBSERVE` | Short observation window when reusing an already-running old client (seconds) | `15` |
| `WB_OPT_EXE` | Executable path installed under `/opt` (for testing / custom override) | `/opt/WorkBuddy/workbuddy` |
| `WB_PERSIST_EXE` | Persistent copy executable path (fallback when there is no `/opt` in the container) | `$HOME/.wb-runtime/WorkBuddy/workbuddy` |
| `WB_PERSIST_LIB` | Persistent copy fallback library directory (appended to `LD_LIBRARY_PATH`) | `$HOME/.wb-runtime/lib` |
| `WB_DEB_INDEX_URL` | Client deb directory index (self-healing install branch resolves the latest version) | `https://download.codebuddy.cn/workbuddy/saas/linux-x64-deb/` |
| `WB_INSTALL_DRY_RUN` | When set to `1`, the install branch only logs; does not download the deb or run `apt/dpkg` (dry-run acceptance) | `0` |
| `PY` | Python interpreter | `python3` |

## Runtime resolution order

Explicit `WB_EXE` (executable) → `/opt` install → persistent copy (`WB_PERSIST_EXE`) → if all are missing, enter the self-healing install branch;
after the install completes, run the selection logic once more.
