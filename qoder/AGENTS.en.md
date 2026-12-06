# AGENTS.md — Qoder CN Daily Credits Auto-Claim (Single-Vendor Deployment Instructions)
[中文](AGENTS.md) · [English](AGENTS.en.md)

> **Task definition**: Deploy, self-check, trial-run, and accept the Qoder CN daily
> activity-claim scripts on this machine; hand control back to the user per
> "§3 Hard Stop" for the login authorization that only the account owner can complete.
> This file covers Qoder only. Login-authorization actions must go back to the human
> owner — do not ask for or fill in account passwords on their behalf, do not pass
> captchas for them, do not forge device fingerprints, and do not use another person's
> credentials.

---

## 1. Prerequisite checks

Set the directory variable first (**do not hardcode `/home/user`**; use the actual path
of the current user):

```bash
export QODER_BASE="$HOME/daily-ai-credits/qoder"   # 改成你本机 clone 的实际路径
cd "$QODER_BASE"
```

Run through each item; if something is missing, follow the "If missing" column:

| # | Check | Detection command | Pass criteria | If missing |
| --- | --- | --- | --- | --- |
| 1 | python3 | `python3 --version` | ≥ 3.8 (tested 3.12.11); standard library only, no pip install needed | Ask the user to install Python 3, then retry |
| 2 | node | `node --version` | ≥ 18 (tested v22.23.4); WASM decode runs on ESM | Ask the user to install Node 18+ (22 recommended) |
| 3 | Qoder CLI executable | `command -v qoderclicn \|\| ls "$HOME/.qoder-cn/bin/qoderclicn/qoderclicn-"*` | Prints an executable path (symlink or versioned binary) | **Hard Stop A** (§3) |
| 4 | Qoder login state | `test -f "$HOME/.qoder-cn/.auth/user" && echo yes` | Prints `yes` | **Hard Stop B** (§3) |
| 5 | git | `git --version` | Prints a version | Ask the user to install git (only needed to clone / update the repo) |

> CLI path resolution order (actual script implementation): `QODER_CLI` environment
> variable > `~/.local/bin/qoderclicn` symlink > glob
> `~/.qoder-cn/bin/qoderclicn/qoderclicn-*` (version not pinned).

---

## 2. Deployment steps (commands can be copied and run directly)

> **Order matters**: `wasm/qoder_auth.wasm` is a third-party binary extracted from the
> local CLI and **not distributed with the repo** (already in `.gitignore`); the
> extraction script must run first, otherwise the decoder is unavailable. Delivery order:
> dependency check → extract wasm → syntax self-check → redacted verification → trial
> run → §5 acceptance → §7 report.

Enter the directory first:

```bash
cd "$QODER_BASE"
```

### 2.1 Extract WASM (must run first, ahead of all self-checks)

```bash
python3 extract-wasm.py
echo "extract_exit=$?"
```

Exit codes: `0` = success (stdout prints
`OK: 写出 .../wasm/qoder_auth.wasm（N 字节；导出含 credential_storage_decrypt）`);
`1` = no valid wasm found (magic number / section structure / export table
`credential_storage_decrypt` validation failed); confirm the CLI is executable and
reasonably new, and if needed specify it explicitly with
`QODER_CLI=/abs/path/to/qoderclicn python3 extract-wasm.py`; `2` = CLI binary missing
or unreadable; go through **Hard Stop A** first — do not cobble together a third-party
binary.

### 2.2 Confirm the artifact is on disk

```bash
ls -l wasm/qoder_auth.wasm
```

The file should exist and be non-empty (the extraction script sets permission `0644`).

### 2.3 Syntax self-check (no network, no credential writes)

```bash
bash -n qoder-claim.sh && echo "SH_OK"
python3 -m py_compile qoder_claim.py auth_decode.py extract-wasm.py && echo "PY_OK"
node --check wasm/decode.mjs && node --check wasm/glue.mjs && echo "NODE_OK"
```

All three lines must print `SH_OK` / `PY_OK` / `NODE_OK` to pass; if any error appears,
fix the syntax first and do not proceed to the trial run.

### 2.4 Decoder redacted verification

```bash
node wasm/decode.mjs
```

