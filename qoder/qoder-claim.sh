#!/usr/bin/env bash
#
# qoder-claim.sh — Qoder CN 每日 Credits 领取自愈包装脚本（无人值守）
#
# 职责：
#   1. 检查 CLI 运行时与凭据文件是否存在；凭据缺失时绝不尝试自动登录，
#      直接以退出码 3 结束并给出「需要用户重新授权」结论。
#   2. 调同目录 qoder_claim.py 执行领取；按结果分类映射退出码。
#   3. 仅在认证 / 登录态失效（退出码 3）分支，后台起一次 `qoderclicn login`
#      抓取授权链接，以机读行 LOGIN_URL=<url> 输出到 stdout；抓不到则留空并
#      提示手动执行。链接是一次性凭据，只准出现在 stdout，绝不写入持久化日志。
#   4. 日志落 QODER_LOG（默认 ~/qoder-cn-claim.log），内容脱敏。
#
# 可被环境变量覆盖的关键路径（QODER_ 前缀）：
#   QODER_CLI        CLI 可执行文件；默认 ~/.local/bin/qoderclicn，
#                    兜底 glob ~/.qoder-cn/bin/qoderclicn/qoderclicn-*
#   QODER_CREDS      登录凭据文件（明文 JSON，脚本只读存在性与结构，绝不打印令牌）；
#                    未设置时按 token.json → 嵌套 oauth 文件顺序回落候选
#   QODER_SKILL_DIR  脚本目录（其下 qoder_claim.py 为主脚本）；默认本脚本所在目录
#   QODER_LOG        持久化日志文件
#   QODER_FETCH_TIMEOUT  抓取授权链接的总超时（秒，默认 30）
#   QODER_REGION / QODER_API_BASE / QODER_MACHINE_ID_FILE / QODER_UMID_FILE
#                    透传给 qoder_claim.py
#
# 退出码：0 成功/今日已领/今日无活动；3 认证或登录态失效（需人工重新授权）；
#         4 网络失败（可重试）；5 明确无资格（不重试）；1 其他未知 / 运行时失败。
#
# 注意：本脚本不创建 crontab / systemd timer，调度由上层定时任务负责。

set -u

# ---- 默认路径（可用环境变量覆盖；均相对 $HOME，不写死用户名）----
QODER_CLI_DEFAULT_SYMLINK="$HOME/.local/bin/qoderclicn"
# 兜底 glob：安装目录下任意版本号二进制（不钉具体版本）
QODER_CLI_DEFAULT_GLOB="$HOME/.qoder-cn/bin/qoderclicn/qoderclicn-*"

QODER_CLI="${QODER_CLI:-}"
QODER_CREDS_EXPLICIT=0
if [[ -n "${QODER_CREDS:-}" ]]; then QODER_CREDS_EXPLICIT=1; fi
# 凭据回落候选：扁平 token.json 优先，旧嵌套 oauth 文件兜底
QODER_CREDS_CANDIDATES=(
  "$HOME/.qoder-cn/.auth/token.json"
  "$HOME/.qoder-cn/qoder_oauth_creds.json"
)
QODER_CREDS="${QODER_CREDS:-${QODER_CREDS_CANDIDATES[0]}}"
# 脚本目录默认 = 本脚本自身所在目录（可被 QODER_SKILL_DIR 覆盖）
QODER_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
QODER_SKILL_DIR="${QODER_SKILL_DIR:-$QODER_SCRIPT_DIR}"
QODER_LOG="${QODER_LOG:-$HOME/qoder-cn-claim.log}"
QODER_FETCH_TIMEOUT="${QODER_FETCH_TIMEOUT:-30}"

PY="${PY:-python3}"
CLAIM_PY="$QODER_SKILL_DIR/qoder_claim.py"

# 退出码约定
EXIT_OK=0
EXIT_AUTH=3
EXIT_NETWORK=4
EXIT_DENIED=5
EXIT_UNKNOWN=1

LOGIN_URL=""  # 取证到的授权链接；只走 stdout，绝不写持久化日志

# ---- 日志：一行一条；不记录令牌 / cookie / refreshToken / 授权链接本体 ----
log() {
    local level="$1"; shift
    local ts
    ts="$(date '+%Y-%m-%d %H:%M:%S')"
    mkdir -p "$(dirname "$QODER_LOG")" 2>/dev/null || true
    printf '[%s] [%s] %s\n' "$ts" "$level" "$*" >>"$QODER_LOG" 2>/dev/null || true
}

