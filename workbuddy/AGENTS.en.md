# AGENTS.md — WorkBuddy Daily Sign-in (single-vendor deployment instructions)

[中文](AGENTS.md) · [English](AGENTS.en.md)

> **Task definition**: After reading this file, deploy the WorkBuddy daily sign-in script on this machine and wire up the scheduled task; for login authorization that can only be completed by the account owner, hand control back to the user per "§4 Hard Stop".
>
> This file covers WorkBuddy only. The cross-vendor master doc (unified exit code semantics, master troubleshooting table, report format) lives in the parent directory `../AGENTS.md`; when the user only wants this one installed, follow this file.

---

## 1. Prerequisite detection

First locate this directory (use a variable for the path; do not hard-code `/home/user`):

```bash
export WB_BASE="$HOME/daily-ai-credits/workbuddy"   # 按实际 clone 位置改
cd "$WB_BASE"
```

Run the table row by row; each item gives "check command + pass criterion + what to do if missing":

| # | Check item | Check command | Pass criterion | What to do if missing |
| --- | --- | --- | --- | --- |
| 1 | OS / architecture | `uname -s && uname -m` | Outputs `Linux` and `x86_64` | Non-Linux x64: WorkBuddy is unsupported; stop deployment and explain in the report |
| 2 | python3 | `python3 --version` | Version ≥ 3.8 | Ask the user to install Python 3 first, then retry |
| 3 | Client executable | `if [ -x /opt/WorkBuddy/workbuddy ] || [ -x "$HOME/.wb-runtime/WorkBuddy/workbuddy" ]; then echo CLIENT_OK; else echo CLIENT_MISSING; fi` | Outputs `CLIENT_OK` | If both are missing, `claim.sh` goes through self-healing install during the trial run (needs sudo + network); if self-healing fails → Hard Stop C |
| 4 | Login credential file | `test -f "$HOME/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info" && echo AUTH_OK || echo AUTH_MISSING` | Outputs `AUTH_OK` | The script only checks existence, never reads content; file missing → Hard Stop D, the user must sign in once in the client |
| 5 | Xvfb / xdotool | `command -v Xvfb; command -v xdotool` | Both lines output an executable path | Only affects the "login-link forensics" branch; can be skipped when missing; install with `sudo apt-get install -y xvfb xdotool` when needed |

> Client runtime resolution order (actual script implementation): explicit `WB_EXE` (executable) → `/opt/WorkBuddy/workbuddy` → `$HOME/.wb-runtime/WorkBuddy/workbuddy` → only if all are missing, enter the self-healing install branch.

---

## 2. Configurable environment variables (defaults apply when unset)

| Variable | Purpose | Default |
| --- | --- | --- |
| `WB_EXE` | Client executable; highest priority when explicitly set and executable | Unset → falls back to `WB_OPT_EXE` |
| `WB_AUTH` | Login credential file path (script only checks existence, never reads content) | `$HOME/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info` |
| `WB_SKILL_DIR` | Script directory, under which `scripts/signin.py` is the main sign-in script | The script's own directory |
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

---

## 3. Deployment steps (commands copy-pasteable)

```bash
# 1) 进入本目录（变量按实际 clone 位置改，不写死 /home/user）
export WB_BASE="$HOME/daily-ai-credits/workbuddy"
cd "$WB_BASE"

# 2) 补依赖：python3 必须有；Xvfb/xdotool 按需补（仅取证登录链接需要）
command -v python3 >/dev/null 2>&1 || { echo "需先安装 Python 3"; exit 1; }
command -v Xvfb >/dev/null 2>&1 || sudo apt-get install -y xvfb
command -v xdotool >/dev/null 2>&1 || sudo apt-get install -y xdotool

# 3) 语法自检（不联网、不写凭据）
bash -n claim.sh && python3 -m py_compile scripts/signin.py && echo "SYNTAX_OK"

# 4) 首次试跑（幂等；客户端缺失时可能触发自愈安装，需要 sudo）
bash claim.sh
echo "exit=$?"
```

- Credential default `$HOME/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info`; the script only checks existence, never reads content.
- Log default `$HOME/workbuddy-claim.log`, overridable via `WB_LOG`.
- The Electron client launch arguments already include `--no-sandbox --disable-gpu` by the script; do not manually change it to a bare launch.

---

## 4. Hard Stop: control must be handed back to the human

