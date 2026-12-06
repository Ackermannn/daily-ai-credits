#!/usr/bin/env python3
"""
qoder_claim.py — Qoder CN 每日活动 Credits 领取主逻辑（无人值守）

职责：
  1. 凭据来源按优先级：a. 内置 WASM 解码器从 `.auth/user` 现解最新令牌；
     b. 回落扁平 `token.json`；c. 再不行回落旧的嵌套 `accounts` 结构。
     令牌 / refreshToken / machineToken 绝不写进日志或 stdout。
  2. 访问令牌过期或 401 时，先走 `deviceToken/refresh` 自动续期（见下「续期策略」），
     落盘后重新走解码器核对；失败再借 CLI 内部续期兜底；仍失效按 AUTH 退出。
  3. 带齐全量风控头请求 GET  /sash/api/v1/me/campaigns；
     仅对 actionType=CLAIM_BENEFIT 且未领取的活动 POST claim。
  4. 领取幂等：活动 claimStatus=CLAIMED 或服务端返回「已领取」类错误，
     一律归类为 ALREADY（成功，退出码 0）。
  5. stdout 第一行是机读 JSON，第二行是给人看的结论行。

退出码（与技能 SKILL.md 对照表一致）：
  0 成功 / 本轮已领 / 本轮无可领（常态，不告警不重试）
  3 认证或登录态失效（需人工重新授权）
  4 网络失败（连不上 / 超时 / DNS；唯一应重试的码之一）
  5 明确不可领 / 无资格（服务端资格类拒绝，如 403 eligibility；不重试）
  1 其他异常

续期策略（依据写进 SKILL.md）：
  过期 / 401 时先调 `POST /api/v1/deviceToken/refresh`，body 至少含
  `refresh_token` + `machine_id`，按需补 `machine_type` / `machine_code` /
  `machine_token`；拿到新令牌落盘扁平 `token.json`，再重新走解码器核对本地存储
  可读、uid 一致。refresh 也失效（401 / 解析不出新 accessToken）则归 AUTH
  （退出码 3，需人工重新授权）。CLI `status` 内部按需续期仅作为兜底手段。

仅使用 Python 标准库；WASM 解密部分通过同目录 Node 胶水调用，不需要 pip 包。
"""

import datetime
import glob
import http.client
import json
import os
import platform
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import auth_decode  # 同目录：内置 WASM 解密入口

# ---------------------------------------------------------------------------
# 默认路径与常量（均可被 QODER_ 前缀环境变量覆盖，方便测试）
# ---------------------------------------------------------------------------

_HOME = Path.home()
# 主凭据：扁平结构 {accessToken, refreshToken, expiresAt}（回落来源 b）
DEFAULT_CREDS_FILE = str(_HOME / ".qoder-cn" / ".auth" / "token.json")
# 回落候选：旧的嵌套结构 {accounts:{region:{...}}}（回落来源 c）
DEFAULT_CREDS_CANDIDATES = [
    str(_HOME / ".qoder-cn" / "qoder_oauth_creds.json"),
]
DEFAULT_MACHINE_ID_FILE = str(_HOME / ".qoder-cn" / ".auth" / "machine_id")
DEFAULT_UMID_FILE = str(_HOME / ".qoder-cn" / "umid-cache.json")
DEFAULT_API_BASE = "https://openapi.qoder.com.cn"
DEFAULT_CLI_CANDIDATES = [
    os.path.expanduser("~/.local/bin/qoderclicn"),
]
# CLI 兜底 glob：安装目录下任意版本号二进制（不钉具体版本）
DEFAULT_CLI_GLOB = os.path.expanduser("~/.qoder-cn/bin/qoderclicn/qoderclicn-*")
DEFAULT_TIMEOUT = 20          # 单次 HTTP 请求超时（秒）
CLI_REFRESH_TIMEOUT = 15      # 触发 CLI 内部续期的子进程超时（秒）
TOKEN_SKEW = 60               # 提前 60s 判定过期，避免临界时刻拿到旧令牌
CLIENT_TYPE = "10"           # 桌面端取值；13（CLI 取值）会被服务端过滤成空列表

TZ_CN = datetime.timezone(datetime.timedelta(hours=8), name="UTC+8")

