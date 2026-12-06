#!/usr/bin/env bash
#
# claim.sh — WorkBuddy 每日签到自愈脚本（无人值守）
#
# 职责：
#   1. 客户端运行时缺失时自动下载最新 linux-x64 deb、补依赖并安装；
#   2. 凭据文件缺失时绝不尝试自动登录，直接给出「需要用户重新登录」结论并以非零退出；
#   3. 带 WORKBUDDY_AUTH_FILE / WORKBUDDY_EXE 调用 signin.py claim，退出码与原始 JSON 落盘；
#   4. 严格按技能 SKILL.md 错误码对照表分类，stdout 最后一行是人类可读结论；
#   5. 仅在凭据缺失 / 认证失败（退出码 3）分支，额外取证一条二维码登录链接，
#      以机读行 LOGIN_URL=<url> 输出到 stdout；抓不到则留空并提示手动点 Sign in。
#
# 可被环境变量覆盖的关键路径（默认值基于 $HOME 与脚本自身所在目录，可移植）：
#   WB_EXE          客户端可执行文件；显式设置时始终优先（保留测试可覆盖语义）
#   WB_AUTH         登录凭据文件（加密信封，脚本只读存在性，绝不读取内容）
#   WB_SKILL_DIR    技能目录（默认即脚本所在目录，其下 scripts/signin.py 为签到主脚本）
#   WB_LOG          持久化日志文件
#   WB_XVFB_DISPLAY 取证用 X display（默认 :99）
#   WB_CLIENT_LOG   客户端后台拉起时的 stdout 日志（固定非 /tmp）
#   WB_FETCH_TIMEOUT 取证全过程总超时（秒，默认 90）
#
# 运行时选择顺序（resolve_runtime，主流程开头解析一次）：
#   1. 调用方显式设置 WB_EXE 且可执行            → 来源=explicit
#   2. /opt/WorkBuddy/workbuddy 存在且可执行     → 来源=opt
#   3. 持久副本 $HOME/.wb-runtime/...           → 来源=persistent-copy
#   4. 两者都没有                                 → 来源=missing，才交给 ensure_client 下载安装
#
# 仅供测试使用的覆盖变量（生产默认值不变；模拟不可用靠指走路径，不动 /opt 本身）：
#   WB_OPT_EXE       /opt 可执行文件路径（默认 /opt/WorkBuddy/workbuddy）
#   WB_PERSIST_EXE   持久副本可执行文件路径（默认 $HOME/.wb-runtime/WorkBuddy/workbuddy）
#   WB_PERSIST_LIB   持久副本兜底库目录（默认 $HOME/.wb-runtime/lib）
#   WB_INSTALL_DRY_RUN=1  安装分支只记日志、不下载 deb、不执行 apt/dpkg（干跑验收用）
#
# 退出码：0 成功/今日已签；3 认证或登录态失效（需人工重新登录）；
#         4 网络失败（可重试）；5 无资格/资格类拒绝（不重试）；1 其他未知/运行时失败。
#
# 注意：本脚本不创建 crontab / systemd timer，调度由上层定时任务负责。
# 完整登录链接只走 stdout，绝不写入持久化日志；日志只记录抓取成功/失败与链接长度。

set -u

# ---- 默认路径（可用环境变量覆盖）----
# 先记录调用方是否显式传入了 WB_EXE，供 resolve_runtime 判断优先级。
WB_EXE_EXPLICIT=0
if [[ -n "${WB_EXE:-}" ]]; then WB_EXE_EXPLICIT=1; fi

# 脚本自身所在目录：作为 WB_SKILL_DIR 的可移植默认值，clone 到任意位置均可定位同目录资源。
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# 测试专用覆盖变量（生产默认值不变；指走路径即可模拟对应运行时缺失，不改动 /opt 本身）。
WB_OPT_EXE="${WB_OPT_EXE:-/opt/WorkBuddy/workbuddy}"
WB_PERSIST_EXE="${WB_PERSIST_EXE:-$HOME/.wb-runtime/WorkBuddy/workbuddy}"
WB_PERSIST_LIB="${WB_PERSIST_LIB:-$HOME/.wb-runtime/lib}"

