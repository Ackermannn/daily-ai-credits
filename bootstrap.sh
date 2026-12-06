#!/usr/bin/env bash
# bootstrap.sh — 环境自检 + 依赖补装尝试 + 下一步提示
#
# 设计约束：
#   - 幂等：可重复执行，第二次输出与第一次一致（不含时间戳/随机量），无副作用。
#   - 零凭据：不读取、不写入、不打印任何 token / 授权链接。
#   - 不静默：缺什么就明确输出「缺什么 + 怎么补」，绝不假装通过。
#   - 不越权：不 sudo、不改系统配置、不创建定时任务。
#
# 用法：
#   bash bootstrap.sh              # 自检 + 尝试补装 Python 依赖
#   bash bootstrap.sh --no-install # 只自检，不装任何东西
#   bash bootstrap.sh --help
#
# 退出码：0=关键项齐备；1=有阻塞项（看 SUMMARY 里的 [FIX]）

set -uo pipefail

INSTALL=1
for arg in "$@"; do
  case "$arg" in
    --no-install) INSTALL=0 ;;
    --help|-h)
      sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
      exit 0 ;;
    *)
      echo "未知参数：$arg（用 --help 查看用法）" >&2
      exit 2 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PY:-python3}"

OK_COUNT=0
WARN_COUNT=0
FAIL_COUNT=0
BLOCKERS=""

ok()   { printf '  [ OK ] %s\n' "$*"; OK_COUNT=$((OK_COUNT+1)); }
warn() { printf '  [WARN] %s\n' "$*"; WARN_COUNT=$((WARN_COUNT+1)); }
fail() { printf '  [FIX ] %s\n' "$*"; FAIL_COUNT=$((FAIL_COUNT+1)); BLOCKERS="${BLOCKERS}${BLOCKERS:+$'\n'}  - $*"; }
sec()  { printf '\n== %s ==\n' "$*"; }

printf 'daily-ai-credits bootstrap\n'
printf '仓库目录：%s\n' "$SCRIPT_DIR"

# ---------------------------------------------------------------- 1. 基础环境
sec "1. 基础环境"

OS_NAME="$(uname -s 2>/dev/null || echo unknown)"
ARCH="$(uname -m 2>/dev/null || echo unknown)"
case "$OS_NAME" in
  Linux)  ok "OS: Linux/$ARCH（WorkBuddy 仅支持 Linux x64）" ;;
  Darwin) warn "OS: macOS/$ARCH —— 可部署 Trae / Qoder；WorkBuddy 仅支持 Linux，跳过" ;;
  *)      fail "OS: $OS_NAME/$ARCH 不受支持；本仓库脚本面向 Linux/macOS" ;;
esac

if command -v git >/dev/null 2>&1; then
  ok "git: $(git --version 2>/dev/null)"
else
  fail "git 缺失 → 安装：apt-get install git / brew install git"
fi

# ---------------------------------------------------------------- 2. Python
sec "2. Python"

PY_BIN="$(command -v "$PY" 2>/dev/null || true)"
if [ -n "$PY_BIN" ]; then
  PY_VER="$("$PY" -c 'import sys;print("%d.%d.%d"%sys.version_info[:3])' 2>/dev/null || echo unknown)"
  PY_MAJOR="$("$PY" -c 'import sys;print(sys.version_info[0])' 2>/dev/null || echo 0)"
  PY_MINOR="$("$PY" -c 'import sys;print(sys.version_info[1])' 2>/dev/null || echo 0)"
  if [ "$PY_MAJOR" -ge 3 ] && [ "$PY_MINOR" -ge 8 ]; then
    ok "python3: $PY_VER（$PY_BIN）"
  else
    fail "python3 版本过低：$PY_VER（需 ≥ 3.8）→ 升级 Python 3"
  fi
else
  fail "python3 缺失 → 安装 Python 3.8+（apt-get install python3 / brew install python）"
fi

# cryptography / requests：仅在 python3 可用时检测
if [ -n "$PY_BIN" ]; then
  if "$PY" -c 'import cryptography' >/dev/null 2>&1; then
    ok "cryptography: $("$PY" -c 'import cryptography;print(cryptography.__version__)' 2>/dev/null)"
  else
    if [ "$INSTALL" -eq 1 ]; then
      printf '  [ .. ] cryptography 缺失，尝试安装（--user）...\n'
      if "$PY" -m pip install --user --quiet cryptography >/dev/null 2>&1 \
         && "$PY" -c 'import cryptography' >/dev/null 2>&1; then
        ok "cryptography: 已补装"
      else
        fail "cryptography 缺失（Trae 静默续期需要）→ $PY -m pip install --user cryptography；若报 externally-managed，追加 --break-system-packages 或改用 venv"
      fi
    else
      fail "cryptography 缺失（Trae 静默续期需要）→ $PY -m pip install --user cryptography"
    fi
  fi

  if "$PY" -c 'import requests' >/dev/null 2>&1; then
    ok "requests: $("$PY" -c 'import requests;print(requests.__version__)' 2>/dev/null)（可选）"
  else
    warn "requests 未安装（可选，Trae 会退回标准库 urllib，不影响运行）"
  fi