# 退出码
EXIT_OK = 0
EXIT_AUTH = 3
EXIT_NETWORK = 4
EXIT_DENIED = 5          # 明确不可领 / 无资格（服务端资格类拒绝，不重试）
EXIT_UNKNOWN = 1

# 本轮每日 100 Credits 活动的观测标识（campaignKey；跨轮次可能换新 key，观测值留档）
DAILY_CAMPAIGN_KEY = "act-20261201-959"

REDACTED = "<redacted>"

# 形如 JWT / 长 base64 / 长十六进制的令牌片段，输出前一律打码
TOKEN_RE = re.compile(
    r"(eyJ[A-Za-z0-9_\-\.]{10,}|"
    r"[A-Za-z0-9_\-]{32,}|"
    r"[0-9a-f]{16,})"
)
SENSITIVE_KEY_RE = re.compile(r"token|secret|password|authorization|cookie", re.I)

# 允许透传到输出 body 的安全字段（其余字段丢弃，避免把服务端原始报文写出去）
SAFE_BODY_KEYS = {
    "code", "message", "msg", "status", "campaignId", "campaignKey", "id",
    "activityId", "actionType", "claimStatus", "startAt", "endAt",
    "reward", "credits", "credit", "amount", "kind", "benefit", "validity",
    "days", "modelScope", "claimed", "received", "canClaim", "claimable",
    "showCampaign", "campaignUrl", "name", "title", "description",
    "buttonText", "placements", "campaigns_total", "claimed_benefit",
    "browse_tasks",
}


# ---------------------------------------------------------------------------
# 脱敏工具
# ---------------------------------------------------------------------------

def redact_text(value):
    """把疑似令牌的长串替换成 <redacted>；短文本原样返回。"""
    if not isinstance(value, str):
        return value
    return TOKEN_RE.sub(REDACTED, value)


def sanitize_body(obj, depth=0):
    """递归裁剪服务端返回体：只保留安全字段，敏感键与令牌值打码。"""
    if depth > 4:
        return REDACTED
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if SENSITIVE_KEY_RE.search(str(k)):
                continue
            if k not in SAFE_BODY_KEYS:
                continue
            out[k] = sanitize_body(v, depth + 1)
        return out
    if isinstance(obj, list):
        return [sanitize_body(v, depth + 1) for v in obj[:10]]
    if isinstance(obj, str):
        return redact_text(obj)
    return obj


# ---------------------------------------------------------------------------
# 凭据加载（可插拔入口）
# ---------------------------------------------------------------------------

def env_path(name, default):
    return os.environ.get(name, default)


def account_from_dict(data):
    """把一份凭据 JSON 解析成 (account_key, account_dict)。

    支持两种结构：
      - 扁平：{"accessToken": ..., "refreshToken": ..., "expiresAt": ...}
        直接作为单账号返回，key 为 "default"。
      - 嵌套：{"accounts": {[region]: {accessToken, ...}}}
        保留原多账号逻辑；QODER_REGION 指定账号，否则取第一个。

    结构都不匹配时抛 ValueError。WASM 解密来源在 load_account 里以同形 dict
    返回，本函数不用改。
    """
    if not isinstance(data, dict):
        raise ValueError("凭据 JSON 顶层不是对象")

    accounts = data.get("accounts")
    if isinstance(accounts, dict) and accounts:
        region = os.environ.get("QODER_REGION", "").strip()
        if region and region in accounts:
            return region, accounts[region]
        key = next(iter(accounts))
        return key, accounts[key]

    if "accessToken" in data:
        return "default", data

    raise ValueError("凭据结构无效：既不是扁平令牌，也缺少 accounts 节点")


def load_creds(paths):
    """按候选顺序读取凭据文件。paths 为路径列表。

    返回 (account_key, account_dict, path_used)。所有候选都不存在抛
    FileNotFoundError；存在但内容无法解析抛 ValueError / JSONDecodeError。
    """
    if isinstance(paths, str):
        paths = [paths]

    last_error = None
    for path in paths:
        p = Path(path)
        if not p.is_file():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            key, account = account_from_dict(data)
            return key, account, str(p)
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            last_error = exc
            continue
    if last_error is not None:
        raise last_error
    raise FileNotFoundError(", ".join(paths))