| # | Trigger scenario | What you must do | What you must never do |
| --- | --- | --- | --- |
| C | Both client executables are absent and self-healing install failed (no sudo permission / network unreachable / deb source unreachable) | Report what is missing (sudo? network? deb source?), ask the user whether to install | Do not silently `sudo` install packages of unknown origin; do not manually drop files into `/opt` |
| D | Credential file missing, or exit code 3 (AUTH / 401 / login state expired) | If stdout has `LOGIN_URL=<url>`: pass that line to the user **verbatim**, let them open it on their own device to complete authorization; remind them the link is one-time and must not be shared. If `LOGIN_URL=` is empty: ask the user to open the client and manually click Sign in to scan and log in | Do not forge device fingerprint / `machine_id` / `machineToken`; do not pass CAPTCHA or click authorization on their behalf; do not use someone else's credentials; do not ask for account password; do not write the login link into the repo, logs, or screenshots |

**General red lines**: do not forge device signatures; do not write any token, cookie, or authorization link into the repository, logs, or reports to third parties.

---

## 5. Acceptance criteria (must really run, not just read code)

```bash
# 1) 连跑两次；第二次必须是「今日已签」类结论且退出码 0
bash claim.sh; echo "first=$?"
bash claim.sh; echo "second=$?"     # second=0，结论为 领到积分 / 今日已签 / 无可领

# 2) 日志里查不到令牌原文（只应看到 [REDACTED] 或字段名）
grep -nE 'eyJ[A-Za-z0-9_-]{20,}|[A-Za-z0-9_-]{40,}\.[A-Za-z0-9_-]{20,}\.' \
  "${WB_LOG:-$HOME/workbuddy-claim.log}" 2>/dev/null \
  | grep -vi 'redacted' || echo "NO_TOKEN_IN_LOG"
```

> Without a real expired sample, mark the "automatic token renewal on expiry" item as "unverified"; do not claim it passed.

---

## 6. Exit code table and handling strategy

| exit code | Meaning | Handling strategy |
| --- | --- | --- |
| `0` | Claimed / claimed this round / nothing to claim (CLAIMED, ALREADY; success or idempotent success) | Success, do not retry |
| `1` | Error / unclassified (UNKNOWN: runtime unavailable, parse failure, unrecognized response) | Locate via logs; do not retry blindly |
| `3` | Re-authorization required (AUTH: login state expired, 401, credential missing) | **Stop and get a human**, follow Hard Stop D; do not auto-retry |
| `4` | Network failure / rate limiting (NETWORK: disconnect, timeout, 429, 5xx) | **Retriable**, interval ≥ 10 minutes; do not run concurrently on 429 |
| `5` | Not eligible (NO_QUALIFY: HTTP 403 / FORBIDDEN, account permission or campaign conditions not met) | **Do not retry**, clearly not claimable |

Mnemonic: **3 stop and get a human, 4 retriable, 5 do not retry**.

---

## 7. Scheduled task

Recommended once daily at **00:05** (UTC+8, off the hour peak). cron line (replace `/ABS/PATH/TO` with the actual absolute path):

```cron
5 0 * * * /bin/bash /ABS/PATH/TO/daily-ai-credits/workbuddy/claim.sh >>/dev/null 2>&1
```

- **The script itself does not create any scheduled task**; this is by design.
- If the platform has a native scheduling capability (schedule / cron tool) → use it, and state in the report "wired up + task ID".
- If the platform lacks this capability → **hand the cron line above to the user to install themselves**, clearly saying "I do not have the permission/capability to install it for you; please run `crontab -e` and paste it"; **do not claim it is wired up**.
- To inject variables, add them before the cron line, e.g. `WB_EXE=/opt/WorkBuddy/workbuddy /bin/bash ...`.

---

## 8. Vendor-specific troubleshooting

| Symptom | Cause | Handling |
| --- | --- | --- |
| `/opt/WorkBuddy` absent (common in container / docker scenarios) | The container has no host `/opt` | Let the script fall back to `$HOME/.wb-runtime/WorkBuddy/workbuddy`, or go through self-healing install; do not hand-craft `/opt` |
| Electron reports sandbox / SUID error | No user namespace in the container | The script already passes `--no-sandbox --disable-gpu`; if it still fails, check whether `WB_EXE` was overridden to a bare launch |
| `net::ERR_FAILED` / TLS handshake failure | Corporate proxy or TLS man-in-the-middle (MITM) | Ask the user to confirm proxy / certificate; do not add `--insecure` to skip verification |
| exit code 3 and `LOGIN_URL=` empty | Forensics failed (no Xvfb / timeout / main window not located) | Install `Xvfb` + `xdotool` and retry, or just let the user sign in manually in the client |