fi

# ---------------------------------------------------------------- 3. Node
sec "3. Node（Qoder 解码器需要）"

if command -v node >/dev/null 2>&1; then
  NODE_VER="$(node --version 2>/dev/null)"
  NODE_MAJOR="$(printf '%s' "$NODE_VER" | sed 's/^v//' | cut -d. -f1)"
  case "$NODE_MAJOR" in
    ''|*[!0-9]*) warn "node 版本无法识别：$NODE_VER" ;;
    *)
      if [ "$NODE_MAJOR" -ge 18 ]; then
        ok "node: $NODE_VER"
      else
        warn "node 版本偏低：$NODE_VER（建议 ≥ 18；官方实测 v22）→ 升级 Node 22"
      fi ;;
  esac
else
  fail "node 缺失 → 安装 Node 22（nvm install 22 / brew install node）；Qoder 无法部署"
fi

# ---------------------------------------------------------------- 4. Qoder
sec "4. Qoder CN"

QODER_CLI_FOUND=""
if command -v qoderclicn >/dev/null 2>&1; then
  QODER_CLI_FOUND="$(command -v qoderclicn)"
fi
if [ -z "$QODER_CLI_FOUND" ]; then
  for c in "$HOME"/.qoder-cn/bin/qoderclicn/qoderclicn-*; do
    [ -x "$c" ] && { QODER_CLI_FOUND="$c"; break; }
  done
fi
if [ -n "$QODER_CLI_FOUND" ]; then
  ok "Qoder CLI: $QODER_CLI_FOUND"
else
  fail "Qoder CLI 缺失 → 需本人安装 Qoder CN CLI（本脚本不代为下载）"
fi

if [ -f "$HOME/.qoder-cn/.auth/user" ]; then
  ok "Qoder 登录态: 存在（~/.qoder-cn/.auth/user）"
else
  fail "Qoder 未登录 → 需本人执行 qoderclicn login（授权必须本人完成）"
fi

if [ -f "$SCRIPT_DIR/qoder/wasm/qoder_auth.wasm" ]; then
  ok "qoder_auth.wasm: 已提取（$(wc -c <"$SCRIPT_DIR/qoder/wasm/qoder_auth.wasm" 2>/dev/null | tr -d ' ') 字节）"
else
  warn "qoder_auth.wasm 未提取 → 首次部署先跑：cd \"$SCRIPT_DIR/qoder\" && python3 extract-wasm.py"
fi

# ---------------------------------------------------------------- 5. WorkBuddy
sec "5. WorkBuddy"

if [ "$OS_NAME" = "Linux" ]; then
  WB_FOUND=""
  if [ -x /opt/WorkBuddy/workbuddy ]; then
    WB_FOUND="/opt/WorkBuddy/workbuddy"
  elif [ -x "$HOME/.wb-runtime/WorkBuddy/workbuddy" ]; then
    WB_FOUND="$HOME/.wb-runtime/WorkBuddy/workbuddy"
  fi
  if [ -n "$WB_FOUND" ]; then
    ok "WorkBuddy 客户端: $WB_FOUND"
  else
    warn "WorkBuddy 客户端未找到（/opt 与 ~/.wb-runtime 均无）→ claim.sh 首次运行会尝试自愈安装（需 sudo + 网络）"
  fi

  if [ -f "$HOME/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info" ]; then
    ok "WorkBuddy 登录态: 存在"
  else
    fail "WorkBuddy 未登录 → 需本人打开客户端登录一次（授权必须本人完成）"
  fi

  if command -v Xvfb >/dev/null 2>&1 && command -v xdotool >/dev/null 2>&1; then
    ok "Xvfb / xdotool: 已安装（取证登录链接可用）"
  else
    warn "Xvfb 或 xdotool 缺失（仅影响退出码 3 时取证登录链接）→ apt-get install xvfb xdotool"
  fi
else
  warn "非 Linux，跳过 WorkBuddy 检测"
fi

# ---------------------------------------------------------------- 6. Trae
sec "6. Trae CN"

if [ -x "$SCRIPT_DIR/trae/claim.sh" ] || [ -f "$SCRIPT_DIR/trae/claim.sh" ]; then
  ok "入口存在: trae/claim.sh"