# ---- CLI 运行时解析：显式 QODER_CLI > 软链 > 安装目录 glob 二进制 ----
resolve_cli() {
    if [[ -n "$QODER_CLI" ]]; then
        if [[ -x "$QODER_CLI" ]]; then
            log "INFO" "runtime=explicit path=$QODER_CLI"
            return 0
        fi
        log "WARN" "QODER_CLI 显式指定但不可执行：$QODER_CLI"
        return 1
    fi
    if [[ -x "$QODER_CLI_DEFAULT_SYMLINK" ]]; then
        QODER_CLI="$QODER_CLI_DEFAULT_SYMLINK"
        log "INFO" "runtime=symlink path=$QODER_CLI"
        return 0
    fi
    local glob_match
    glob_match="$(compgen -G "$QODER_CLI_DEFAULT_GLOB" | head -n1)"
    if [[ -n "$glob_match" && -x "$glob_match" ]]; then
        QODER_CLI="$glob_match"
        log "INFO" "runtime=binary path=$QODER_CLI"
        return 0
    fi
    QODER_CLI="$QODER_CLI_DEFAULT_SYMLINK"
    log "WARN" "runtime=missing symlink=$QODER_CLI_DEFAULT_SYMLINK glob=$QODER_CLI_DEFAULT_GLOB"
    return 1
}

# 收尾：写结果日志、打印结论行（stdout 最后一行）、按类别退出。
finish() {
    local code="$1"
    local human="$2"
    log "RESULT" "exit=$code $human"
    echo "$human"
    exit "$code"
}

# ===================== 取证授权链接（仅认证/凭据分支） =====================

# 后台起一次 `qoderclicn login`，从输出里抓授权链接。
# 链接只赋给 stdout 变量；日志只记抓取成败与长度，不记链接本体。
collect_login_url() {
    local tmp pid deadline now link reason
    tmp="$(mktemp /tmp/qoder-claim-login.XXXXXX 2>/dev/null)" || tmp=""

    if [[ -z "$tmp" ]]; then
        log "LOGIN" "fetched=fail reason=tmp-unavailable"
        LOGIN_URL=""
        return
    fi

    if [[ ! -x "$QODER_CLI" ]]; then
        log "LOGIN" "fetched=fail reason=cli-missing"
        rm -f "$tmp" 2>/dev/null || true
        LOGIN_URL=""
        return
    fi

    # stdin 断开，避免交互式登录进程挂在终端上；输出先落到临时文件，抓完即删。
    nohup "$QODER_CLI" login < /dev/null >"$tmp" 2>&1 &
    pid=$!

    deadline=$(( $(date +%s) + QODER_FETCH_TIMEOUT ))
    link=""
    while true; do
        now=$(date +%s)
        if (( now >= deadline )); then reason="timeout"; break; fi
        # 授权链接形如 https://qoder.cn/device/selectAccounts?...challenge=...
        link="$(grep -oE 'https://[A-Za-z0-9.-]*qoder[A-Za-z0-9.-]*/[^ "'"'"']+' "$tmp" 2>/dev/null | tail -1)"
        if [[ -n "$link" ]]; then
            reason="ok"
            break
        fi
        # 登录子进程提前退出且没吐出链接，不再死等
        if ! kill -0 "$pid" 2>/dev/null; then
            reason="process-exited"
            break
        fi
        sleep 1
    done

    # 收尾：轮询进程必须继续存活 —— 用户在浏览器完成授权后，正是由它接收令牌并落盘。
    # 它会在 5 分钟后自行超时退出，这里不能 kill，也不能 wait（wait 会阻塞到超时）。
    # 只清掉临时文件，避免授权链接留在磁盘上；进程已打开的文件句柄不受删除影响。
    rm -f "$tmp" 2>/dev/null || true
    if [[ -n "${pid:-}" ]] && kill -0 "$pid" 2>/dev/null; then
        log "LOGIN" "poller=alive pid=$pid 等待用户在 5 分钟内完成浏览器授权"
    else
        log "LOGIN" "poller=dead 授权链接可能无法被接收，需重新执行"
    fi

    if [[ "$reason" == "ok" && -n "$link" ]]; then
        LOGIN_URL="$link"
        log "LOGIN" "fetched=ok len=${#link}"
    else
        LOGIN_URL=""
        log "LOGIN" "fetched=fail reason=${reason:-no-link}"
    fi
}

# 认证 / 凭据分支专属出口：先取证链接，再打印结论行与机读 LOGIN_URL 行。
finish_auth() {
    local human="$1"
    collect_login_url
    if [[ -z "$LOGIN_URL" ]]; then
        human="$human；自动抓取登录链接失败，请手动执行 qoderclicn login"
    fi
    log "RESULT" "exit=$EXIT_AUTH $human"
    echo "$human"
    echo "LOGIN_URL=$LOGIN_URL"
    exit "$EXIT_AUTH"
}