WB_EXE="${WB_EXE:-$WB_OPT_EXE}"
WB_AUTH="${WB_AUTH:-$HOME/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info}"
WB_SKILL_DIR="${WB_SKILL_DIR:-$SCRIPT_DIR}"
WB_LOG="${WB_LOG:-$HOME/workbuddy-claim.log}"
WB_DEB_INDEX_URL="${WB_DEB_INDEX_URL:-https://download.codebuddy.cn/workbuddy/saas/linux-x64-deb/}"

PY="${PY:-python3}"
SIGNIN_PY="$WB_SKILL_DIR/scripts/signin.py"
DEB_WORKDIR="/tmp/wb-claim-deb"

# ---- 取证登录链接（仅退出码 3 的认证/凭据分支触发）----
WB_XVFB_DISPLAY="${WB_XVFB_DISPLAY:-:99}"
WB_CLIENT_LOG="${WB_CLIENT_LOG:-$HOME/.local/share/workbuddy/claim-client.log}"
WB_FETCH_TIMEOUT="${WB_FETCH_TIMEOUT:-90}"   # 取证全过程总超时（秒）
STALE_OBSERVE="${STALE_OBSERVE:-15}"         # 沿用已在运行旧客户端时的短观察窗（秒）
BTN_REL_X="0.667"   # Sign in 按钮在主窗口内的相对横坐标（960/1440）
BTN_REL_Y="0.756"   # 相对纵坐标（680/900）

LOGIN_URL=""         # 取证到的登录链接；只走 stdout，绝不写持久化日志

# 退出码约定
EXIT_OK=0
EXIT_AUTH=3
EXIT_NETWORK=4
EXIT_DENIED=5
EXIT_UNKNOWN=1

# ---- 日志：一天一行可回溯；不记录凭据内容 / token / 加密串 ----
log() {
    local level="$1"; shift
    local ts
    ts="$(date '+%Y-%m-%d %H:%M:%S')"
    mkdir -p "$(dirname "$WB_LOG")" 2>/dev/null || true
    printf '[%s] [%s] %s\n' "$ts" "$level" "$*" >>"$WB_LOG" 2>/dev/null || true
}

# ---- 运行时解析：显式 WB_EXE > /opt > 持久副本 > 缺失（待安装）----
# RESOLVED_SOURCE 取值：explicit / opt / persistent-copy / missing。
# RUNTIME_LD_PREFIX：仅选中持久副本时，给子进程附加兜底库路径的内联赋值前缀；
# 不 export 到脚本全局，避免污染 signin.py 或系统工具的行为。
RESOLVED_SOURCE="missing"
RUNTIME_LD_PREFIX=""

