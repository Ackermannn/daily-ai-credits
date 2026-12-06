# Qoder CN Daily Auto-Claim for Credits
[中文](README.md) · [English](README.en.md)

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Status: experimental](https://img.shields.io/badge/Status-experimental-orange.svg)

A set of unattended scripts to claim the daily activity Credits on a Qoder CN account.
It uses only the Python standard library and built-in Node capabilities; no `pip install`
is required. The claiming flow is idempotent and safe to rerun.

## Overview

- Read local OAuth credentials (prefer the built-in WASM decoder to decrypt the latest
  token live from `.auth/user`, fall back to the flat `token.json`, then to the legacy
  nested oauth file);
- Fetch the campaign list with the full set of risk-control headers:
  `GET /sash/api/v1/me/campaigns`;
- Only issue `POST .../claim` for campaigns with `actionType=CLAIM_BENEFIT` that are
  unclaimed and within the current round window; no POST for browse / task campaigns;
- Idempotent claiming: already-claimed campaigns, or repeat claims rejected by the server,
  are all classified as "claimed this round" (exit code 0);
- Auth failure, network failure, explicit ineligibility, and other failures are
  classified into fixed exit codes, so the scheduler can decide whether to retry as a
  fallback.

## Prerequisites

1. **Qoder CN CLI installed and logged in once**: `qoderclicn login` has been run and
   local credentials are on disk. The script does not log you in; an unauthenticated
   environment only yields a "needs re-authorization" conclusion.
2. **Python 3** (`python3 --version` available; standard library only).
3. **Node 22** (`node` available); WASM decryption is invoked through the Node glue layer.

## Directory structure

```
qoder/
├── qoder-claim.sh      # 自愈包装入口：运行时/凭据检查、退出码分类、日志落盘
├── qoder_claim.py      # 领取主逻辑（仅 Python 标准库）
├── auth_decode.py      # WASM 解码器 Python 入口（进程内调用 / 脱敏 CLI 模式）
├── extract-wasm.py     # 从 CLI 单文件二进制提取 qoder_auth.wasm（纯标准库）
├── extract-wasm.sh     # extract-wasm.py 的薄封装
├── README.md
└── wasm/
    ├── decode.mjs      # 解码器薄封装（脱敏摘要 / --raw 进程内通道）
    ├── glue.mjs        # wasm-bindgen 胶水代码
    └── qoder_auth.wasm # 提取脚本生成；第三方二进制，不随仓库分发
```

## Deployment steps

> `qoder_auth.wasm` is a third-party binary extracted from the local CLI; it is **not
> committed to the repo**. Run the extraction script once before first use.

1. Enter this directory:

   ```bash
   cd qoder
   ```

2. Extract the WASM module (pick one):

   ```bash
   python3 extract-wasm.py
   # 或
   bash extract-wasm.sh
   ```

   - CLI path resolution order: first CLI argument > `QODER_CLI` environment variable >
     `~/.local/bin/qoderclicn` > glob `~/.qoder-cn/bin/qoderclicn/qoderclicn-*`;
   - The script locates the wasm-header base64 anchor in the binary, then validates the
     magic number, section structure, and export table (including
     `credential_storage_decrypt`) after decoding; only on a match does it write
     `wasm/qoder_auth.wasm`;
   - After a CLI version upgrade, rerun this command once to refresh the wasm.

3. (Optional) Verify that the decoder can decrypt the local login state, printing only a
   redacted summary:

   ```bash
   node wasm/decode.mjs
   ```

4. Daily claiming (idempotent, safe to rerun):

   ```bash
   bash qoder-claim.sh
   ```

## Scheduling recommendation

Campaigns refresh daily at **10:00** UTC+8. Suggested primary run at 10:10, with two
fallback rounds at 10:40 and 11:10. Crontab example (replace the path with your actual
local path):

```cron
10 10 * * *  cd /path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
40 10 * * *  cd /path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
10 11 * * *  cd /path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
```

- Exit codes 0 / 3 / 5 need no retry; exit code 4 (network failure / rate limit) can be
  retried in the later two fallback rounds;
- The script itself does not create crontab / systemd timer / launchd entries; scheduling
  is the caller's responsibility.

## Exit code reference

| exit code | Result class | Meaning | Retry? |
| --- | --- | --- | --- |
| `0` | `CLAIMED` | Claim succeeded this run; the claim request was accepted | No (do not resubmit the same day) |
| `0` | `ALREADY` | Daily campaign already claimed, or repeat claim rejected by the server (idempotent success) | No |
| `0` | `NO_CAMPAIGN` | Empty list, or only browse / task campaigns remain; nothing claimable this round | No; wait for the next refresh |
| `1` | `UNKNOWN` | Other unexpected status code or unclassified exception; inspect logs and response body | Case by case |
| `3` | `NO_AUTH` / `AUTH` | Credentials missing / corrupted, or re-refresh still fails after 401; requires manual re-authorization | No; log in again first |
| `4` | `NETWORK` | Unreachable, timeout, DNS failure, or HTTP 429 rate limit / processing | **Retryable**; on 429 do not submit concurrent repeats |
| `5` | `DENIED` | Server-side eligibility rejection (HTTP 403 eligibility / ineligible, not claimable) | **Do not retry**; clearly not claimable |

> Decision rule: `4` is always a network failure (retryable), `5` is the explicit
> ineligible case (no retry); the two never share a code.

## Configurable environment variables (all prefixed `QODER_`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `QODER_CLI` | `~/.local/bin/qoderclicn`, fallback glob `~/.qoder-cn/bin/qoderclicn/qoderclicn-*` | Path to the CLI executable |
| `QODER_CREDS` | Decoder live-decrypt → `~/.qoder-cn/.auth/token.json` (fallback to legacy nested oauth file) | Credential file path; once set explicitly, the decoder and fallback candidates are skipped |
| `QODER_NODE` | `node` | Node executable used to invoke the decoder |
| `QODER_SKILL_DIR` | Directory containing the script itself | `qoder_claim.py` under it is the main script |
| `QODER_LOG` | `~/qoder-cn-claim.log` | Persistent log file |
| `QODER_REGION` | First account | Select region when using a nested multi-account structure |
| `QODER_API_BASE` | `https://openapi.qoder.com.cn` | API base URL (for testing) |
| `QODER_FETCH_TIMEOUT` | `30` | Total timeout in seconds for fetching the authorization link |
| `QODER_MACHINE_ID_FILE` | `~/.qoder-cn/.auth/machine_id` | Machine identity ID file |
| `QODER_UMID_FILE` | `~/.qoder-cn/umid-cache.json` | umid cache file (machineCode / machineToken / machineType) |
| `QODER_AUTH_DIR` | `~/.qoder-cn/.auth` | Directory the decoder reads credentials and machine identity from (internal use) |

Additionally, `PY` overrides the Python interpreter (default `python3`).

## ⚠️ Authorization and credential discipline

- **Login authorization must be completed by the account owner**: `qoderclicn login` is
  an interactive browser flow; the script does not click confirm on your behalf. Login
  state cannot self-heal; after switching machines or clearing the persistent volume, the
  owner must re-authorize.
- **Do not share credentials / tokens**: `accessToken`, `refreshToken`, `idToken`,
  `machineToken`, cookies, and the one-time authorization link printed as
  `LOGIN_URL=` (including `challenge`, `nonce`, `machine_token`) are all personal
  sensitive information — do not share with anyone, commit to a repo, or paste into
  issues / screenshots / logs.
- This directory contains no credential files; token-like long strings are redacted in
  logs and stdout before output.
- The authorization link only appears on the stdout `LOGIN_URL=<url>` line of the
  exit-code-3 branch; temporary evidence files are deleted after use and are not written to
  a persistent volume.