def credential_sources():
    """凭据候选路径列表。QODER_CREDS 显式指定时只认它；否则按默认顺序回落。"""
    explicit = os.environ.get("QODER_CREDS", "").strip()
    if explicit:
        return [explicit]
    return [DEFAULT_CREDS_FILE] + DEFAULT_CREDS_CANDIDATES


def load_account():
    """凭据来源优先级：
      a. 解码器从 `.auth/user` 现解最新令牌（首选，能自动跟上令牌轮换）；
      b. 回落扁平 `token.json`；
      c. 再不行回落旧的嵌套 `accounts` 结构。

    返回 (region, account, source_label)；前两步都失败时抛出文件 / 解析异常。
    """
    decoded = auth_decode.decode_credentials()
    if decoded and decoded.get("accessToken"):
        return "wasm", decoded, ".auth/user"
    region, account, path = load_creds(credential_sources())
    return region, account, path


def parse_expiry(value):
    """解析 expiresAt：支持 epoch 秒 / 毫秒、ISO8601；解析不出或为 null 返回 None。"""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        v = float(value)
        if v > 1e12:  # 毫秒
            v /= 1000.0
        return v
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        if re.fullmatch(r"\d+(\.\d+)?", s):
            return parse_expiry(float(s))
        try:
            dt = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
            return dt.timestamp()
        except ValueError:
            return None
    return None


def token_expired(account):
    exp = parse_expiry(account.get("expiresAt"))
    if exp is None:
        # expiresAt 为 null / 缺失：未知有效期，不预判过期，交给服务端 401 兜底
        return False
    return time.time() >= exp - TOKEN_SKEW


def load_machine_identity():
    """从 machine_id 文件与 umid-cache.json 取机器身份；缺失项给空串。"""
    identity = {
        "machine_id": "", "machine_code": "", "machine_token": "", "machine_type": "",
    }
    mid_file = env_path("QODER_MACHINE_ID_FILE", DEFAULT_MACHINE_ID_FILE)
    try:
        identity["machine_id"] = Path(mid_file).read_text(encoding="utf-8").strip()
    except OSError:
        pass
    umid_file = env_path("QODER_UMID_FILE", DEFAULT_UMID_FILE)
    try:
        umid = json.loads(Path(umid_file).read_text(encoding="utf-8"))
        info = umid.get("info", {}) if isinstance(umid, dict) else {}
        identity["machine_code"] = str(info.get("machineCode", "") or "")
        identity["machine_token"] = str(info.get("machineToken", "") or "")
        identity["machine_type"] = str(info.get("machineType", "") or "")
    except (OSError, ValueError, AttributeError):
        pass
    return identity


def resolve_cli():
    cli = os.environ.get("QODER_CLI", "").strip()
    if cli:
        return cli if os.path.isfile(cli) and os.access(cli, os.X_OK) else cli
    for cand in DEFAULT_CLI_CANDIDATES:
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    for cand in sorted(glob.glob(DEFAULT_CLI_GLOB)):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return DEFAULT_CLI_CANDIDATES[0]


def cli_version(cli):
    version_file = os.path.join(os.path.dirname(cli), "version.txt")
    try:
        v = Path(version_file).read_text(encoding="utf-8").strip()
        if v:
            return v
    except OSError:
        pass
    m = re.search(r"(\d+\.\d+\.\d+)", cli)
    return m.group(1) if m else "unknown"


# ---------------------------------------------------------------------------
# 续期：deviceToken/refresh 为主，CLI 内部续期兜底
# ---------------------------------------------------------------------------

