# Security Policy
[中文](SECURITY.md) · [English](SECURITY.en.md)

## This repository stores no credentials

This repository **contains only scripts and documentation** — no account credentials,
tokens, cookies, private keys, authorization links, or runtime logs. The `.gitignore` in
the repo explicitly blocks:

```
token.json  state.json  accounts/  logs/  notes/
*.log  *.bak  *.lock  __pycache__/  *.pyc  .qoder-cn/
qoder/wasm/*.wasm        # 第三方二进制，由本机 CLI 提取生成
```

## Credentials live only on the local machine, with permissions tightened as much as possible

- **Qoder CN**: login state is maintained by the Qoder CLI itself in
  `~/.qoder-cn/.auth/user`; the script only reads, never writes; the derived
  `token.json` (if any) is written by the script with `0600`.
- **Trae CN**: credentials are `$TRAE_DIR/token.json`; **ensure `chmod 0600`**; the
  scripts contain no embedded tokens and read them only at runtime.
- **WorkBuddy**: the credential file is only checked for **existence**; the script does
  not read its contents.
- The scripts of all three vendors redact token-like long strings before logging and
  stdout output (`<redacted>` / `***`); the one-time `LOGIN_URL=<url>` in the
  exit-code-3 branch goes only to stdout and is never written to a persistent log.

## What not to do

- Do not commit `token.json`, `state.json`, `logs/`, `accounts/` to any repo, or paste
  them into issues / PRs / screenshots.
- Do not share the `LOGIN_URL=` authorization link (including `challenge`, `nonce`,
  `machine_token`) — it is a one-time credential.
- Do not commit the `qoder_auth.wasm` extracted from the CLI (third-party binary, and
  tied to a specific CLI version).

## Reporting a vulnerability or leak

- **Suspected credential leak**: immediately stop using the scripts on that machine,
  delete the local `token.json` / `~/.qoder-cn/.auth/user`, then **log in and
  re-authorize in the corresponding product** to invalidate the old token — merely
  deleting the file does not guarantee the server-side token has been revoked.
- **Script security issues** (e.g., missing log redaction, a token accidentally written
  to disk, path traversal): report privately through the repo's
  **Security → Report a vulnerability** (Private vulnerability reporting) on GitHub, or
  describe only the symptom in an issue, **without attaching any real token**.
- When reporting, please include: affected files and line numbers, reproduction steps,
  and a description of the redaction you have already applied.

## Scope of support

This repo is a personal self-service automation script; **no commitment** is made
regarding the stability or security boundary of third-party interfaces; third-party
interfaces may change at any time. See the Disclaimer section of the README for details.