Prints only a redacted summary JSON: `ok`, `accessTokenLen`, `refreshTokenLen`,
`expiresAt`, `refreshTokenExpiresAt`, `uid`, `loginMethod`; **no token body is ever
printed**. `ok: true` means the decoder and local login state are usable; `ok: false` or
a non-zero exit is troubleshooted per §6.

### 2.5 Trial claim run (idempotent, safe to rerun)

```bash
bash qoder-claim.sh
echo "exit=$?"
```

First stdout line: machine-readable JSON; second line: conclusion; exit code semantics per
§4.

### 2.6 Credential on-disk location and permissions

Credentials and machine identity are all **maintained by the Qoder CLI itself**; the
script only reads presence and structure and never writes any plaintext token:

- `~/.qoder-cn/.auth/user`: WASM-encrypted login-state source (decoder's first choice),
  `0600`, maintained by CLI.
- `~/.qoder-cn/.auth/machine_id`: key material (first 16 characters used in derivation),
  `0600`, maintained by CLI.
- `~/.qoder-cn/.auth/token.json`: flat-credential fallback candidate, `0600`, maintained
  by CLI.
- `~/.qoder-cn/umid-cache.json`: umid cache (machineCode / machineToken / machineType),
  `0600`, maintained by CLI.

The script does not write `accessToken` / `refreshToken` / `idToken` / `machineToken` /
cookies into the repo, logs, or stdout; token-like long strings are redacted to
`<redacted>` before output. `wasm/qoder_auth.wasm` is listed in `.gitignore`;
**do not commit it**. Default log `$HOME/qoder-cn-claim.log` (`QODER_LOG` can override).
Other override variables: `QODER_CREDS` / `QODER_NODE` / `QODER_SKILL_DIR` /
`QODER_REGION` / `QODER_API_BASE` / `QODER_FETCH_TIMEOUT` / `QODER_MACHINE_ID_FILE` /
`QODER_UMID_FILE` / `QODER_AUTH_DIR`, plus `PY`; defaults are in README.md.

---

## 3. Hard Stop: control must be handed back to the human

### Hard Stop A — No Qoder CN CLI on this machine

- **Trigger**: §1 item 3 finds no executable CLI; `extract-wasm.py` exit code 2;
  `qoder-claim.sh` reports "Qoder CLI runtime missing" (exit code 1).
- **Hand back to user**: explain "you need to install the Qoder CN CLI first and
  complete one login"; ask the user to install it from an official channel, run
  `qoderclicn login` once, then call you to continue.
- **Forbidden**: do not download `qoderclicn` binaries from third-party sources; do not
  use an unknown-version binary to cobble together wasm extraction.

### Hard Stop B — Not logged in / exit code 3 with a `LOGIN_URL=`

- **Trigger**: §1 item 4 has no `.auth/user`; or claiming returns exit code 3
  (`NO_AUTH` / `AUTH`: credentials missing / corrupted, or refresh still fails after
  401), and the machine-readable line `LOGIN_URL=<url>` appears on stdout.
- **Hand back to user**: give the user the `LOGIN_URL=` line **verbatim**, so they can
  open it in their own device's browser to complete authorization; remind them the link
  is one-time and time-limited. If `LOGIN_URL=` is empty (evidence gathering timed out /
  subprocess exited early), prompt the user to run `qoderclicn login` manually.
- **Forbidden**: do not click "Authorize" on the user's behalf; do not share / forward
  the authorization link, do not write it into logs / repo / screenshots / reports; do
  not use another person's credentials (account, token, cookie); do not forge
  `machine_id` / `machineToken` / device signatures; do not write any token, cookie, or
  authorization link into the repo, logs, or a report to a third party.

---

## 4. Exit code table and handling strategy

| exit code | Result class | Meaning | Handling strategy |
| --- | --- | --- | --- |
| `0` | `CLAIMED` / `ALREADY` / `NO_CAMPAIGN` | Claimed this run / already-claimed today idempotent success / nothing claimable this round | Success, no retry; do not resubmit the same day |
| `1` | `UNKNOWN` | Other unexpected status code, parse failure, runtime unavailable | Check logs to locate; do not retry blindly |
| `3` | `NO_AUTH` / `AUTH` | Credentials missing / corrupted, or refresh still fails after 401 | **Stop and get a human**, go through Hard Stop B; do not retry automatically |
| `4` | `NETWORK` | Unreachable, timeout, DNS failure, or 429 rate limit / processing | **Retryable** (interval ≥ 10 minutes); do not submit concurrently on 429 |
| `5` | `DENIED` | Server-side eligibility rejection (HTTP 403 eligibility / ineligible) | **Do not retry**; clearly not claimable |

> Mnemonic: **3 stop and get a human, 4 retryable, 5 do not retry**. `4` is always a
> network failure (retryable), `5` is the explicit ineligible case (no retry); the two
> never share a code.

---

## 5. Acceptance criteria (must actually run; code review alone is not enough)

### 5.1 Run twice in a row; the second run succeeds idempotently

```bash
bash qoder-claim.sh; echo "first=$?"
bash qoder-claim.sh; echo "second=$?"
```

The second run must reach an "already claimed today / nothing claimable" conclusion with
**exit code 0** (class `ALREADY` or `NO_CAMPAIGN`). If the first run is non-zero, handle
it per the §4 strategy first; do not treat a first-run failure as passing.

### 5.2 No raw tokens in logs

```bash
grep -nE 'eyJ[A-Za-z0-9_-]{20,}|[A-Za-z0-9_-]{40,}\.[A-Za-z0-9_-]{20,}\.' \
  "$HOME/qoder-cn-claim.log" 2>/dev/null \
  | grep -v '<redacted>' || echo "NO_TOKEN_IN_LOG"
```

Only `<redacted>` or field names should appear; a full JWT / long token appearing means
failure. If there is no real expiry sample for automatic token refresh, mark it
"unverified" — do not falsely report it as passing.

---

## 6. Troubleshooting quick reference

- **Endpoint 200 but campaign list is empty**: check the `Cosy-ClientType` header first;
  this header **must be `10`** (desktop; source `CLIENT_TYPE = "10"`). `13` is the CLI
  value and gets filtered into an empty list by the server; do not change it to 13.
- **`net::ERR_FAILED` / TLS handshake failure**: corporate proxy or TLS man-in-the-middle
  (MITM) interception; ask the user to verify the proxy / root certificate; do not
  bypass verification with `--insecure`.
- **Decoder broken after CLI upgrade / wasm validation fails**: the embedded wasm changes
  with version; rerun `python3 extract-wasm.py` to refresh `wasm/qoder_auth.wasm`, then
  redo the §2.3 self-check.
- **Exit code 3 with no `LOGIN_URL=`**: evidence-gathering link failed (timeout / login
  subprocess exited early); ask the user to complete authorization with
  `qoderclicn login` manually, then retry.
- **`node wasm/decode.mjs` decode failure**: confirm the wasm has been extracted and
  `~/.qoder-cn/.auth/machine_id` exists; after switching machines or clearing the
  persistent volume, the owner must log in again.

---

## 7. Scheduling and reporting

Campaigns refresh daily at **10:00** UTC+8. Suggested primary run at 10:10, with two
fallback rounds at 10:40 and 11:10 (covering the retry window for network failures / rate
limits). **The script itself creates no scheduled tasks** (no crontab / systemd timer /
launchd writes); scheduling is the caller's responsibility:

- If a native scheduling capability exists (Agent platform schedule / cron) → use the
  platform capability, and in the report state "attached + task ID".
- If no platform capability exists → **hand the cron lines below to the user to install
  themselves**, explicitly saying "I do not have permission / capability to install this
  for you; please run `crontab -e` and paste"; do not falsely report it as attached.
  Replace the path with the actual absolute path:

```cron
10 10 * * *  cd /abs/path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
40 10 * * *  cd /abs/path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
10 11 * * *  cd /abs/path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
```

When done, report a one-line conclusion; **do not paste tokens / authorization links**:

```
Qoder CN : 已部署 | 需授权（原因） | 失败（原因）
定时任务  : 已挂（方式/ID） | 未挂（已给用户 cron 行）
未验证项  : 令牌过期自动刷新（无过期样本）等
```