resolve_runtime() {
    # 1. 调用方显式设置了 WB_EXE：保留现有「可被覆盖」语义，优先使用。
    if (( WB_EXE_EXPLICIT == 1 )); then
        if [[ -x "$WB_EXE" ]]; then
            RESOLVED_SOURCE="explicit"
            RUNTIME_LD_PREFIX=""
            log "INFO" "runtime=explicit 来源=explicit WB_EXE=$WB_EXE"
            return 0
        fi
        RESOLVED_SOURCE="missing"
        RUNTIME_LD_PREFIX=""
        log "WARN" "WB_EXE 显式指定但不可执行：$WB_EXE"
        return 1
    fi

    # 2. /opt 安装存在且可执行。
    if [[ -x "$WB_OPT_EXE" ]]; then
        WB_EXE="$WB_OPT_EXE"
        RESOLVED_SOURCE="opt"
        RUNTIME_LD_PREFIX=""
        log "INFO" "runtime=opt 来源=opt path=$WB_EXE"
        return 0
    fi

    # 3. 持久副本存在且可执行：新容器里没有 /opt 时直接用它，不走下载安装。
    if [[ -x "$WB_PERSIST_EXE" ]]; then
        WB_EXE="$WB_PERSIST_EXE"
        RESOLVED_SOURCE="persistent-copy"
        if [[ -d "$WB_PERSIST_LIB" ]]; then
            RUNTIME_LD_PREFIX="LD_LIBRARY_PATH=$WB_PERSIST_LIB${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
        fi
        log "INFO" "runtime=persistent 来源=persistent-copy path=$WB_EXE"
        return 0
    fi

    # 4. 两者都没有：交给 ensure_client 进入下载安装分支。
    WB_EXE="$WB_OPT_EXE"
    RESOLVED_SOURCE="missing"
    RUNTIME_LD_PREFIX=""
    log "INFO" "runtime=missing 来源=missing opt=$WB_OPT_EXE persistent=$WB_PERSIST_EXE"
    return 1
}

# 收尾：写结论日志、打印结论行（stdout 最后一行）、按类别退出。
finish() {
    local code="$1"
    local human="$2"
    log "RESULT" "exit=$code $human"
    # 诊断信息先行，结论行固定为最后一行，便于上层定时任务直接取这一行。
    echo "$human"
    exit "$code"
}

# ---- 客户端自愈：仅 /opt 与持久副本都缺失时才下载安装；已存在则直接跳过 ----
ensure_client() {
    if [[ -x "$WB_EXE" ]]; then
        log "INFO" "客户端运行时存在：$WB_EXE（来源=$RESOLVED_SOURCE）"
        return 0
    fi

    # 走到这里说明 resolve_runtime 判定为 missing：持久副本存在时不可能进此分支。
    log "WARN" "客户端运行时缺失：$WB_EXE，开始自愈安装"

    # 干跑开关（仅供测试）：识别为 missing 并打算安装，但不下载 deb、不动 apt/dpkg。
    if [[ "${WB_INSTALL_DRY_RUN:-0}" == "1" ]]; then
        log "INFO" "WB_INSTALL_DRY_RUN=1：干跑模式，仅记录打算安装；本次不下载 deb、不执行 apt-get/dpkg"
        return 1
    fi

    # 1. 补 deb 安装所需系统依赖
    if ! sudo apt-get install -y libnotify4 libsecret-1-0 >>"$WB_LOG" 2>&1; then
        log "ERROR" "系统依赖安装失败（libnotify4 / libsecret-1-0），自愈中止"
        return 1
    fi

    # 2. 列目录，取版本号最新的 linux-x64 .deb（仅用 Python 标准库解析）
    mkdir -p "$DEB_WORKDIR"
    local deb_url deb_name
    mapfile -t deb_meta < <("$PY" - "$WB_DEB_INDEX_URL" <<'PYEOF'
import sys, re, urllib.request, urllib.parse
index = sys.argv[1]
try:
    html = urllib.request.urlopen(index, timeout=20).read().decode("utf-8", "replace")
except Exception as e:
    print("FETCH_ERROR:%s" % type(e).__name__)
    sys.exit(0)
debs = sorted(set(re.findall(r'href="([^"]+\.deb)"', html)))
if not debs:
    print("NO_DEB_FOUND")
    sys.exit(0)
def ver(fn):
    return tuple(int(n) for n in re.findall(r'\d+', fn))
debs.sort(key=ver)
name = debs[-1]
print(urllib.parse.urljoin(index, name))
print(name)
PYEOF
)

    deb_url="${deb_meta[0]:-}"
    deb_name="${deb_meta[1]:-}"
    if [[ -z "$deb_url" || "$deb_url" == FETCH_ERROR:* || "$deb_url" == "NO_DEB_FOUND" ]]; then
        log "ERROR" "未能从目录列表解析到最新 deb：${deb_meta[*]}"
        return 1
    fi

    local deb_path="$DEB_WORKDIR/$deb_name"
    log "INFO" "下载客户端 deb：$deb_name"
    if ! "$PY" - "$deb_url" "$deb_path" <<'PYEOF' >>"$WB_LOG" 2>&1
import sys, urllib.request
url, path = sys.argv[1], sys.argv[2]
urllib.request.urlretrieve(url, path)
PYEOF
    then
        log "ERROR" "deb 下载失败：$deb_url"
        return 1
    fi

    # 3. 安装 deb；dpkg 报缺依赖时用 apt-get -f 补齐
    if ! sudo dpkg -i "$deb_path" >>"$WB_LOG" 2>&1; then
        log "WARN" "dpkg -i 报告依赖问题，尝试 apt-get -f install 补齐"
        if ! sudo apt-get -f install -y >>"$WB_LOG" 2>&1; then
            log "ERROR" "deb 安装后依赖修复失败"
            return 1
        fi
    fi

    # 安装目标仍是 /opt/WorkBuddy；装完照旧走一遍选择逻辑。
    resolve_runtime || true
    if [[ -x "$WB_EXE" ]]; then
        log "INFO" "客户端自愈安装完成：$WB_EXE（来源=$RESOLVED_SOURCE）"
        return 0
    fi
    log "ERROR" "安装结束后仍未找到可执行文件：$WB_EXE"
    return 1
}