# ---- 结果分类：解析 qoder_claim.py 的单行 JSON，严格对照退出码对照表 ----
classify() {
    local raw="$1"
    local py_human="$2"
    "$PY" - "$raw" "$py_human" <<'PYEOF'
import json, sys

raw = sys.argv[1] if len(sys.argv) > 1 else ""
py_human = sys.argv[2] if len(sys.argv) > 2 else ""

AUTH_RESULTS = {"NO_AUTH", "AUTH"}
NET_RESULTS = {"NETWORK"}
DENIED_RESULTS = {"DENIED", "FORBIDDEN"}
OK_RESULTS = {"CLAIMED", "ALREADY", "NO_CAMPAIGN"}

try:
    out = json.loads(raw) if raw.strip() else None
except Exception:
    out = None

if not isinstance(out, dict):
    print("CATEGORY=UNKNOWN")
    print("HUMAN=%s" % (py_human or "结论：未知失败，返回无法解析，请查看日志"))
    sys.exit(0)

result = out.get("result")
report = out.get("report") or ""

if result in AUTH_RESULTS:
    human = py_human or "结论：认证失败，需要用户重新授权（%s）" % report
    print("CATEGORY=AUTH")
    print("HUMAN=%s" % human)
elif result in NET_RESULTS:
    human = py_human or "结论：网络失败（%s），下次自动重试" % report
    print("CATEGORY=NETWORK")
    print("HUMAN=%s" % human)
elif result in OK_RESULTS:
    print("CATEGORY=%s" % result)
    print("HUMAN=%s" % (py_human or "结论：领取流程结束（%s）" % result))
elif result in DENIED_RESULTS:
    print("CATEGORY=DENIED")
    print("HUMAN=%s" % (py_human or "结论：本轮明确不可领 / 无资格（HTTP 403），不重试"))
else:
    print("CATEGORY=UNKNOWN")
    print("HUMAN=%s" % (py_human or "结论：未知失败，请查看日志"))
PYEOF
}

# ============================== 主流程 ==============================

log "INFO" "==== qoder-claim.sh 开始 ===="

# 0. 基础运行时检查
if ! command -v "$PY" >/dev/null 2>&1; then
    finish "$EXIT_UNKNOWN" "结论：运行环境异常：未找到 python3，需人工介入"
fi
if [[ ! -f "$CLAIM_PY" ]]; then
    finish "$EXIT_UNKNOWN" "结论：运行环境异常：领取脚本缺失（$CLAIM_PY），需人工介入"
fi

# 1. 解析 CLI 运行时；缺失归其他失败（退出码 1），不代为安装
if ! resolve_cli; then
    finish "$EXIT_UNKNOWN" "结论：Qoder CLI 运行时缺失，需人工检查安装（$QODER_CLI）"
fi

# 2. 凭据检查：缺失时绝不自动登录，直接走认证分支出口（退出码 3）。
#    显式 QODER_CREDS 只认该文件；否则按候选顺序找第一个存在的凭据文件。
#    `.auth/user` 是 WASM 加密源（解码器首选），只作存在性哨兵，不作为
#    QODER_CREDS 文件覆盖传给 python。
AUTH_USER="$HOME/.qoder-cn/.auth/user"
creds_found=""
if (( QODER_CREDS_EXPLICIT == 1 )); then
    [[ -f "$QODER_CREDS" ]] && creds_found="$QODER_CREDS"
else
    for c in "${QODER_CREDS_CANDIDATES[@]}"; do
        if [[ -f "$c" ]]; then creds_found="$c"; break; fi
    done
    if [[ -z "$creds_found" && -f "$AUTH_USER" ]]; then
        creds_found="$AUTH_USER"
    fi
fi
if [[ -z "$creds_found" ]]; then
    log "WARN" "凭据缺失（候选: ${QODER_CREDS_CANDIDATES[*]}；不尝试自动登录）"
    finish_auth "结论：需要用户重新授权（未找到登录凭据）"
fi
if [[ "$creds_found" == "$AUTH_USER" ]]; then
    unset QODER_CREDS
else
    QODER_CREDS="$creds_found"
fi

# 3. 执行领取（幂等）。stderr 落日志；stdout 第一行机读 JSON，第二行结论行。
#    把本脚本解析 / 覆盖过的 QODER_ 变量 export 给子进程；调用方内联传入的
#    其他 QODER_* 变量本就在环境里，会被自然继承。
export QODER_CREDS QODER_CLI
claim_out="$("$PY" "$CLAIM_PY" 2>>"$QODER_LOG")"
claim_rc=$?

json_line="$(printf '%s\n' "$claim_out" | sed -n '1p')"
py_human="$(printf '%s\n' "$claim_out" | sed -n '2p')"

# 结果摘要落盘（qoder_claim.py 内部已对令牌打码；这里只记分类字段，不记 body）
log "CLAIM" "exit=$claim_rc json=${json_line:-<empty>}"

# 4. 分类
classify_out="$(classify "$json_line" "$py_human")"
category="$(printf '%s\n' "$classify_out" | sed -n 's/^CATEGORY=//p')"
human="$(printf '%s\n' "$classify_out" | sed -n 's/^HUMAN=//p')"
[[ -z "$human" ]] && human="结论：未知失败，分类结果缺失，请查看日志"

# 5. 按类别映射退出码
case "$category" in
    CLAIMED|ALREADY|NO_CAMPAIGN) exit_code="$EXIT_OK" ;;
    AUTH)                        exit_code="$EXIT_AUTH" ;;
    NETWORK)                     exit_code="$EXIT_NETWORK" ;;
    DENIED)                      exit_code="$EXIT_DENIED" ;;
    *)                           exit_code="$EXIT_UNKNOWN" ;;
esac

# 仅认证 / 登录态失效分支取证授权链接；其余路径一行取证逻辑都不执行。
if [[ "$exit_code" == "$EXIT_AUTH" ]]; then
    finish_auth "$human"
fi

finish "$exit_code" "$human"
