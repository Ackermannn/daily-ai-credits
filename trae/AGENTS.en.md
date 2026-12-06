# AGENTS.md — Trae CN Daily Sign-in for Credits (single-vendor deployment instructions)

[中文](AGENTS.md) · [English](AGENTS.en.md)

> **Task definition**: After reading this file, deploy the Trae CN daily sign-in script on this machine and wire up the scheduled task; for credential export that can only be completed by the account owner, hand control back to the user per "§4 Hard Stop E".
>
> This file covers Trae CN only. The cross-vendor master doc (unified exit code semantics, master troubleshooting table, report format) lives in the parent directory `../AGENTS.md`; when the user only wants this one installed, follow this file.

---

## 1. Prerequisite detection

First locate this directory (use a variable for the path; do not hard-code `/home/user`):

```bash
export TRAE_DIR="$HOME/daily-ai-credits/trae"   # 凭据 / 状态 / 日志都从这里派生
cd "$TRAE_DIR"
```

Run the table row by row; each item gives "check command + pass criterion + what to do if missing":

| # | Check item | Check command | Pass criterion | What to do if missing |
| --- | --- | --- | --- | --- |
| 1 | python3 | `python3 --version` | Version ≥ 3.8 | Ask the user to install Python 3 first, then retry |
| 2 | cryptography | `python3 -c 'import cryptography; print(cryptography.__version__)'` | Can import and print the version | Needed for RefreshToken silent renewal / ECDSA P-256 device signing; run the install command in §3 |
| 3 | Credential token.json | `test -f "$TRAE_DIR/token.json" && stat -c '%a %n' "$TRAE_DIR/token.json"` | File exists with permission bits `600` | Missing / unreadable / wrong permissions → Hard Stop E; the user must export in a signed-in Trae environment |

> `requests` is an optional dependency: preferred when installed; otherwise the script automatically falls back to the standard library `urllib`, and it does not block deployment.

---

## 2. Paths and environment variables

| Variable | Purpose | Default |
| --- | --- | --- |
| `TRAE_DIR` | Root directory holding credentials / state / logs; `token.json`, `state.json`, `logs/` are all derived from this directory | The script's own directory |

- `token.json`: real credential (Token / RefreshToken / device info / device key pair), **0600; never commit, never send externally**.
- `state.json`: non-sensitive runtime state (last result, device id, token length, etc.; no raw token stored).
- `logs/claim-YYYY-MM-DD.log`: one log file per day, one conclusion line per day; ERROR details are appended to the same day's log.
- Other parameters (`APP_VERSION`, `REQ_TIMEOUT`, `MAX_RETRY`, `CLOCK_SKEW`, etc.) are constants at the top of `claim.py`; edit the source directly when adjustment is needed.

---

## 3. Deployment steps (commands copy-pasteable)

```bash
# 1) 进入本目录（变量按实际 clone 位置改，不写死 /home/user）
export TRAE_DIR="$HOME/daily-ai-credits/trae"
cd "$TRAE_DIR"

# 2) 依赖（幂等：已装则跳过）
python3 -c 'import cryptography' 2>/dev/null || python3 -m pip install --user cryptography

# 3) 凭据权限收紧（文件缺失则走硬停点 E，不要自己造 token.json）
test -f token.json && chmod 0600 token.json && echo "CREDS_OK"

# 4) 语法自检（不联网、不写凭据）
bash -n claim.sh && python3 -m py_compile claim.py && echo "SYNTAX_OK"

# 5) 首次试跑
bash claim.sh
echo "exit=$?"
```

- To place credentials outside the script directory: `TRAE_DIR=/abs/path bash claim.sh`, and ensure `token.json` under that directory is 0600.
- `claim.sh` is a convenient entry that locates `claim.py` by its own directory, equivalent to `python3 claim.py`.

---

## 4. Hard Stop E: control must be handed back to the human