# ===================== 取证登录链接（仅认证/凭据分支） =====================

# 判断 X display 是否可用：以能否成功执行 X 操作为准，不靠 pgrep 进程名，
# 避免在 Xvfb 进程名探测不到时误起第二个 X server 与现有 :99 冲突。
x_display_ok() {
    DISPLAY="$WB_XVFB_DISPLAY" xdotool getdisplaygeometry >/dev/null 2>&1
}

# 已有可用 X 直接返回；仅当 display 完全不可用时才兜底启动一个 Xvfb。
ensure_xvfb() {
    if x_display_ok; then return 0; fi
    log "INFO" "X display $WB_XVFB_DISPLAY 不可用，尝试后台启动 Xvfb"
    mkdir -p "$(dirname "$WB_CLIENT_LOG")" 2>/dev/null || true
    nohup Xvfb "$WB_XVFB_DISPLAY" -screen 0 1440x900x24 >>"$WB_CLIENT_LOG" 2>&1 &
    local i
    for i in $(seq 1 10); do
        sleep 1
        if x_display_ok; then return 0; fi
    done
    log "WARN" "Xvfb 启动后 display 仍不可用：$WB_XVFB_DISPLAY"
    return 1
}

# 客户端主进程是否在跑（按主进程启动命令匹配，排除 zygote/utility 子进程）。
client_running() {
    pgrep -f "$WB_EXE --no-sandbox" >/dev/null 2>&1
}

# 仅在客户端不在跑时后台拉起；已在跑绝不 kill、绝不重启（避免丢失当前会话）。
launch_client() {
    mkdir -p "$(dirname "$WB_CLIENT_LOG")" 2>/dev/null || true
    # RUNTIME_LD_PREFIX 只经 env 传给本子进程；不 export 到脚本全局。
    DISPLAY="$WB_XVFB_DISPLAY" nohup env ${RUNTIME_LD_PREFIX:+$RUNTIME_LD_PREFIX} "$WB_EXE" --no-sandbox --disable-gpu \
        >>"$WB_CLIENT_LOG" 2>&1 &
    log "INFO" "客户端未运行，已后台拉起（stdout 日志：$WB_CLIENT_LOG）"
}

