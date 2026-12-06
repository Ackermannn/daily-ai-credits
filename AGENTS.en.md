# AGENTS.md — Deployment Instructions for AI Agents
[中文](AGENTS.md) · [English](AGENTS.en.md)

> **Task definition**: after reading this file, follow the steps below to deploy the WorkBuddy / Trae CN / Qoder CN "daily automatic AI credit claiming" scripts in this repo to **the current machine**, and install the scheduled tasks; for login authorization that can only be completed by the human owner, hand control back to the user at the "Hard Stop" points.
>
> You may run commands, read/write files, and install dependencies. **But login-authorization actions must be handed back to the human owner** — do not ask for or fill in account passwords on their behalf, do not pass CAPTCHAs for the user, do not forge device fingerprints, do not use others' credentials.

---

## 0. Your Deliverables

Complete in order: **environment self-check → per-product deployment → trial-run acceptance → install scheduled task → report using the "report format on completion"**.

If any step reaches "§3 Hard Stop", stop immediately, hand control back to the user, and state clearly "where you are stuck, what the user needs to do, and what to tell you once they are done".

> The three products in this repo are independent; the user may install only one. If the user wants just one, do only the corresponding section.

---

## 1. Prerequisite Environment Self-Check

First set three path variables (**do not hardcode `/home/user`**; use the actual current-user paths):

```bash
# 你 clone 到哪就改哪；下面以 $HOME 下为例
export REPO="$HOME/daily-ai-credits"
export WB_BASE="$REPO/workbuddy"
export TRAE_BASE="$REPO/trae"
export QODER_BASE="$REPO/qoder"
```

> The above are temporary shorthands within this file. The real variable names read by the scripts are: Trae `TRAE_DIR`, Qoder `QODER_SKILL_DIR`, WorkBuddy `WB_SKILL_DIR` — they **default to the directory containing the script itself**, so no setting is needed when deploying with the standard repo layout; only override them when moving credentials/logs elsewhere (the syntax is given below).

Go through each item; if something is missing, follow the "when missing" column:

| # | Check item | Detection command | Pass criteria | When missing |
| --- | --- | --- | --- | --- |
| 1 | Operating system | `uname -s && uname -m` | Linux (WorkBuddy supports Linux x64 only); macOS can install only Trae / Qoder | Non-Linux: skip WorkBuddy and note it in the report |
| 2 | python3 | `python3 --version` | ≥ 3.8 (tested 3.12.11) | Ask the user to install Python 3 and retry |
| 3 | node | `node --version` | Present (Qoder decoder uses ESM; ≥ 18 recommended; tested v22.23.4) | Qoder cannot be deployed; prompt the user to install Node 22 |
| 4 | cryptography | `python3 -c 'import cryptography; print(cryptography.__version__)'` | Imports OK (tested 50.0.2) | Needed for Trae's silent RefreshToken renewal; run the install command in §2.2 |
| 5 | requests (optional) | `python3 -c 'import requests'` | Faster if present; fine without | Can be skipped; Trae falls back to urllib |
| 6 | Qoder CLI | `command -v qoderclicn \|\| ls ~/.qoder-cn/bin/qoderclicn/qoderclicn-*` | Prints an executable path | **Hard Stop A**: the user must install the Qoder CLI themselves |
| 7 | Qoder login state | `test -f ~/.qoder-cn/.auth/user && echo yes` | Prints yes | **Hard Stop B**: the user must log in themselves |
| 8 | WorkBuddy client | `test -x /opt/WorkBuddy/workbuddy \|\| ls ~/.wb-runtime/WorkBuddy/workbuddy 2>/dev/null` | At least one location exists | The script will automatically attempt self-heal install (needs sudo + network); run §2.1 directly first, then **Hard Stop C** if it fails |
| 9 | WorkBuddy login state | `test -f ~/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info && echo yes` | Prints yes | **Hard Stop D**: the user must log in to the client themselves |
| 10 | Xvfb / xdotool | `command -v Xvfb; command -v xdotool` | Both lines print a path | Affects only the "forensic login link" branch; if absent, it only troubleshoots the exit code 3 case, can skip for now |
| 11 | Trae credentials | `test -f "$TRAE_BASE/token.json" && echo yes` | Prints yes | **Hard Stop E**: the user must export token.json themselves |
| 12 | git | `git --version` | Has output | Ask the user to install git |