| # | Trigger scenario | What you must do | What you must never do |
| --- | --- | --- | --- |
| E | No `token.json` / file unreadable, or exit code 3 (both Token and RefreshToken unusable, refresh failed) | Ask the user to export credentials **in a Trae environment where they are signed in**, generate `token.json` and place it in `$TRAE_DIR`, then `chmod 0600 token.json`; after done, let the user reply "done" before retrying | Do not ask for the user's account password; do not use someone else's `token.json`; do not forge device fingerprint / device signature; do not pass CAPTCHA on their behalf; do not commit `token.json` to Git or send it externally |

**General red lines**: do not forge `MachineID` / `DeviceID` / device key pair; do not write any token, cookie, or authorization link into the repository, logs, or reports to third parties.

---

## 5. Acceptance criteria (must really run, not just read code)

```bash
# 1) 连跑两次；第二次必须是「今日已领」类结论且退出码 0
bash claim.sh; echo "first=$?"
bash claim.sh; echo "second=$?"     # second=0，结论为 今日已领 / 刚领到

# 2) 日志里查不到令牌原文（只应看到 *** 或字段名）
grep -nE 'eyJ[A-Za-z0-9_-]{20,}|[A-Za-z0-9_-]{40,}\.[A-Za-z0-9_-]{20,}\.' \
  "$TRAE_DIR"/logs/*.log 2>/dev/null | grep -v '\*\*\*' || echo "NO_TOKEN_IN_LOG"
```

> Without a real expired sample, mark the "automatic token renewal on expiry" item as "unverified"; do not claim it passed.

---

## 6. Exit code table and handling strategy

| exit code | Meaning | Handling strategy |
| --- | --- | --- |
| `0` | Success: already claimed today / just claimed this round (idempotent success) | Success, do not retry |
| `1` | Other non-network errors: response parse failure, business code non-0, missing result in refresh response, post-claim re-check not confirmed | Locate via logs; manual investigation as appropriate, do not retry blindly |
| `3` | Re-login required: both Token and RefreshToken unusable / refresh failed | **Stop and get a human**, follow Hard Stop E; do not auto-retry |
| `4` | Network failure / rate limiting: connect timeout, connection error, request exception, HTTP 429 / 5xx, refresh network failure | **Retriable**, interval ≥ 10 minutes; do not run concurrently on 429 |
| `5` | Not eligible: `enable=false` (campaign not open / not claimable) | **Do not retry**, clearly not claimable |

Mnemonic: **3 stop and get a human, 4 retriable, 5 do not retry**.

---

## 7. Scheduled task

Recommended once daily at **09:05** (UTC+8). cron line (replace `/ABS/PATH/TO` with the actual absolute path):

```cron
5 9 * * * /bin/bash /ABS/PATH/TO/daily-ai-credits/trae/claim.sh >> /ABS/PATH/TO/daily-ai-credits/trae/logs/cron.log 2>&1
```

- **The script itself does not create any scheduled task**; this is by design.
- If the platform has a native scheduling capability (schedule / cron tool) → use it, and state in the report "wired up + task ID".
- If the platform lacks this capability → **hand the cron line above to the user to install themselves**, clearly saying "I do not have the permission/capability to install it for you; please run `crontab -e` and paste it"; **do not claim it is wired up**.
- When the credential directory is outside the script directory, inject `TRAE_DIR=/abs/path` before the cron line.

---

## 8. Vendor-specific troubleshooting

| Symptom | Cause | Handling |
| --- | --- | --- |
| 401 / auth failure | The Authorization header used `Bearer` instead of the prescribed prefix | Trae's Authorization header **must be `Cloud-IDE-JWT <token>`** (already correctly implemented in `claim.py`'s `call_status` / `call_claim`); do not change it to `Bearer` |
| Renewal branch reports missing `cryptography` | Encryption library not installed on this machine | `python3 -m pip install --user cryptography`; if `--user` still reports externally-managed, add `--break-system-packages` or use a venv instead |
| `token.json` permissions are not 0600 | Not tightened after manual export | `chmod 0600 token.json`; the script also keeps 0600 when writing back atomically |