# 多个同名窗口里筛主窗口：宽高达标（>=400x300）且面积最大；
# 筛不出唯一主窗口则返回空，交由上层退化，绝盲点。
pick_main_window() {
    local ids wid geom w h area best_wid best_area
    ids="$(DISPLAY="$WB_XVFB_DISPLAY" xdotool search --name WorkBuddy 2>/dev/null)"
    best_wid=""; best_area=0
    for wid in $ids; do
        geom="$(DISPLAY="$WB_XVFB_DISPLAY" xdotool getwindowgeometry "$wid" 2>/dev/null)"
        [[ -z "$geom" ]] && continue
        w="$(printf '%s\n' "$geom" | sed -n 's/.*Geometry: \([0-9]*\)x\([0-9]*\).*/\1/p')"
        h="$(printf '%s\n' "$geom" | sed -n 's/.*Geometry: \([0-9]*\)x\([0-9]*\).*/\2/p')"
        [[ -z "$w" || -z "$h" ]] && continue
        [[ "$w" -lt 400 || "$h" -lt 300 ]] && continue
        area=$((w * h))
        if (( area > best_area )); then best_area=$area; best_wid=$wid; fi
    done
    [[ -n "$best_wid" ]] && echo "$best_wid"
}

# 收集客户端日志源：脚本自拉起日志 + 正在运行主进程 stdout 指向的普通文件。
# 已在跑的客户端其 stdout 可能落在另一个老文件里，只看 WB_CLIENT_LOG 会漏掉链接。
collect_log_sources() {
    local pid target
    [[ -f "$WB_CLIENT_LOG" ]] && echo "$WB_CLIENT_LOG"
    for pid in $(pgrep -f "$WB_EXE --no-sandbox" 2>/dev/null); do
        # 排除 zygote / utility / renderer 等子进程；同时排除 bash -c 包装进程，
        # 只认 argv[0] 就是客户端可执行文件的主进程。
        local cmdline argv0
        cmdline="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null)"
        argv0="$(printf '%s' "$cmdline" | awk '{print $1}')"
        [[ "$argv0" == "$WB_EXE" ]] || continue
        if printf '%s' "$cmdline" | grep -q -- '--type='; then
            continue
        fi
        target="$(readlink "/proc/$pid/fd/1" 2>/dev/null)"
        # 只采纳指向普通文件的 stdout；pipe/tty/socket/缺失一律跳过
        case "$target" in
            /*) [[ -f "$target" ]] && echo "$target" ;;
        esac
    done | awk '!seen[$0]++'
}

# 从所有日志源取最近一条 login 链接：各源内取最后一条，跨源按文件修改时间新者优先。
latest_login_link() {
    local src l mtime best_mtime best_link
    best_mtime=-1; best_link=""
    while IFS= read -r src; do
        [[ -z "$src" ]] && continue
        l="$(grep -oE 'https://www\.workbuddy\.cn/login\?[^ "'"'"']+' "$src" 2>/dev/null | tail -1)"
        [[ -z "$l" ]] && continue
        mtime="$(stat -c %Y "$src" 2>/dev/null || echo 0)"
        if (( mtime >= best_mtime )); then best_mtime=$mtime; best_link=$l; fi
    done < <(collect_log_sources)
    echo "$best_link"
}

# 取证失败兜底：清空链接，日志只记原因，不记录任何 URL 本体。
login_fail() {
    local reason="$1"
    LOGIN_URL=""
    log "LOGIN" "fetched=fail reason=$reason"
}

# 取证二维码登录链接。全程受 WB_FETCH_TIMEOUT 总超时约束；
# 抓不到即退化（LOGIN_URL 留空），不重启客户端、不自动登录、不点扫码确认。
collect_login_url() {
    local deadline now launched_by_script=0 wid geom
    local pos_x pos_y w h rel_x rel_y observe_until reason link

    deadline=$(( $(date +%s) + WB_FETCH_TIMEOUT ))

    # 1. X display 兜底
    if ! ensure_xvfb; then
        login_fail "xvfb-unavailable"
        return
    fi

    # 2. 客户端：不在跑才拉起；已在跑沿用现有会话，不 kill、不退出
    if client_running; then
        log "INFO" "客户端已在运行，沿用现有会话（不重启、不退出）"
    else
        launch_client
        launched_by_script=1
    fi

    # 3. 轮询定位主窗口（1s 短间隔，每步检查剩余时间）
    wid=""
    while true; do
        now=$(date +%s)
        if (( now >= deadline )); then reason="timeout-wait-window"; break; fi
        wid="$(pick_main_window)"
        [[ -n "$wid" ]] && break
        sleep 1
    done
    if [[ -z "$wid" ]]; then
        login_fail "${reason:-window-not-found}"
        return
    fi

    # 4. 取真实 geometry 并校验；按钮坐标 = 窗口内相对比例 × 真实尺寸，不写死绝对坐标
    geom="$(DISPLAY="$WB_XVFB_DISPLAY" xdotool getwindowgeometry "$wid" 2>/dev/null)"
    pos_x="$(printf '%s\n' "$geom" | sed -n 's/.*Position: \([0-9-]*\),\([0-9-]*\).*/\1/p')"
    pos_y="$(printf '%s\n' "$geom" | sed -n 's/.*Position: \([0-9-]*\),\([0-9-]*\).*/\2/p')"
    w="$(printf '%s\n' "$geom" | sed -n 's/.*Geometry: \([0-9]*\)x\([0-9]*\).*/\1/p')"
    h="$(printf '%s\n' "$geom" | sed -n 's/.*Geometry: \([0-9]*\)x\([0-9]*\).*/\2/p')"
    if [[ -z "$w" || -z "$h" || "$w" -lt 400 || "$h" -lt 300 ]]; then
        login_fail "geometry-invalid"
        return
    fi
    rel_x="$(awk -v w="$w" -v r="$BTN_REL_X" 'BEGIN{printf "%d", w*r}')"
    rel_y="$(awk -v h="$h" -v r="$BTN_REL_Y" 'BEGIN{printf "%d", h*r}')"

    DISPLAY="$WB_XVFB_DISPLAY" xdotool windowactivate "$wid" 2>/dev/null
    sleep 1
    DISPLAY="$WB_XVFB_DISPLAY" xdotool mousemove --window "$wid" "$rel_x" "$rel_y" click 1 2>/dev/null

    # 5. 轮询客户端日志，取最近一条 login 链接。
    #    沿用旧客户端（可能仍是已登录态、界面无 Sign in 入口）时给短观察窗，
    #    到点抓不到即退化，识别到该陷阱不傻等满 90 秒。
    if (( launched_by_script == 1 )); then
        observe_until="$deadline"
    else
        observe_until=$(( $(date +%s) + STALE_OBSERVE ))
    fi
    while true; do
        now=$(date +%s)
        if (( now >= observe_until )); then reason="no-link-in-window"; break; fi
        link="$(latest_login_link)"
        if [[ -n "$link" && "$link" == *"state="* && "$link" == *"loginSessionId="* ]]; then
            LOGIN_URL="$link"
            log "LOGIN" "fetched=ok len=${#link}"
            return
        fi
        sleep 1
    done
    login_fail "${reason:-no-link}"
}