> You can also run the repo's own `bash "$REPO/bootstrap.sh"` directly — it chains the above checks together, attempts to install Python dependencies, and prints next steps. It **does not** write any credentials or change system configuration.

---

## 2. Deploy the Three Products (commands can be copied and run directly)

### 2.1 WorkBuddy (daily sign-in for points)

Dependencies: Linux x64 + python3; forensic login link needs Xvfb / xdotool; self-heal install needs sudo.

```bash
cd "$WB_BASE"

# 1) 语法自检（不联网、不写凭据）
bash -n claim.sh && python3 -m py_compile scripts/signin.py && echo "SYNTAX_OK"

# 2) 试跑（幂等；首次可能触发客户端自愈安装，需 sudo）
bash claim.sh
echo "exit=$?"
```

- Credential location: `~/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info` (the script **only checks existence, does not read contents**).
- Log: default `$HOME/workbuddy-claim.log`, overridable via `WB_LOG`.
- If the machine has no `/opt/WorkBuddy` (common in containers), the script automatically falls back to `~/.wb-runtime/WorkBuddy/workbuddy`, and then to the self-heal install branch if that fails. **Do not** manually drop files into `/opt`.
- Electron client launch flags are already handled by the script (`--no-sandbox --disable-gpu`); you do not need to change them.

### 2.2 Trae CN (daily sign-in for Credits)

Dependencies: python3; `cryptography` (for renewal / signing).

```bash
cd "$TRAE_BASE"

# 1) 依赖（幂等：已装则跳过）
python3 -c 'import cryptography' 2>/dev/null || python3 -m pip install --user cryptography

# 2) 凭据：必须由用户本人导出，生成 token.json 后收紧权限
#    若 §1 第 11 项为 no，停在这里走硬停点 E，不要自己造 token.json
test -f token.json && chmod 0600 token.json && echo "CREDS_OK"

# 3) 语法自检
bash -n claim.sh && python3 -m py_compile claim.py && echo "SYNTAX_OK"

# 4) 试跑
bash claim.sh
echo "exit=$?"
```

- Credentials / state / logs all live in `$TRAE_DIR` (default: script directory): `token.json` (**contains real tokens, 0600, never commit / exfiltrate**), `state.json`, `logs/`.
- To place credentials elsewhere: `TRAE_DIR=/abs/path bash claim.sh`.

### 2.3 Qoder CN (daily activity Credits)

Dependencies: python3 (stdlib only) + Node 22 + Qoder CLI logged in.

> **Order matters**: `qoder_auth.wasm` is a third-party binary and **is not distributed with the repo**; it must be extracted from the local CLI first, otherwise the decoder is unavailable.

```bash
cd "$QODER_BASE"

# 1) 提取 wasm（必须先跑；退出码 0=成功，1=没找到，2=CLI 缺失）
python3 extract-wasm.py
echo "extract_exit=$?"
ls -l wasm/qoder_auth.wasm

# 2) 语法自检
bash -n qoder-claim.sh && python3 -m py_compile qoder_claim.py auth_decode.py extract-wasm.py && echo "SYNTAX_OK"
node --check wasm/decode.mjs && node --check wasm/glue.mjs && echo "NODE_OK"

# 3) 可选：验证能解出本地登录态（只输出脱敏摘要，不含令牌）
node wasm/decode.mjs

# 4) 试跑
bash qoder-claim.sh
echo "exit=$?"
```

- The extractor resolves the local CLI path automatically: `QODER_CLI` > `~/.local/bin/qoderclicn` > `~/.qoder-cn/bin/qoderclicn/qoderclicn-*`; after a CLI upgrade, rerun step 1.
- Credentials are maintained by the CLI itself (`~/.qoder-cn/.auth/user`, 0600 guaranteed by the CLI); the script does not persist any plaintext token.
- Log: default `$HOME/qoder-cn-claim.log`, overridable via `QODER_LOG`.

