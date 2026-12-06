# Trae CN Daily Auto Sign-in for Credits

[中文](README.md) · [English](README.en.md)

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Status: experimental](https://img.shields.io/badge/Status-experimental-orange.svg)

Unattended Trae CN (api.trae.cn) daily sign-in script: checks sign-in status, claims if unclaimed, then re-checks the result; when the Token is near expiry, silently renews it with the RefreshToken, writes the credential back atomically and keeps `0600` permissions.

## Overview

- `claim.py`: main logic (status check → claim → re-check → renewal → write log/state).
- `claim.sh`: convenient entry that locates `claim.py` by the script's own directory, easy for cron to call.
- Credentials, state, and logs all live in the script's directory (overridable via the `TRAE_DIR` environment variable):
  - `token.json`: credential file (**contains Token / RefreshToken / device info / device key pair; never commit**).
  - `state.json`: non-sensitive runtime state (last result, device id, token length, etc.; no raw token stored).
  - `logs/`: one `claim-YYYY-MM-DD.log` per day.

## Prerequisites

- Python 3 (3.8+ recommended).
- Optional dependencies:
  - `requests`: preferred when installed; otherwise automatically falls back to the standard library `urllib`.
  - `cryptography`: only used for RefreshToken silent renewal and ECDSA P-256 device signing.
  - Install: `pip install requests cryptography`

## Deployment steps

> ⚠️ **Login authorization must be completed by the owner; do not share or commit credentials / tokens, and do not paste them into the README or an issue.**

1. Clone the repository, enter this directory:
   ```bash
   cd daily-ai-credits/trae
   ```
2. **The owner exports credentials in an environment where Trae is already signed in**, generates `token.json` and places it in this directory (or the directory specified by `TRAE_DIR`), then tightens permissions:
   ```bash
   chmod 0600 token.json
   ```
   The script only reads the real token from this file at runtime; no embedded credentials exist in the code.
3. Run once manually to verify:
   ```bash
   bash claim.sh
   # 或
   python3 claim.py
   ```
4. Deployment succeeds when you see the conclusion line and exit code `0` (already claimed today / just claimed).

## Scheduled task recommendation

Trae is recommended to run once daily at **09:05**. crontab example (replace the path with the actual clone location):

```cron
5 9 * * * /path/to/daily-ai-credits/trae/claim.sh >> /path/to/daily-ai-credits/trae/logs/cron.log 2>&1
```

> If you put credentials/state outside the script directory, inject `TRAE_DIR` before the command, e.g.:
> `TRAE_DIR=/opt/trae-claim /path/to/claim.sh`

## Exit codes

This script's exit codes **are aligned to the cross-vendor unified convention**:

| exit code | Meaning | Retriable? |
| --- | --- | --- |
| `0` | Success: already claimed today / just claimed this round (idempotent success) | — |
| `1` | Other non-network errors: response parse failure, business code non-0, missing result in refresh response, post-claim re-check not confirmed, etc. | Retriable as appropriate |
| `3` | Re-authorization required: both Token and RefreshToken unusable / refresh failed | No; owner must sign in again |
| `4` | Network failure / rate limiting: connect timeout, connection error, request exception, HTTP 429 / 5xx, refresh network failure, etc. | Yes, retriable |
| `5` | Not eligible: `enable=false` (campaign not open / not claimable) | No, do not retry |

> Cron orchestration recommendation: retry on `4`, do not retry on `5`; `3` requires manual sign-in and re-authorization.

## Configurable environment variables

| Variable | Default | Description |
| --- | --- | --- |
| `TRAE_DIR` | Script's own directory | Overrides the root directory holding credentials / state / logs; `token.json`, `state.json`, `logs/` are all derived from this directory. |

Other parameters (`APP_VERSION`, `REQ_TIMEOUT`, `MAX_RETRY`, `CLOCK_SKEW`, etc.) are constants inside the script; to adjust them, edit the top of `claim.py` directly.

## Security reminders

- `token.json` is a real credential; **strictly forbidden to commit to Git or send externally**; recommended to add `token.json`, `state.json`, `logs/` to `.gitignore`.
- Script logs and state files already redact sensitive fields (token, refreshToken, UserJwt, private key, Authorization, etc.); raw tokens are not recorded.
- If exit code is `3`, authorization has expired; the owner must sign in again and export a new `token.json`.