else
  fail "trae/claim.sh 缺失 → 仓库不完整，重新 git clone"
fi

if [ -f "$SCRIPT_DIR/trae/token.json" ]; then
  PERM="$(ls -l "$SCRIPT_DIR/trae/token.json" 2>/dev/null | cut -c1-10)"
  case "$PERM" in
    -------*) ok "Trae 凭据: 存在且权限已收紧（$PERM）" ;;
    *)        warn "Trae 凭据存在但权限过宽（$PERM）→ chmod 0600 \"$SCRIPT_DIR/trae/token.json\"" ;;
  esac
else
  fail "Trae 凭据缺失（token.json）→ 需本人在已登录的 Trae 环境导出，放入 $SCRIPT_DIR/trae/ 并 chmod 0600"
fi

# ---------------------------------------------------------------- 7. 仓库完整性
sec "7. 仓库完整性（入口脚本语法）"

check_bash() {
  if [ -f "$1" ]; then
    if bash -n "$1" 2>/dev/null; then ok "bash -n $(basename "$1")"; else fail "bash -n 失败：$1"; fi
  fi
}
check_py() {
  [ -f "$1" ] && [ -n "$PY_BIN" ] || return 0
  local tmpd rc
  tmpd="$(mktemp -d 2>/dev/null)" || tmpd=""
  if [ -z "$tmpd" ]; then
    fail "无法创建临时目录，跳过 py_compile：$1"
    return 0
  fi
  # 编译到临时目录：只校验语法，不在仓库里生成 __pycache__（零副作用）
  "$PY" -c 'import py_compile,sys,os;py_compile.compile(sys.argv[1],cfile=os.path.join(sys.argv[2],"out.pyc"),doraise=True)' "$1" "$tmpd" >/dev/null 2>&1
  rc=$?
  rm -rf "$tmpd"
  if [ "$rc" -eq 0 ]; then
    ok "py_compile $(basename "$1")"
  else
    fail "py_compile 失败：$1"
  fi
}

check_bash "$SCRIPT_DIR/workbuddy/claim.sh"
check_py   "$SCRIPT_DIR/workbuddy/scripts/signin.py"
check_bash "$SCRIPT_DIR/trae/claim.sh"
check_py   "$SCRIPT_DIR/trae/claim.py"
check_bash "$SCRIPT_DIR/qoder/qoder-claim.sh"
check_py   "$SCRIPT_DIR/qoder/qoder_claim.py"
check_py   "$SCRIPT_DIR/qoder/auth_decode.py"
check_py   "$SCRIPT_DIR/qoder/extract-wasm.py"

if command -v node >/dev/null 2>&1; then
  for f in "$SCRIPT_DIR/qoder/wasm/decode.mjs" "$SCRIPT_DIR/qoder/wasm/glue.mjs"; do
    [ -f "$f" ] || continue
    if node --check "$f" >/dev/null 2>&1; then ok "node --check $(basename "$f")"; else fail "node --check 失败：$f"; fi
  done
fi

# 清理 py_compile 可能留下的 __pycache__（保持目录干净、避免误提交）
find "$SCRIPT_DIR" -type d -name '__pycache__' -prune -exec rm -rf {} + 2>/dev/null || true

# ---------------------------------------------------------------- 8. 汇总
sec "SUMMARY"
printf '  OK=%d  WARN=%d  FIX=%d\n' "$OK_COUNT" "$WARN_COUNT" "$FAIL_COUNT"

if [ "$FAIL_COUNT" -gt 0 ]; then
  printf '\n需要处理：\n%s\n' "$BLOCKERS"
fi

cat <<EOF

下一步：
  1. 若上面有 [FIX]，先按提示补齐（授权类必须本人完成）。
  2. 逐家试跑：
       cd "$SCRIPT_DIR/workbuddy" && bash claim.sh ; echo "exit=\$?"
       cd "$SCRIPT_DIR/trae"      && bash claim.sh ; echo "exit=\$?"
       cd "$SCRIPT_DIR/qoder"     && python3 extract-wasm.py && bash qoder-claim.sh ; echo "exit=\$?"
  3. 退出码：0=成功/已领，1=异常，3=需本人重新授权（停下找人），4=网络失败可重试，5=无资格不重试。
  4. 挂定时任务：WorkBuddy 00:05 / Trae 09:05 / Qoder 10:10（兜底 10:40、11:10）。
     脚本不会自动创建定时任务；没有平台能力时请把 cron 行交给用户自行安装。
  5. 详细步骤见 AGENTS.md。
EOF

if [ "$FAIL_COUNT" -gt 0 ]; then
  exit 1
fi
exit 0