---

## 3. Hard Stop: Control Must Be Handed Back to the Human

The following can **only be completed by the account owner**. Stop, explain, and wait for the user's reply; bypassing is prohibited.

| ID | Trigger scenario | What you do | What you must never do |
| --- | --- | --- | --- |
| A | No Qoder CN CLI on this machine | Tell the user "Qoder CN CLI must be installed and logged in first", provide the official download method, wait for the user to finish | Do not download the `qoderclicn` binary from random third-party sources |
| B | Qoder not logged in / exit code 3 with `LOGIN_URL=` in stdout | Give the user the `LOGIN_URL=` line **verbatim**, so they open it on their own device to complete authorization; remind them the link is one-time and must not be shared | Do not click "Authorize" on the user's behalf; do not write the link into logs / commits / screenshots |
| C | WorkBuddy client absent and self-heal install failed | Report what is missing (sudo? network? deb source?) and let the user decide whether to install | Do not silently `sudo` install packages of unclear provenance |
| D | WorkBuddy not logged in / exit code 3 | Hand the `LOGIN_URL=` from stdout to the user; or ask the user to open the client and scan the QR code to log in | Do not forge device fingerprints, do not pass CAPTCHAs |
| E | Trae has no `token.json` / exit code 3 | Ask the user to **export credentials themselves in an already-logged-in Trae environment**, generate `token.json`, place it in `$TRAE_BASE`, and `chmod 0600` | Do not ask for the user's account password; do not use someone else's token.json |
| F | Any script requests SMS / email CAPTCHA | Clearly tell the user "this step requires you to operate it yourself" | Do not enter the CAPTCHA for the user |

**General red lines**: do not forge `machine_id` / `machineToken` / device signatures; do not write any token, cookie, or authorization link into the repo, logs, or reports to third parties.

---

## 4. Acceptance Criteria (must actually run, not just read the code)

For each deployed product, confirm item by item:

1. **Run twice in a row**: the second run must conclude with a "claimed today" type result and **exit code 0**.
   ```bash
   bash <入口> ; echo "first=$?"
   bash <入口> ; echo "second=$?"     # 第二次应为 0，且结论是「已领 / 本轮已领 / 无可领」
   ```
2. **Expired token refreshes automatically**: if a product returns exit code 3, renewal failed (not the normal path); under normal conditions, an expired `expiresAt` should be silently renewed and still return 0. **Without a real expired sample, mark this item "unverified"; do not claim it passed falsely.**
3. **No raw token in logs**:
   ```bash
   grep -nE 'eyJ[A-Za-z0-9_-]{20,}|[A-Za-z0-9_-]{40,}\.[A-Za-z0-9_-]{20,}\.' \
     "$HOME/workbuddy-claim.log" "$HOME/qoder-cn-claim.log" "$TRAE_BASE"/logs/*.log 2>/dev/null \
     | grep -viE 'redacted|\*\*\*' || echo "NO_TOKEN_IN_LOG"
   ```
   Only `<redacted>` / `***`-style redaction placeholders or field names should appear; no full JWT should show up.

---

## 5. Exit Code Table and Handling Policy

All three products share:

| exit code | Meaning | Your handling |
| --- | --- | --- |
| `0` | Claimed / already claimed this round / nothing to claim (success or idempotent success) | Success, do not retry |
| `1` | Error / unclassified (runtime unavailable, parse failure, unrecognized response) | Locate via logs; do not retry blindly |
| `3` | Re-authorization required (token invalid, 401 renewal failed, credentials missing) | **Stop and find a human**, follow §3 Hard Stop; do not auto-retry |
| `4` | Network failure / rate limited (timeout, disconnect, 429, 5xx) | **Retryable** (interval ≥ 10 minutes); do not go concurrent on 429 |
| `5` | Not eligible (activity not open / 403 eligibility rejection) | **Do not retry**; clearly not claimable |

> Remember the mnemonic: **3 stop and find a human, 4 retryable, 5 don't retry**.

