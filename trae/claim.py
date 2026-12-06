#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Trae CN 每日签到领 credits —— 无人值守脚本。

路径（可移植，默认与脚本同目录，可用环境变量 TRAE_DIR 覆盖）：
  BASE        脚本所在目录（或 TRAE_DIR 指定目录）
  token.json  凭证（0600），含 Token / RefreshToken / 设备信息 / 设备密钥对
  state.json  非敏感状态（上次结果、设备 id、刷新时间等，不存 token 原文）
  logs/       一天一个 claim-YYYY-MM-DD.log，每天一行结论，ERROR 细节追加到同一天日志

退出码（已对齐跨家统一约定）：
  0  已领（今日已领 或 本次刚领到）
  1  其他非网络异常：解析失败、业务 code 非 0、复查未确认等
  3  需要登录：token 与 refresh 都不可用
  4  网络失败 / 限流（待重试）
  5  无资格（enable=false，不重试）
"""

import base64
import datetime as dt
import json
import os
import re
import secrets
import socket
import sys
import time

# ---------------------------------------------------------------------------
# 路径与常量
# ---------------------------------------------------------------------------
BASE = os.environ.get("TRAE_DIR") or os.path.dirname(os.path.abspath(__file__))
TOKEN_FILE = os.path.join(BASE, "token.json")
STATE_FILE = os.path.join(BASE, "state.json")
LOG_DIR = os.path.join(BASE, "logs")

API_BASE = "https://api.trae.cn"
STATUS_PATH = "/trae/api/v2/ug/checkin_credits/status"
CLAIM_PATH = "/trae/api/v2/ug/checkin_credits/claim"
EXCHANGE_PATH = "/trae/api/v3/oauth/ExchangeToken"

APP_VERSION = "3.4.28"
REQ_TIMEOUT = 20
MAX_RETRY = 2              # 网络错误重试次数（指数退避 1s / 2s）
CLOCK_SKEW = 5 * 60        # JWT 本地校验留 5 分钟时钟偏移

EXIT_OK = 0
EXIT_NEED_LOGIN = 3
EXIT_NETWORK = 4          # 网络失败 / 限流，待重试
EXIT_NOT_ELIGIBLE = 5     # 无资格（enable=false），不重试
EXIT_ERROR = 1

# 这些字段任何日志 / stdout / state 里都不允许出现原文
SENSITIVE_KEYS = {
    "token", "refreshtoken", "userjwt", "authcode", "codeverifier",
    "privatekeypem", "privatekey", "authorization", "x-cloudide-token",
}

# 探测是否有 requests，没有就退回 urllib
try:
    import requests  # type: ignore
    _HAS_REQUESTS = True
except ImportError:
    _HAS_REQUESTS = False


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def now_local() -> dt.datetime:
    return dt.datetime.now().astimezone()


def iso_now() -> str:
    return now_local().isoformat(timespec="seconds")


def log_file_path() -> str:
    day = now_local().strftime("%Y-%m-%d")
    return os.path.join(LOG_DIR, f"claim-{day}.log")


def append_log(line: str) -> None:
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(log_file_path(), "a", encoding="utf-8") as f:
        f.write(line.rstrip("\n") + "\n")


def redact(obj):
    """递归脱敏：敏感键替换为 ***；字符串里若疑似 JWT 也打码。"""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if str(k).lower() in SENSITIVE_KEYS:
                out[k] = "***"
            else:
                out[k] = redact(v)
        return out
    if isinstance(obj, list):
        return [redact(x) for x in obj]
    if isinstance(obj, str):
        # 形如 xxx.yyy.zzz 的三段 JWT 直接打码，避免误打进日志
        if re.fullmatch(r"[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+", obj):
            return "***"
        return obj
    return obj


def safe_dump(obj) -> str:
    try:
        return json.dumps(redact(obj), ensure_ascii=False)
    except Exception:
        return "<unserializable>"


def jwt_exp_seconds(token: str):
    """本地解析 JWT payload 的 exp；失败返回 None。"""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload))
        exp = data.get("exp")
        return int(exp) if exp is not None else None
    except Exception:
        return None


def token_len(token) -> int:
    return len(token) if isinstance(token, str) else 0


# ---------------------------------------------------------------------------
# 状态文件（只写非敏感信息）
# ---------------------------------------------------------------------------
def load_state() -> dict:
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state: dict) -> None:
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE_FILE)


# ---------------------------------------------------------------------------
# 凭证读写（原子写回，保持 0600）
# ---------------------------------------------------------------------------
def load_token() -> dict:
    with open(TOKEN_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("token.json 结构非法")
    return data


def atomic_write_token(data: dict) -> None:
    os.makedirs(BASE, exist_ok=True)
    tmp = TOKEN_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, TOKEN_FILE)
    os.chmod(TOKEN_FILE, 0o600)


# ---------------------------------------------------------------------------
# HTTP 层（requests 优先，urllib 兜底；网络错误指数退避重试）
# ---------------------------------------------------------------------------
class NetError(Exception):
    """传输层网络失败 / 超时 / 限流，退出码 4（可重试）。"""
    pass


class ProtocolError(Exception):
    """解析失败 / 业务 code 非 0 / 协议缺字段等非网络异常，退出码 1。"""
    pass


class RefreshInvalid(Exception):
    pass


def _http_post(url: str, headers: dict, body: dict) -> dict:
    last_err = None
    for attempt in range(MAX_RETRY + 1):
        try:
            if _HAS_REQUESTS:
                resp = requests.post(url, headers=headers, json=body, timeout=REQ_TIMEOUT)
                status = resp.status_code
                text = resp.text
            else:
                import urllib.error
                import urllib.request
                req = urllib.request.Request(
                    url, data=json.dumps(body).encode("utf-8"),
                    headers=headers, method="POST",
                )
                try:
                    with urllib.request.urlopen(req, timeout=REQ_TIMEOUT) as r:
                        status = r.status
                        text = r.read().decode("utf-8", errors="replace")
                except urllib.error.HTTPError as e:
                    status = e.code
                    text = e.read().decode("utf-8", errors="replace")
            # 429 限流 / 5xx 服务端临时故障归为网络类失败，退出码 4（可重试）
            if status == 429 or status >= 500:
                raise NetError(f"限流/服务端临时故障: http={status}")
            try:
                return {"http_status": status, "json": json.loads(text)}
            except json.JSONDecodeError:
                return {"http_status": status, "json": None, "raw": text[:500]}
        except (socket.timeout, TimeoutError, ConnectionError, OSError) as e:
            last_err = e
            if attempt < MAX_RETRY:
                time.sleep(1.0 * (2 ** attempt))
                continue
            raise NetError(f"网络错误: {type(e).__name__}: {e}")
        except Exception as e:  # requests 内部异常等
            last_err = e
            if attempt < MAX_RETRY:
                time.sleep(1.0 * (2 ** attempt))
                continue
            raise NetError(f"请求异常: {type(e).__name__}: {e}")
    raise NetError(str(last_err))


def common_headers(token: dict) -> dict:
    dev = token.get("Device", {})
    return {
        "Content-Type": "application/json",
        "x-device-id": dev.get("DeviceID", ""),
        "x-device-type": dev.get("OSInfo", "linux"),
        "x-os-version": dev.get("OSVersion", ""),
        "x-app-version": dev.get("ClientVersion", APP_VERSION),
    }


# ---------------------------------------------------------------------------
# 刷新分支
# ---------------------------------------------------------------------------
def _device_info(token: dict) -> dict:
    dev = token.get("Device", {})
    return {
        "DeviceID": dev.get("DeviceID", ""),
        "MachineID": dev.get("MachineID", ""),
        "PlatformCode": dev.get("PlatformCode", "IDE_PC"),
        "DeviceType": dev.get("DeviceType", "PC"),
        "DeviceName": dev.get("DeviceName", ""),
        "DeviceModel": dev.get("DeviceModel", ""),
        "ClientVersion": dev.get("ClientVersion", APP_VERSION),
        "DevicePublicKey": dev.get("DevicePublicKey", ""),
        "DeviceBrand": dev.get("DeviceBrand", ""),
        "DeviceCPU": dev.get("DeviceCPU", ""),
        "OSInfo": dev.get("OSInfo", "linux"),
        "OSVersion": dev.get("OSVersion", ""),
    }


def _device_proof(token: dict, client_id: str, refresh_token: str) -> dict:
    """复刻客户端 EHe：ECDSA P-256 SHA256 签名，DER -> base64。"""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    priv_pem = token["Device"]["PrivateKeyPEM"].encode("utf-8")
    priv = serialization.load_pem_private_key(priv_pem, password=None)

    timestamp = int(time.time())
    nonce = secrets.token_hex(16)
    message = "\n".join([
        "POST", EXCHANGE_PATH, client_id, refresh_token, str(timestamp), nonce,
    ]).encode("utf-8")
    sig_der = priv.sign(message, ec.ECDSA(hashes.SHA256()))
    return {
        "Signature": base64.b64encode(sig_der).decode("ascii"),
        "Timestamp": timestamp,
        "Nonce": nonce,
    }


def refresh_token(token: dict) -> dict:
    """用 RefreshToken 调 ExchangeToken；成功返回更新后的 token dict，失败抛异常。"""
    client_id = token.get("ClientID", "")
    refresh = token.get("RefreshToken", "")
    if not refresh:
        raise RefreshInvalid("RefreshToken 缺失")

    device_info = _device_info(token)
    proof = _device_proof(token, client_id, refresh)
    body = {
        "ClientID": client_id,
        "ClientSecret": "",
        "RefreshToken": refresh,
        "DeviceInfo": device_info,
        "DeviceProof": proof,
        "IDEVersion": token["Device"].get("ClientVersion", APP_VERSION),
    }
    headers = common_headers(token)
    old_token = token.get("Token", "")
    if old_token:
        headers["x-cloudide-token"] = old_token

    resp = _http_post(API_BASE + EXCHANGE_PATH, headers, body)
    data = resp.get("json") or {}
    result = data.get("Result") if isinstance(data, dict) else None

    if not result or not result.get("Token"):
        err = (data.get("ResponseMetadata", {}) or {}).get("Error", {}) if isinstance(data, dict) else {}
        code = err.get("Code") or data.get("code")
        # 20101 等均视为 refresh 失效
        if err or code in (1001, 20101):
            raise RefreshInvalid(f"refresh 失效: code={code} message={err.get('Message', '')}")
        raise ProtocolError(f"刷新响应无 Result: http={resp.get('http_status')} body={safe_dump(data)}")

    # 合并回写（保留本地 Device 设备块）
    token["Token"] = result["Token"]
    token["RefreshToken"] = result.get("RefreshToken", token["RefreshToken"])
    token["TokenExpireAt"] = result.get("TokenExpireAt", token.get("TokenExpireAt"))
    token["RefreshExpireAt"] = result.get("RefreshExpireAt", token.get("RefreshExpireAt"))
    token["TokenExpireDuration"] = result.get("TokenExpireDuration", token.get("TokenExpireDuration"))
    token["ClientID"] = result.get("ClientID", client_id)
    token["BoundDeviceID"] = result.get("BoundDeviceID", token.get("BoundDeviceID"))
    token["DeviceBindStatus"] = result.get("DeviceBindStatus", token.get("DeviceBindStatus"))
    token["UserJwt"] = result.get("UserJwt", token.get("UserJwt"))

    atomic_write_token(token)
    return token


# ---------------------------------------------------------------------------
# 签到主流程
# ---------------------------------------------------------------------------
def call_status(token: dict) -> dict:
    headers = common_headers(token)
    headers["Authorization"] = f"Cloud-IDE-JWT {token['Token']}"
    resp = _http_post(API_BASE + STATUS_PATH, headers, {"req_source": 1})
    data = resp.get("json")
    if not isinstance(data, dict):
        raise ProtocolError(f"status 响应解析失败: http={resp.get('http_status')}")
    if data.get("code") not in (0, None):
        raise ProtocolError(f"status 业务 code={data.get('code')} message={data.get('message')}")
    return data


def call_claim(token: dict) -> dict:
    headers = common_headers(token)
    headers["Authorization"] = f"Cloud-IDE-JWT {token['Token']}"
    resp = _http_post(API_BASE + CLAIM_PATH, headers, {"req_source": 1})
    data = resp.get("json")
    if not isinstance(data, dict):
        raise ProtocolError(f"claim 响应解析失败: http={resp.get('http_status')}")
    if data.get("code") != 0:
        raise ProtocolError(f"claim 业务 code={data.get('code')} message={data.get('message')}")
    return data


def main() -> int:
    t0 = time.time()
    state = load_state()
    conclusion = ""
    exit_code = EXIT_ERROR
    status_label = ""
    credits = None
    refreshed = False

    try:
        try:
            token = load_token()
        except Exception as e:
            append_log(f"[{iso_now()}] ERROR 凭证文件不可读: {type(e).__name__}: {e}")
            # 注意：下方 finally 末尾会 return exit_code，早退前必须先写对 exit_code，
            # 否则直接 return 的退出码会被 finally 的返回值覆盖。
            exit_code = EXIT_NEED_LOGIN
            conclusion = "凭证缺失，需要登录"
            return exit_code

        # 1) 本地校验 JWT exp；过期/缺失则走刷新
        exp = jwt_exp_seconds(token.get("Token", ""))
        need_refresh = exp is None or exp <= time.time() + CLOCK_SKEW

        if need_refresh:
            # refresh 自身是否已过期（毫秒时间戳）
            refresh_exp = token.get("RefreshExpireAt")
            if not token.get("RefreshToken") or (
                isinstance(refresh_exp, (int, float)) and refresh_exp / 1000 <= time.time()
            ):
                append_log(f"[{iso_now()}] ERROR token 过期且 refresh 不可用，需要重新登录")
                exit_code = EXIT_NEED_LOGIN
                conclusion = "需要重新登录"
                return exit_code
            try:
                token = refresh_token(token)
                refreshed = True
            except RefreshInvalid as e:
                append_log(f"[{iso_now()}] ERROR {e}")
                exit_code = EXIT_NEED_LOGIN
                conclusion = "需要重新登录"
                return exit_code
            except NetError as e:
                append_log(f"[{iso_now()}] ERROR 刷新网络失败: {e}")
                exit_code = EXIT_NETWORK
                conclusion = "刷新网络失败，待重试"
                return exit_code

        # 2) status
        st = call_status(token)
        checked_in = bool(st.get("checked_in") or st.get("did_checked_in"))
        enable = bool(st.get("enable", True))
        credits = st.get("credits")

        if checked_in:
            status_label = "checked_in"
            conclusion = f"今日已领（credits={credits}）"
            exit_code = EXIT_OK
        elif not enable:
            status_label = "not_enabled"
            conclusion = "不可领（无资格）"
            exit_code = EXIT_NOT_ELIGIBLE
        else:
            # 3) 仅在这里 claim 一次；随后必须复查 status
            call_claim(token)
            st2 = call_status(token)
            if bool(st2.get("checked_in") or st2.get("did_checked_in")):
                credits = st2.get("credits")
                status_label = "claimed"
                conclusion = f"刚领取 {credits} credits"
                exit_code = EXIT_OK
            else:
                status_label = "claim_unverified"
                conclusion = "claim 后复查未确认已领"
                exit_code = EXIT_ERROR

    except RefreshInvalid as e:
        append_log(f"[{iso_now()}] ERROR {e}")
        exit_code = EXIT_NEED_LOGIN
        conclusion = "需要登录"
    except NetError as e:
        append_log(f"[{iso_now()}] ERROR {e}")
        exit_code = EXIT_NETWORK
        conclusion = "网络失败"
    except ProtocolError as e:
        append_log(f"[{iso_now()}] ERROR {e}")
        exit_code = EXIT_ERROR
        conclusion = "异常"
    except Exception as e:
        append_log(f"[{iso_now()}] ERROR 未预期异常: {type(e).__name__}: {e}")
        exit_code = EXIT_ERROR
        conclusion = "异常"
    finally:
        elapsed = time.time() - t0
        # 写结论日志行（一天一行结论；ERROR 细节已在上面单独追加）
        try:
            tlen = token_len(token.get("Token")) if "token" in dir() else 0
            rlen = token_len(token.get("RefreshToken")) if "token" in dir() else 0
        except Exception:
            tlen = rlen = 0
        append_log(
            f"[{iso_now()}] exit={exit_code} status={status_label or '-'} "
            f"conclusion={conclusion} credits={credits} refreshed={str(refreshed).lower()} "
            f"elapsed={elapsed:.2f}s token_len={tlen} refresh_len={rlen}"
        )

        # 更新非敏感 state
        try:
            state["last_run"] = iso_now()
            state["last_exit"] = exit_code
            state["last_status"] = status_label
            state["credits"] = credits
            state["device_id"] = token.get("Device", {}).get("DeviceID")
            state["token_len"] = tlen
            state["refresh_len"] = rlen
            if refreshed:
                state["refreshed_at"] = iso_now()
            save_state(state)
        except Exception:
            pass

        print(f"{conclusion}（exit={exit_code}，elapsed={elapsed:.2f}s）")
        return exit_code


if __name__ == "__main__":
    sys.exit(main())