def trigger_cli_refresh(cli):
    """以非交互方式跑一次 status，让 CLI 内部按需刷新令牌（兜底手段）。

    返回 True 表示子进程正常退出；False 表示子进程不可用 / 超时 / 非零退出。
    刷新是否真的生效由调用方重读凭据后判断。
    """
    try:
        proc = subprocess.run(
            [cli, "status", "-o", "json"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=CLI_REFRESH_TIMEOUT,
            check=False,
        )
        return proc.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _expiry_ms(data, sec_key, ms_key):
    """把秒 / 毫秒 / ISO 有效期统一换算成毫秒；解析不出返回 None。"""
    v = data.get(ms_key, data.get(sec_key))
    parsed = parse_expiry(v)
    return int(parsed * 1000) if parsed is not None else None


def parse_refresh_body(parsed):
    """从续期响应里抽出扁平令牌；缺 accessToken 返回 None。"""
    if not isinstance(parsed, dict):
        return None
    data = parsed.get("data") if isinstance(parsed.get("data"), dict) else parsed
    access = data.get("accessToken") or data.get("access_token") or ""
    refresh = data.get("refreshToken") or data.get("refresh_token") or ""
    if not access:
        return None
    return {
        "accessToken": access,
        "refreshToken": refresh,
        "expiresAt": _expiry_ms(data, "expire_time", "expiresAt"),
        "refreshTokenExpiresAt": _expiry_ms(
            data, "refresh_token_expire_time", "refreshTokenExpiresAt"),
        "uid": str(data.get("uid") or ""),
        "loginMethod": str(data.get("login_method") or data.get("loginMethod") or ""),
    }


def persist_token_json(account):
    """把续期得到的扁平令牌落盘到 token.json（600），作为回落来源 b。"""
    try:
        Path(DEFAULT_CREDS_FILE).parent.mkdir(parents=True, exist_ok=True)
        payload = {k: account.get(k) for k in (
            "accessToken", "refreshToken", "expiresAt",
            "refreshTokenExpiresAt", "uid", "loginMethod")}
        Path(DEFAULT_CREDS_FILE).write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.chmod(DEFAULT_CREDS_FILE, 0o600)
        return True
    except OSError:
        return False


def refresh_access_token(account, identity, api_base, version):
    """走 `deviceToken/refresh` 自动续期。

    body 至少含 refresh_token + machine_id，按需补 machine_type / machine_code /
    machine_token。成功：落盘新扁平凭据，并重新走解码器核对本地存储可读、uid
    一致；refresh 也失效返回 None（上层归 AUTH，需人工重新授权）。
    """
    if not account.get("refreshToken"):
        return None
    url = "%s/api/v1/deviceToken/refresh" % api_base
    headers = machine_headers(identity, version)
    body = {
        "refresh_token": account.get("refreshToken"),
        "machine_id": identity["machine_id"],
        "machine_type": identity["machine_type"],
        "machine_code": identity["machine_code"],
        "machine_token": identity["machine_token"],
    }
    try:
        status, parsed, _raw = request("POST", url, headers, body)
    except NetworkError:
        return None
    if not (200 <= status < 300):
        return None
    fresh = parse_refresh_body(parsed)
    if not fresh:
        return None
    persist_token_json(fresh)
    # 重新走解码器核对：本地存储仍可读，且 uid 与新令牌一致
    verify = auth_decode.decode_credentials()
    if verify and fresh.get("uid") and verify.get("uid") and verify["uid"] != fresh["uid"]:
        return None
    return fresh


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

def machine_headers(identity, version):
    """不带 Bearer 的风控 / 机器身份头；续期接口也复用。"""
    os_name = platform.system().lower()
    if os_name == "darwin":
        os_name = "macos"
    return {
        "Accept": "application/json",
        # 10 = 桌面端取值。活动列表按 clientType 过滤：13（CLI 取值）会静默返回
        # 空列表 showCampaign=false；10 才能看到可领活动。详见 SKILL.md。
        "Cosy-ClientType": CLIENT_TYPE,
        "Cosy-Version": version,
        "Cosy-MachineOS": os_name,
        "Cosy-MachineHostname": socket.gethostname(),
        "Cosy-MachineId": identity["machine_id"],
        "Cosy-MachineCode": identity["machine_code"],
        "Cosy-MachineToken": identity["machine_token"],
        "Cosy-MachineType": identity["machine_type"],
    }


def build_headers(account, identity, version):
    headers = machine_headers(identity, version)
    headers["Authorization"] = "Bearer %s" % (account.get("accessToken") or "")
    return headers


def request(method, url, headers, body=None, timeout=DEFAULT_TIMEOUT):
    """发起请求。返回 (http_status, parsed_body_or_None, raw_text)。

    网络层异常抛 NetworkError；HTTP 状态码正常返回，交由上层归类。
    """
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers = dict(headers)
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        status = e.code
        raw = e.read().decode("utf-8", "replace")
    except (urllib.error.URLError, socket.timeout, http.client.HTTPException,
            OSError) as exc:
        raise NetworkError("%s: %s" % (type(exc).__name__, exc))
    try:
        parsed = json.loads(raw) if raw.strip() else None
    except ValueError:
        parsed = None
    return status, parsed, raw


class NetworkError(Exception):
    pass


# ---------------------------------------------------------------------------
# 活动解析
# ---------------------------------------------------------------------------

CLAIMED_WORDS = ("已领", "已领取", "已签", "已完成", "claimed", "already",
                 "received", "duplicate", "finished", "done")

# 只有 CLAIM_BENEFIT 能通过 POST claim 领取；VIEW_DETAILS 是浏览 / 任务类，不发 POST
CLAIM_ACTION = "CLAIM_BENEFIT"


def iter_campaigns(body):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for key in ("campaigns", "list", "items", "data", "activities"):
            val = body.get(key)
            if isinstance(val, list):
                return val
        if isinstance(body.get("data"), dict):
            for key in ("campaigns", "list", "items", "activities"):
                val = body["data"].get(key)
                if isinstance(val, list):
                    return val
    return []


def campaign_id(item):
    return (item.get("campaignId") or item.get("id")
            or item.get("activityId") or "") if isinstance(item, dict) else ""


def campaign_key(item):
    return str(item.get("campaignKey") or "") if isinstance(item, dict) else ""


def campaign_action(item):
    return str(item.get("actionType") or "").upper() if isinstance(item, dict) else ""


def campaign_claimed(item):
    if not isinstance(item, dict):
        return False
    status = str(item.get("claimStatus") or item.get("status") or "").upper()
    if status == "CLAIMED":
        return True
    if item.get("claimed") or item.get("received"):
        return True
    return status in ("RECEIVED", "DONE", "FINISHED")


def _epoch_seconds(value):
    """startAt / endAt 为 epoch 秒；解析不出返回 None。"""
    try:
        v = float(value)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def in_active_window(item):
    """当前时间是否落在活动窗口 [startAt, endAt) 内；缺边界视为不限制。"""
    now = time.time()
    start = _epoch_seconds(item.get("startAt"))
    end = _epoch_seconds(item.get("endAt"))
    if start is not None and now < start:
        return False
    if end is not None and now >= end:
        return False
    return True


def campaign_claimable(item):
    """可领 = 领取类活动 + 在本轮窗口内 + 未领取。浏览 / 任务类永远不可领。"""
    if not isinstance(item, dict):
        return False
    if campaign_action(item) != CLAIM_ACTION:
        return False
    if campaign_claimed(item):
        return False
    return in_active_window(item)


def format_refresh_time(end_at):
    """从活动窗口 endAt 推断下次刷新时间（UTC+8）；取不到返回空串。"""
    try:
        ts = float(end_at)
    except (TypeError, ValueError):
        return ""
    if ts <= 0:
        return ""
    # endAt 是窗口截止（09:59:xx），加 60s 对齐到下一轮 10:00 刷新点
    dt = datetime.datetime.fromtimestamp(ts + 60, tz=TZ_CN)
    return dt.strftime("%Y-%m-%d %H:%M (UTC+8)")


def is_already_claimed_response(status, body):
    """判断领取接口的返回是否属于「重复领取」类（幂等成功）。"""
    if isinstance(body, dict):
        msg = str(body.get("message") or body.get("msg") or "")
        code = str(body.get("code") or "")
        if any(w in msg.lower() for w in CLAIMED_WORDS):
            return True
        if code.lower() in ("already_claimed", "claimed", "received"):
            return True
    return status == 409 and isinstance(body, dict) and any(
        w in str(body.get("message", "")).lower() for w in CLAIMED_WORDS
    )


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def make_result(result, step, http_status, body, report, needs_attention):
    return {
        "result": result,
        "step": step,
        "http": http_status,
        "body": sanitize_body(body) if body is not None else {},
        "needs_attention": needs_attention,
        "report": report,
    }


def human_line(result, report):
    prefix = {
        "CLAIMED": "结论：今日 Credits 已领取",
        "ALREADY": "结论：今日已领，无需重复领取",
        "NO_CAMPAIGN": "结论：今日暂无可领取的活动",
        "NO_AUTH": "结论：未找到登录凭据，需要用户重新授权",
        "AUTH": "结论：登录态失效，需要用户重新授权",
        "NETWORK": "结论：网络失败，本次请求未能送达，下次自动重试",
        "FORBIDDEN": "结论：服务端拒绝（HTTP 403），请核对账号活动资格",
        "DENIED": "结论：本轮明确不可领 / 无资格（服务端资格类拒绝），不重试",
        "UNKNOWN": "结论：未知失败，请查看日志",
    }.get(result, "结论：未知结果")
    if report:
        return "%s（%s）" % (prefix, report)
    return prefix


def run():
    api_base = env_path("QODER_API_BASE", DEFAULT_API_BASE).rstrip("/")
    cli = resolve_cli()
    version = cli_version(cli)
    identity = load_machine_identity()

    # 1. 读凭据（解码器现解 → token.json → 旧嵌套结构；缺失 / 损坏 → NO_AUTH）
    try:
        region, account, creds_path = load_account()
    except FileNotFoundError:
        return EXIT_AUTH, make_result(
            "NO_AUTH", "load_creds", 0, None,
            "凭据文件缺失：%s" % os.path.basename(credential_sources()[0]), True)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        return EXIT_AUTH, make_result(
            "NO_AUTH", "load_creds", 0, None,
            "凭据文件无法解析：%s" % type(exc).__name__, True)

    if not account.get("accessToken"):
        return EXIT_AUTH, make_result(
            "NO_AUTH", "load_creds", 0, None, "凭据中缺少 accessToken", True)

    # 2. 过期先走 deviceToken/refresh 自动续期；失败再借 CLI 内部续期兜底
    if token_expired(account):
        fresh = refresh_access_token(account, identity, api_base, version)
        if fresh:
            account = fresh
        else:
            trigger_cli_refresh(cli)
            try:
                _, account, _ = load_account()
            except (FileNotFoundError, ValueError, OSError, json.JSONDecodeError):
                pass
            if not account.get("accessToken"):
                return EXIT_AUTH, make_result(
                    "AUTH", "check_token", 0, None,
                    "访问令牌已过期，自动续期后仍无有效令牌（需人工重新授权）", True)

    headers = build_headers(account, identity, version)

    # 3. 拉活动列表
    list_url = "%s/sash/api/v1/me/campaigns" % api_base
    try:
        status, body, _raw = request("GET", list_url, headers)
    except NetworkError as exc:
        return EXIT_NETWORK, make_result(
            "NETWORK", "list_campaigns", -1, None, str(exc), True)

    # 401：先 deviceToken/refresh 续期，CLI 内部续期兜底，再重试一次；仍 401 判 AUTH
    if status == 401:
        fresh = refresh_access_token(account, identity, api_base, version)
        if fresh:
            account = fresh
        else:
            trigger_cli_refresh(cli)
            try:
                _, account, _ = load_account()
            except (FileNotFoundError, ValueError, OSError, json.JSONDecodeError):
                pass
        try:
            headers = build_headers(account, identity, version)
            status, body, _raw = request("GET", list_url, headers)
        except NetworkError as exc:
            return EXIT_NETWORK, make_result(
                "NETWORK", "list_campaigns", -1, None, str(exc), True)

    if status == 401:
        err_body = body if isinstance(body, dict) else {"message": "HTTP 401"}
        return EXIT_AUTH, make_result(
            "AUTH", "list_campaigns", 401, err_body,
            "服务端拒绝认证（HTTP 401 / TOKEN_INVALID）", True)

    if status == 403:
        return EXIT_DENIED, make_result(
            "DENIED", "list_campaigns", 403, body,
            "服务端资格类拒绝（HTTP 403），本轮不可领，不重试", True)

    if not (200 <= status < 300):
        return EXIT_UNKNOWN, make_result(
            "UNKNOWN", "list_campaigns", status, body,
            "活动列表接口返回非预期状态码", True)

    campaigns = iter_campaigns(body)
    claimable = [c for c in campaigns if isinstance(c, dict) and campaign_claimable(c)]
    claimed_benefit = [c for c in campaigns
                       if isinstance(c, dict) and campaign_action(c) == CLAIM_ACTION
                       and campaign_claimed(c)]
    browse = [c for c in campaigns
              if isinstance(c, dict) and campaign_action(c) != CLAIM_ACTION]
    top = body if isinstance(body, dict) else {}
    client_type_ok = headers.get("Cosy-ClientType") == CLIENT_TYPE
    summary = {
        "campaigns_total": len(campaigns),
        "claimable": len(claimable),
        "claimed_benefit": len(claimed_benefit),
        "browse_tasks": len(browse),
        "showCampaign": top.get("showCampaign"),
        "claimableTop": top.get("claimable"),
    }

    if not campaigns:
        # 空数组退出码仍是 0：必须区分 clientType 被过滤 vs 本轮无下发活动。
        if not client_type_ok:
            report = ("接口 200 但活动列表为空：Cosy-ClientType 不是 %s，"
                      "疑似被按 clientType 过滤，请核对请求头" % CLIENT_TYPE)
        else:
            report = "接口 200 但活动列表为空；本轮该账号无下发活动"
        return EXIT_OK, make_result(
            "NO_CAMPAIGN", "list_campaigns", 200, dict(summary), report, False)

    if not claimable:
        if claimed_benefit:
            # 真正的「今日已领」：每日领取类活动 claimStatus=CLAIMED
            next_refresh = ""
            latest_end = 0
            for c in claimed_benefit:
                end_at = c.get("endAt") or 0
                try:
                    if float(end_at) > latest_end:
                        latest_end = float(end_at)
                except (TypeError, ValueError):
                    pass
            if latest_end:
                next_refresh = format_refresh_time(latest_end)
            report = "本轮已领：每日活动均已领取"
            if next_refresh:
                report += "；下次刷新 %s" % next_refresh
            if browse:
                report += "；另有 %d 条浏览 / 任务类活动无需领取" % len(browse)
            return EXIT_OK, make_result(
                "ALREADY", "list_campaigns", 200, dict(summary), report, False)
        # 只剩浏览 / 任务类活动，没有可直接领取的每日活动
        return EXIT_OK, make_result(
            "NO_CAMPAIGN", "list_campaigns", 200, dict(summary),
            "无可直接领取的每日活动（浏览 / 任务类 %d 条）" % len(browse), False)

    # 4. 对第一个可领的领取类活动发起领取
    target = claimable[0]
    cid = str(campaign_id(target))
    ckey = campaign_key(target)
    if not cid:
        return EXIT_UNKNOWN, make_result(
            "UNKNOWN", "claim", status, body, "可领活动缺少 campaignId", True)

    claim_url = "%s/sash/api/v1/me/campaigns/%s/claim" % (api_base, cid)
    try:
        cstatus, cbody, _craw = request("POST", claim_url, headers)
    except NetworkError as exc:
        return EXIT_NETWORK, make_result(
            "NETWORK", "claim", -1, None, str(exc), True)

    if cstatus == 401:
        return EXIT_AUTH, make_result(
            "AUTH", "claim", 401, cbody, "领取时认证失效（HTTP 401）", True)

    # 幂等：重复领取归为 ALREADY（成功）
    if is_already_claimed_response(cstatus, cbody):
        return EXIT_OK, make_result(
            "ALREADY", "claim", cstatus, cbody, "服务端返回已领取（幂等）", False)

    if cstatus == 429:
        return EXIT_NETWORK, make_result(
            "NETWORK", "claim", 429, cbody, "请求被限流或处理中，稍后再试", True)

    if not (200 <= cstatus < 300):
        if cstatus == 403:
            return EXIT_DENIED, make_result(
                "DENIED", "claim", 403, cbody,
                "服务端资格类拒绝（HTTP 403），本轮不可领，不重试", True)
        return EXIT_UNKNOWN, make_result(
            "UNKNOWN", "claim", cstatus, cbody, "领取接口返回非预期状态码", True)

    label = ckey or cid
    benefit = target.get("benefit") if isinstance(target.get("benefit"), dict) else {}
    amount = target.get("amount") or benefit.get("amount") or ""
    report = "领到 1 条：活动 %s" % label
    if amount:
        report += "（%s）" % amount
    return EXIT_OK, make_result(
        "CLAIMED", "claim", cstatus, cbody, report, False)


def main():
    try:
        exit_code, result = run()
    except Exception as exc:  # 兜底：任何未预期异常都归 UNKNOWN，不抛出堆栈
        exit_code = EXIT_UNKNOWN
        result = make_result(
            "UNKNOWN", "fatal", 0, None,
            "%s: %s" % (type(exc).__name__, redact_text(str(exc))), True)

    # 第一行机读 JSON；第二行人类可读结论。令牌本体绝不出现在任一行。
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    print(human_line(result.get("result", "UNKNOWN"), result.get("report", "")))
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