# 认证/凭据分支专属出口：先取证链接，再打印结论行与机读 LOGIN_URL 行。
finish_auth() {
    local human="$1"
    collect_login_url
    if [[ -z "$LOGIN_URL" ]]; then
        human="$human；自动抓取登录链接失败，请手动在客户端点 Sign in"
    fi
    log "RESULT" "exit=$EXIT_AUTH $human"
    echo "$human"
    echo "LOGIN_URL=$LOGIN_URL"
    exit "$EXIT_AUTH"
}

# ---- 结果分类：解析 signin.py claim 的单行 JSON，严格对照 SKILL.md 对照表 ----
classify() {
    local raw="$1"
    local rc="$2"
    "$PY" - "$raw" "$rc" <<'PYEOF'
import json, sys, re

raw = sys.argv[1] if len(sys.argv) > 1 else ""
rc = sys.argv[2] if len(sys.argv) > 2 else ""

# 认证 / 登录态失效类（对应 SKILL.md 对照表：NO_AUTH、AUTH_ERROR 系列、AUTH_REJECTED、
# KEY_MISMATCH、EXPIRED；另含同属本地认证会话缺失的 NO_SESSION / MISSING / UID_MISMATCH）
AUTH_RESULTS = {"NO_AUTH", "AUTH_ERROR", "AUTH_REJECTED", "KEY_MISMATCH",
                "EXPIRED", "NO_SESSION", "MISSING", "UID_MISMATCH"}
AUTH_REASONS = {"KEY_MISMATCH", "DECRYPT_FAILED", "HELPER_PROTOCOL", "HELPER_TIMEOUT"}
# 客户端解密运行时缺失 / 路径非法（不是登录态问题，单独标注，避免诱导重登）
RUNTIME_RESULTS = {"RUNTIME_NOT_FOUND", "INVALID_RUNTIME_PATH"}
# 网络类失败
NET_RESULTS = {"NETWORK", "TIMEOUT"}

def emit(cat, human):
    print("CATEGORY=%s" % cat)
    print("HUMAN=%s" % human)
    sys.exit(0)

try:
    out = json.loads(raw) if raw.strip() else None
except Exception:
    out = None

if not isinstance(out, dict):
    emit("UNKNOWN", "结论：未知失败，签到返回无法解析（exit=%s），请查看日志" % rc)

result = out.get("result")
reason = out.get("reason")
http = out.get("http")
body = out.get("body") if isinstance(out.get("body"), dict) else {}
msg = body.get("msg") or out.get("report") or ""
code = body.get("code")

# 1. 本地前置 / 认证类（优先级最高，先于网络与业务码判断）
if result in AUTH_RESULTS or reason in AUTH_REASONS:
    detail = reason or result or "AUTH_ERROR"
    emit("AUTH", "结论：认证失败，需要用户重新登录（%s）" % detail)

if result in RUNTIME_RESULTS:
    emit("UNKNOWN", "结论：客户端解密运行时不可用（%s），请检查客户端安装与 WORKBUDDY_EXE" % result)

if result in NET_RESULTS:
    emit("NETWORK", "结论：网络失败，本次请求未能送达，下次自动重试（%s）" % result)

# 403 / FORBIDDEN：账号权限或活动条件不满足（无资格，不重试）；不能据此判断登录过期
if result == "FORBIDDEN":
    emit("NO_QUALIFY", "结论：账号权限或活动条件不满足（HTTP 403/FORBIDDEN），无资格，不重试")

if result == "CLAIMED":
    credit = out.get("credit") or out.get("credits_gained")
    streak = out.get("streak_days")
    extra = ""
    if credit is not None:
        extra += " +%s 积分" % credit
    if streak:
        extra += "（连续 %s 天）" % streak
    emit("CLAIMED", "结论：领到积分%s" % extra)

if result == "ALREADY":
    emit("ALREADY", "结论：今日已签（code 10001）")

# 2. claim 联网分支（step=claim，无顶层 result 字段）
if http == 401:
    emit("AUTH", "结论：认证失败，服务端拒绝认证（HTTP 401/AUTH_REJECTED），需要用户重新登录")
if http == 403:
    emit("NO_QUALIFY", "结论：账号权限或活动条件不满足（HTTP 403/FORBIDDEN），无资格，不重试")

# 伪 HTTP 码：-1 连不上/超时，-2 时间预算耗尽主动放弃
if isinstance(http, int) and http in (-1, -2):
    emit("NETWORK", "结论：网络失败（http=%s），下次自动重试" % http)

# 429 + code 10001：上一次请求仍在服务端处理中 / 限流，等待后再跑，勿重复提交
if http == 429 and code == 10001:
    emit("NETWORK", "结论：请求处理中或被限流（HTTP 429/code 10001），稍后再试，勿重复提交")

# 今日已签（幂等返回）
if code == 10001 and re.search(r"已(?:经)?(?:签到|签过|打卡)|今天已签|今日已签", str(msg)):
    emit("ALREADY", "结论：今日已签（code 10001）")

# 领取成功：2xx 且业务码为 0（或无业务码）
if isinstance(http, int) and 200 <= http < 300 and (code is None or code == 0):
    credit = body.get("credit")
    emit("CLAIMED", "结论：领到积分%s" % ((" +%s" % credit) if credit is not None else ""))

# 兜底：未识别的返回
emit("UNKNOWN", "结论：未知失败（http=%s, code=%s），请查看日志" % (http, code))
PYEOF
}

