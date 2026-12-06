#!/usr/bin/env python3
"""
auth_decode.py — 复用 CLI 内置 WASM，从落盘的加密凭据 `.auth/user` 解出令牌。

背景：Qoder CN CLI 把登录态加密写进 `~/.qoder-cn/.auth/user`
（base64 文本，解码为 AES-256-GCM 密文）。密钥材料取 `.auth/machine_id`
字符串的前 16 个字符，WASM 内部再做 HKDF-SHA256 派生。本模块把 wasm 与
wasm-bindgen 胶水随技能目录一起携带，不依赖 /tmp 或容器内中间文件。

对外接口（供 qoder_claim.py 进程内调用）：
  - decode_credentials(auth_dir=None) -> dict | None
      返回 account 字典：accessToken / refreshToken / expiresAt(毫秒) /
      refreshTokenExpiresAt / uid / loginMethod。真实令牌只在 Python 进程内
      传递，绝不写日志、绝不进 CLI 输出。
  - summarize(account) -> dict
      脱敏摘要：只给令牌长度与非敏感字段。

命令行直接运行（CLI 脱敏模式）：
  python3 auth_decode.py
      输出一行脱敏 JSON（ok / 长度 / 有效期），不打印令牌本体。
"""

import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DECODE_MJS = SCRIPT_DIR / "wasm" / "decode.mjs"

DECODE_TIMEOUT = 20


class DecodeError(Exception):
    """解密流程失败（WASM 不可用 / 密文损坏 / 结构不符）。"""


def _node_bin() -> str:
    return os.environ.get("QODER_NODE", "node")


def decode_credentials(auth_dir: str = None) -> dict:
    """调用 Node 胶水解出令牌；失败返回 None（不抛异常给主流程）。

    返回字典与旧凭据结构对齐，便于 qoder_claim.py 统一消费：
    {"accessToken", "refreshToken", "expiresAt"(ms),
     "refreshTokenExpiresAt"(ms), "uid", "loginMethod"}。
    """
    env = dict(os.environ)
    if auth_dir:
        env["QODER_AUTH_DIR"] = str(auth_dir)
    try:
        proc = subprocess.run(
            [_node_bin(), str(DECODE_MJS), "--raw"],
            capture_output=True,
            text=True,
            timeout=DECODE_TIMEOUT,
            env=env,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    try:
        line = proc.stdout.strip().splitlines()[-1]
        data = json.loads(line)
    except (json.JSONDecodeError, IndexError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict) or not data.get("accessToken"):
        return None
    return data


def summarize(account: dict) -> dict:
    """脱敏摘要：不包含 accessToken / refreshToken 本体。"""
    if not account:
        return {}
    return {
        "accessTokenLen": len(account.get("accessToken") or ""),
        "refreshTokenLen": len(account.get("refreshToken") or ""),
        "expiresAt": account.get("expiresAt"),
        "refreshTokenExpiresAt": account.get("refreshTokenExpiresAt"),
        "uid": account.get("uid", ""),
        "loginMethod": account.get("loginMethod", ""),
    }


def main() -> int:
    account = decode_credentials()
    if not account:
        print(json.dumps({"ok": False, "reason": "decode_failed"}, ensure_ascii=False))
        return 3
    print(json.dumps({"ok": True, **summarize(account)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