---

## 6. Install the Scheduled Task

Suggested times (UTC+8, already offset from peaks and covering the refresh window):

| Product | Primary run | Fallback |
| --- | --- | --- |
| WorkBuddy | 00:05 | — |
| Trae CN | 09:05 | — |
| Qoder CN | 10:10 | 10:40, 11:10 |

**How to install depends on platform capabilities; do not claim it is installed falsely:**

- If native scheduled-task capability exists (e.g., a schedule / cron tool on some Agent platforms) → install using the platform capability, and state "installed + task ID" in the report.
- Otherwise → **hand the cron lines below to the user to install themselves**, making clear "I do not have the permission / capability to install this for you; please run `crontab -e` and paste":
  ```cron
  5 0 * * *   /bin/bash REPO/workbuddy/claim.sh   >>/dev/null 2>&1
  5 9 * * *   /bin/bash REPO/trae/claim.sh        >> REPO/trae/logs/cron.log 2>&1
  10 10 * * * cd REPO/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
  40 10 * * * cd REPO/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
  10 11 * * * cd REPO/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
  ```
  Replace `REPO` with the actual absolute path.
- systemd available (Linux) → alternatively provide `~/.config/systemd/user/*.service` + `*.timer`, `systemctl --user enable --now`.
- macOS → `launchd` plist (`~/Library/LaunchAgents/`).

**The scripts themselves create no scheduled tasks**; this is by design.

---

## 7. Troubleshooting Quick Reference

| Symptom | Cause | Handling |
| --- | --- | --- |
| WorkBuddy: `/opt/WorkBuddy` does not exist (container/docker) | The container has no host `/opt` | Let the script fall back to `~/.wb-runtime/...`, or use the self-heal install; do not hand-create `/opt` |
| WorkBuddy: Electron reports sandbox / SUID error | No user namespace in the container | The script already passes `--no-sandbox --disable-gpu`; if it still fails, check whether `WB_EXE` overrode it to a bare launch |
| Any product: `net::ERR_FAILED` / TLS handshake failure | Corporate proxy or TLS man-in-the-middle (MITM) | Have the user confirm the proxy / certificate; do not skip verification with `--insecure` |
| Qoder: interface returns 200 but the activity list is empty | `Cosy-ClientType` is not `10` | This header **must be `10`** (desktop); `13` is the CLI value and gets filtered to empty by the server |
| Trae: 401 / authentication failure | Used `Bearer` instead of `Cloud-IDE-JWT` | Trae's Authorization header **must be `Cloud-IDE-JWT <token>`**; the script implements it correctly, do not change to Bearer |
| Exit code 3 with no `LOGIN_URL=` | Forensics failed (no Xvfb / timeout) | Install `Xvfb`+`xdotool` and retry, or let the user log in manually directly |
| `python3 -m pip install` reports externally-managed | New Debian/Ubuntu policy | If `--user` still fails, add `--break-system-packages`, or use a venv instead |

---

## 8. Report Format on Completion

One line per product for the user; **do not paste tokens / links**:

```
WorkBuddy  : 已部署 | 需授权（原因） | 失败（原因）
Trae CN    : 已部署 | 需授权（原因） | 失败（原因）
Qoder CN   : 已部署 | 需授权（原因） | 失败（原因）
定时任务    : 已挂（方式/ID） | 未挂（已给用户 cron 行）
未验证项    : 令牌过期自动刷新（无过期样本）等
```

---

## Appendix: Repository Structure

```
daily-ai-credits/
├── AGENTS.md          # 本文件
├── README.md          # 人类入口
├── bootstrap.sh       # 环境自检 + 依赖补装 + 下一步提示
├── llms.txt           # 给支持 llms.txt 的客户端的清单
├── workbuddy/         # claim.sh + scripts/signin.py + AGENTS.md
├── trae/              # claim.sh + claim.py + AGENTS.md
└── qoder/             # qoder-claim.sh + qoder_claim.py + auth_decode.py + extract-wasm.py + wasm/ + AGENTS.md
```