# ============================== 主流程 ==============================

log "INFO" "==== claim.sh 开始 ===="

# 0. 基础运行时检查
if ! command -v "$PY" >/dev/null 2>&1; then
    finish "$EXIT_UNKNOWN" "结论：运行环境异常：未找到 python3，需人工介入"
fi
if [[ ! -f "$SIGNIN_PY" ]]; then
    finish "$EXIT_UNKNOWN" "结论：运行环境异常：签到脚本缺失（$SIGNIN_PY），需人工介入"
fi

# 1. 解析运行时（显式 WB_EXE > /opt > 持久副本 > missing）；仅两者都缺时才自愈安装
resolve_runtime || true
if ! ensure_client; then
    finish "$EXIT_UNKNOWN" "结论：客户端运行时自愈失败，需人工检查安装日志（$WB_LOG）"
fi

# 2. 凭据检查：缺失时绝不自动登录，直接要求重新登录（走取证分支出口）
if [[ ! -f "$WB_AUTH" ]]; then
    log "WARN" "凭据文件缺失：$WB_AUTH（不尝试自动登录）"
    finish_auth "结论：需要用户重新登录（未找到登录凭据：$WB_AUTH）"
fi

# 3. 执行 claim（幂等）。stderr 落日志；stdout 为单行 JSON，原样记录。
claim_json=""
claim_rc=0
# RUNTIME_LD_PREFIX 只作用于本 claim 子进程（解密运行时），不 export 到脚本全局；
# 经 env 传入（展开后的词不会被 bash 再识别为内联赋值前缀）。
claim_json="$(WORKBUDDY_AUTH_FILE="$WB_AUTH" WORKBUDDY_EXE="$WB_EXE" \
    env ${RUNTIME_LD_PREFIX:+$RUNTIME_LD_PREFIX} \
    "$PY" "$SIGNIN_PY" claim 2>>"$WB_LOG")"
claim_rc=$?

# 退出码与原始 JSON 一行落盘（signin.py 内部已对 token / 加密串做脱敏）
log "CLAIM" "exit=$claim_rc json=$claim_json"

# 4. 分类
classify_out="$(classify "$claim_json" "$claim_rc")"
category="$(printf '%s\n' "$classify_out" | sed -n 's/^CATEGORY=//p')"
human="$(printf '%s\n' "$classify_out" | sed -n 's/^HUMAN=//p')"
[[ -z "$human" ]] && human="结论：未知失败，分类结果缺失，请查看日志"

# 5. 按类别映射退出码
case "$category" in
    CLAIMED|ALREADY) exit_code="$EXIT_OK" ;;
    AUTH)            exit_code="$EXIT_AUTH" ;;
    NETWORK)         exit_code="$EXIT_NETWORK" ;;
    NO_QUALIFY)      exit_code="$EXIT_DENIED" ;;
    *)               exit_code="$EXIT_UNKNOWN" ;;
esac

# 仅认证/登录态失效分支取证登录链接；正常与网络、未知失败路径一行取证逻辑都不执行。
if [[ "$exit_code" == "$EXIT_AUTH" ]]; then
    finish_auth "$human"
fi

finish "$exit_code" "$human"
