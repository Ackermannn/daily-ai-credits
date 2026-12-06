# Agent 接手走查证据记录（只给 URL + 一句话的模拟部署）

> **走查性质**：模拟「用户只给一个仓库 URL 和一句『按说明部署好』」的场景，从干净环境独立 clone 一份全新副本，严格按仓库内 `AGENTS.md` 走完整条部署流程，逐条记录真实命令与真实输出。本文所有结论均来自本次实跑；未跑到的步骤明确标注「未验证」，不臆造通过。

- **仓库 URL**：https://github.com/Ackermannn/daily-ai-credits
- **克隆目标（全新空目录，不复用主工作副本）**：`/home/user/.doubao/agent_mode/workspace/walkthrough-clean`
- **走查时间**：2026-12-07 02:18 – 02:24（Asia/Shanghai, UTC+8）
- **Clone HEAD**：`75f35613a597cf545b6b6563051a8b2acfb66618`（短 `75f3561`，分支 `main`，提交时间 2026-12-07 02:17:36 +0800）
- **本机环境（实跑探测）**：Linux x86_64；python3 3.12.11（`/opt/python3.12/bin/python3`）；node v22.23.4（`/opt/nodejs/22/bin/node`）；cryptography 50.0.2；requests 2.34.2；Xvfb `/usr/bin/Xvfb`；xdotool `/usr/bin/xdotool`；git 2.34.1。
- **跟踪文件数**：22（`git ls-files | wc -l`）。

---

## 0. 走查边界与纪律

- 本次走查**没有**向 clone 目录复制、创建、伪造任何 `token.json` / 凭据 / 授权链接。
- Trae 一步按任务要求：不把本机既有凭据拷进 clone；仅用环境变量 `TRAE_DIR` 指向本机已有凭据目录来验证 clone 内脚本本身可用，并在下文标注这是「复用本机既有凭据，不是向用户索要」。
- 所有日志 grep 仅用于核查「日志里有没有令牌原文」，不在本文张贴任何令牌、refreshToken、授权链接或设备私钥。

---

## 1. 第一步：干净 clone

### 命令

```bash
rm -rf /home/user/.doubao/agent_mode/workspace/walkthrough-clean
git clone https://github.com/Ackermannn/daily-ai-credits \
  /home/user/.doubao/agent_mode/workspace/walkthrough-clean
```

### 真实输出

```
Cloning into '/home/user/.doubao/agent_mode/workspace/walkthrough-clean'...
exit=0
```

### HEAD 与文件清单

```bash
$ git log -1 --format='HEAD=%H%nshort=%h%nbranch=%D%ndate=%ci'
HEAD=75f35613a597cf545b6b6563051a8b2acfb66618
short=75f3561
branch=HEAD -> main, origin/main, origin/HEAD
date=2026-12-07 02:17:36 +0800
```

`git ls-files`（22 个跟踪文件）：

```
AGENTS.md  bootstrap.sh  .gitignore  llms.txt  README.md
qoder/AGENTS.md  qoder/auth_decode.py  qoder/extract-wasm.py  qoder/extract-wasm.sh
qoder/qoder_claim.py  qoder/qoder-claim.sh  qoder/README.md
qoder/wasm/decode.mjs  qoder/wasm/glue.mjs
trae/AGENTS.md  trae/claim.py  trae/claim.sh  trae/README.md
workbuddy/AGENTS.md  workbuddy/claim.sh  workbuddy/README.md
workbuddy/scripts/signin.py
```

**结论**：clone 成功（exit=0），HEAD = `75f3561`；仓库不含任何凭据 / 日志 / wasm 产物。

---

## 2. 第二步：只读 AGENTS.md，按其执行环境自检

先完整通读 clone 内 `AGENTS.md`（254 行）及三家子目录 `AGENTS.md`、各脚本源码，再按 §1 的 12 项检测表逐条实跑。

### 2.1 路径变量（按实际 clone 位置适配）

文档 §1 给的默认是 `export REPO="$HOME/daily-ai-credits"`，并注明「你 clone 到哪就改哪」。本次实际变量：

```bash
export REPO="/home/user/.doubao/agent_mode/workspace/walkthrough-clean"
export WB_BASE="$REPO/workbuddy"
export TRAE_BASE="$REPO/trae"
export QODER_BASE="$REPO/qoder"
```

### 2.2 12 项自检逐条实跑

| # | 检查项 | 文档检测命令（原样） | 真实输出片段 | 结论 |
| --- | --- | --- | --- | --- |
| 1 | 操作系统 | `uname -s && uname -m` | `Linux` / `x86_64` | 通过 |
| 2 | python3 | `python3 --version` | `Python 3.12.11`（`/opt/python3.12/bin/python3`） | 通过 |
| 3 | node | `node --version` | `v22.23.4`（`/opt/nodejs/22/bin/node`） | 通过 |
| 4 | cryptography | `python3 -c 'import cryptography; print(cryptography.__version__)'` | `50.0.2` | 通过 |
| 5 | requests（可选） | `python3 -c 'import requests'` | `2.34.2`，`requests_ok` | 通过（可选依赖已装） |
| 6 | Qoder CLI | `command -v qoderclicn \|\| ls ~/.qoder-cn/bin/qoderclicn/qoderclicn-*` | `/home/user/.local/bin/qoderclicn`（软链 → `qoderclicn-1.1.106`） | 通过 |
| 7 | Qoder 登录态 | `test -f ~/.qoder-cn/.auth/user && echo yes` | `yes` | 通过 |
| 8 | WorkBuddy 客户端 | `test -x /opt/WorkBuddy/workbuddy \|\| ls ~/.wb-runtime/WorkBuddy/workbuddy 2>/dev/null` | `/home/user/.wb-runtime/WorkBuddy/workbuddy` | 通过（持久副本回落，`/opt/WorkBuddy` 不存在） |
| 9 | WorkBuddy 登录态 | `test -f ~/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info && echo yes` | `yes` | 通过 |
| 10 | Xvfb / xdotool | `command -v Xvfb; command -v xdotool` | `/usr/bin/Xvfb`；`/usr/bin/xdotool` | 通过 |
| 11 | Trae 凭据 | `test -f "$TRAE_BASE/token.json" && echo yes` | `no`（clone 内无 `token.json`） | **未通过（干净 clone 预期，硬停点 E）** |
| 12 | git | `git --version` | `git version 2.34.1` | 通过 |

**统计**：12 项中 **11 项通过，1 项未通过**；唯一未通过项是 Trae `token.json` 缺失——干净仓库按设计不携带个人凭据，属预期硬停点，不是环境损坏。

### 2.3 文档声明与脚本真实实现的一致性核对

逐项比对文档说法与源码实际实现：

| 文档说法 | 源码实证 | 是否一致 |
| --- | --- | --- |
| Trae 真实变量名 `TRAE_DIR` | `trae/claim.py:33` `BASE = os.environ.get("TRAE_DIR") or os.path.dirname(...)` | 一致 |
| Qoder 真实变量名 `QODER_SKILL_DIR` | `qoder/qoder-claim.sh:48` `QODER_SKILL_DIR="${QODER_SKILL_DIR:-$QODER_SCRIPT_DIR}"` | 一致 |
| WorkBuddy 真实变量名 `WB_SKILL_DIR` | `workbuddy/claim.sh:57` `WB_SKILL_DIR="${WB_SKILL_DIR:-$SCRIPT_DIR}"` | 一致 |
| Qoder `Cosy-ClientType` 必须是 `10` | `qoder/qoder_claim.py:74` `CLIENT_TYPE = "10"`；`:419` 请求头 `"Cosy-ClientType": CLIENT_TYPE` | 一致 |
| Trae Authorization 必须是 `Cloud-IDE-JWT <token>`（不是 Bearer） | `trae/claim.py:342`、`:354` `headers["Authorization"] = f"Cloud-IDE-JWT {token['Token']}"` | 一致 |
| Qoder CLI 路径解析：`QODER_CLI` > `~/.local/bin/qoderclicn` > glob `~/.qoder-cn/bin/qoderclicn/qoderclicn-*` | `qoder/extract-wasm.py:51-65`、`qoder-claim.sh:74-98` 同序 | 一致 |
| WorkBuddy 运行时解析：显式 `WB_EXE` > `/opt` > 持久副本 > 自愈安装 | `workbuddy/claim.sh:98-139` 同序 | 一致 |

文档里列出的 Qoder 覆盖变量（`QODER_CREDS` / `QODER_NODE` / `QODER_SKILL_DIR` / `QODER_REGION` / `QODER_API_BASE` / `QODER_FETCH_TIMEOUT` / `QODER_MACHINE_ID_FILE` / `QODER_UMID_FILE` / `QODER_AUTH_DIR`）均能在 `qoder_claim.py` / `qoder-claim.sh` / `auth_decode.py:40` / `decode.mjs:12` 找到真实读取点，无虚构变量。

---

## 3. 第三步：bootstrap.sh 连跑两次并比对

### 命令

```bash
cd /home/user/.doubao/agent_mode/workspace/walkthrough-clean
bash bootstrap.sh > /tmp/wt-bs1.txt 2>&1; echo "exit=$?"
bash bootstrap.sh > /tmp/wt-bs2.txt 2>&1; echo "exit=$?"
diff /tmp/wt-bs1.txt /tmp/wt-bs2.txt
find . -name __pycache__ -o -name '*.pyc'
```

### 真实结果

- `bs1 exit=1`，`bs2 exit=1`。
- `diff /tmp/wt-bs1.txt /tmp/wt-bs2.txt` → **输出为空（两次逐字节一致）**。
- `find` 未发现 `__pycache__` / `*.pyc` 残留（bootstrap 把 py_compile 编译到 `mktemp -d` 临时目录，跑完即删，不在仓库留缓存）。
- 跑前 `git status --porcelain` 为空。

### 首次 SUMMARY 真实内容（`/tmp/wt-bs1.txt`）

```
== 1. 基础环境 ==
  [ OK ] OS: Linux/x86_64（WorkBuddy 仅支持 Linux x64）
  [ OK ] git: git version 2.34.1

== 2. Python ==
  [ OK ] python3: 3.12.11（/opt/python3.12/bin/python3）
  [ OK ] cryptography: 50.0.2
  [ OK ] requests: 2.34.2（可选）

== 3. Node（Qoder 解码器需要） ==
  [ OK ] node: v22.23.4

== 4. Qoder CN ==
  [ OK ] Qoder CLI: /home/user/.local/bin/qoderclicn
  [ OK ] Qoder 登录态: 存在（~/.qoder-cn/.auth/user）
  [WARN] qoder_auth.wasm 未提取 → 首次部署先跑：cd ".../qoder" && python3 extract-wasm.py

== 5. WorkBuddy ==
  [ OK ] WorkBuddy 客户端: /home/user/.wb-runtime/WorkBuddy/workbuddy
  [ OK ] WorkBuddy 登录态: 存在
  [ OK ] Xvfb / xdotool: 已安装（取证登录链接可用）

== 6. Trae CN ==
  [ OK ] 入口存在: trae/claim.sh
  [FIX ] Trae 凭据缺失（token.json）→ 需本人在已登录的 Trae 环境导出，放入 .../trae/ 并 chmod 0600

== 7. 仓库完整性（入口脚本语法） ==
  [ OK ] bash -n claim.sh
  [ OK ] py_compile signin.py
  [ OK ] bash -n claim.sh
  [ OK ] py_compile claim.py
  [ OK ] bash -n qoder-claim.sh
  [ OK ] py_compile qoder_claim.py
  [ OK ] py_compile auth_decode.py
  [ OK ] py_compile extract-wasm.py
  [ OK ] node --check decode.mjs
  [ OK ] node --check glue.mjs

== SUMMARY ==
  OK=22  WARN=1  FIX=1
```

### 每个 [FIX] / [WARN] 是否「干净环境本来就该缺」

- **`[FIX] Trae 凭据缺失（token.json）`**：**是，干净 clone 本就该缺**。`token.json` 是个人凭据，按硬停点 E 必须由账号本人导出，仓库不携带、脚本不伪造。这是 bootstrap 退出码 1 的唯一原因。
- **`[WARN] qoder_auth.wasm 未提取`**：**是，干净 clone 本就该缺**。wasm 是第三方二进制，由 `extract-wasm.py` 从本机 CLI 现场提取，已在 `.gitignore` 内不随仓库分发；在第 4 步 Qoder 流程生成后，该项由 WARN 转 OK。
- 第 7 节 10 项语法检查全部 `[ OK ]`。

> 补记：第 4 步生成 wasm、且本次在 clone 内修补 Trae 脚本后，复跑 bootstrap 为 `OK=23  WARN=0  FIX=1`，退出码仍为 1（唯一阻塞项仍是 Trae 凭据缺失）；与首次输出的差异仅为 wasm 由 WARN 转 OK 及计数变化。

---

## 4. 第四步：逐家走真实部署路径

### 4.1 WorkBuddy（每日签到领积分）

#### 语法自检（离线、不联网、不写凭据）

```bash
cd "$WB_BASE"
bash -n claim.sh && python3 -m py_compile scripts/signin.py && echo "SYNTAX_OK"
```

真实输出：

```
SH_OK
PY_OK
SYNTAX_OK
```

#### 试跑（幂等，连跑两次）

```bash
bash claim.sh; echo "exit=$?"
bash claim.sh; echo "second_exit=$?"
```

真实输出：

```
结论：今日已签（code 10001）
exit=0
结论：今日已签（code 10001）
second_exit=0
```

日志落盘（`$HOME/workbuddy-claim.log`，节选）：

```
[2026-12-07 02:20:22] [INFO] runtime=persistent 来源=persistent-copy path=/home/user/.wb-runtime/WorkBuddy/workbuddy
[2026-12-07 02:20:23] [CLAIM] exit=0 json={"step": "claim", "http": 400, "body": {"code": 10001, "msg": "今天已签到，请明天再来", "requestId": "1901ddd6-..."}, "needs_attention": false}
[2026-12-07 02:20:23] [RESULT] exit=0 结论：今日已签（code 10001）
```

**结论**：两次均 **exit=0**，第二次为幂等「今日已签」，符合验收标准。客户端走持久副本回落，未触发自愈安装分支。

### 4.2 Qoder CN（每日活动 Credits）

#### ① 提取 wasm（必须先跑）

```bash
cd "$QODER_BASE"
python3 extract-wasm.py; echo "extract_exit=$?"
ls -l wasm/qoder_auth.wasm
```

真实输出：

```
OK: 写出 /home/user/.doubao/agent_mode/workspace/walkthrough-clean/qoder/wasm/qoder_auth.wasm（298161 字节；导出含 credential_storage_decrypt）
extract_exit=0
-rw-r--r-- 1 user user 298161 Dec  7 02:20 wasm/qoder_auth.wasm
```

#### ② 语法自检

```bash
bash -n qoder-claim.sh && python3 -m py_compile qoder_claim.py auth_decode.py extract-wasm.py && echo "SYNTAX_OK"
node --check wasm/decode.mjs && node --check wasm/glue.mjs && echo "NODE_OK"
```

真实输出：

```
SH_OK
PY_OK
SYNTAX_OK
NODE_OK
```

#### ③ 解码器脱敏验证（只输出摘要，不含令牌本体）

```bash
node wasm/decode.mjs; echo "decode_exit=$?"
```

真实输出（stderr 有一条 wasm-bindgen 弃用提示，不影响结果）：

```
using deprecated parameters for `initSync()`; pass a single object instead
{"ok":true,"accessTokenLen":27,"refreshTokenLen":28,"expiresAt":1799166944000,"refreshTokenExpiresAt":1827678944000,"uid":"01a24521-...","loginMethod":"browser"}
decode_exit=0
```

输出仅含长度 / 时间戳 / uid / 登录方式，无 accessToken / refreshToken 本体。

#### ④ 试跑（连跑两次）

```bash
bash qoder-claim.sh; echo "first_exit=$?"
bash qoder-claim.sh; echo "second_exit=$?"
```

真实输出：

```
结论：今日已领，无需重复领取（本轮已领：每日活动均已领取；下次刷新 2026-12-07 10:00 (UTC+8)；另有 3 条浏览 / 任务类活动无需领取）
first_exit=0
结论：今日已领，无需重复领取（本轮已领：每日活动均已领取；下次刷新 2026-12-07 10:00 (UTC+8)；另有 3 条浏览 / 任务类活动无需领取）
second_exit=0
```

日志落盘（`$HOME/qoder-cn-claim.log`，节选）：

```
[2026-12-07 02:20:36] [INFO] runtime=symlink path=/home/user/.local/bin/qoderclicn
[2026-12-07 02:20:36] [CLAIM] exit=0 json={"body": {"browse_tasks": 3, "campaigns_total": 4, "claimable": 0, "claimed_benefit": 1, "showCampaign": true}, "http": 200, "needs_attention": false, "report": "本轮已领：每日活动均已领取；下次刷新 2026-12-07 10:00 (UTC+8)；另有 3 条浏览 / 任务类活动无需领取", "result": "ALREADY", "step": "list_campaigns"}
[2026-12-07 02:20:37] [RESULT] exit=0 结论：今日已领，无需重复领取（...）
```

**结论**：两次均 **exit=0**，分类 `ALREADY`，第二次幂等成功；`claimable=0`、`claimed_benefit=1`，本轮无可新领活动。

### 4.3 Trae CN（每日签到领 Credits）

> **纪律说明**：本次走查**没有**把任何 `token.json` 复制进 clone。干净机器上这一步应落到**硬停点 E**（需本人在已登录的 Trae 环境导出凭据）。为验证 clone 内脚本本身可用，按任务要求用环境变量 `TRAE_DIR` 指向本机既有凭据目录 `/home/user/trae-claim` 跑一次——这是**复用本机既有凭据做脚本可用性验证，不是向用户索要，也不是代用户导出**。

#### ① clone 内离线语法自检（不联网、不写凭据）

```bash
cd "$TRAE_BASE"
ls -la   # 确认 clone 内无 token.json / state.json / logs/
bash -n claim.sh && python3 -m py_compile claim.py && echo "SYNTAX_OK"
```

真实输出：clone `trae/` 初始仅 `AGENTS.md / claim.py / claim.sh / README.md`，语法自检 `SYNTAX_OK`。

#### ② 干净 clone 直接跑（无凭据）——暴露缺陷

```bash
bash claim.sh; echo "clean_trae_exit=$?"
```

**修补前实测**真实输出：

```
（exit=1，elapsed=0.01s）
clean_trae_exit=1
```

日志：

```
[2026-12-07T02:21:37+08:00] ERROR 凭证文件不可读: FileNotFoundError: [Errno 2] No such file or directory: '.../trae/token.json'
[2026-12-07T02:21:37+08:00] exit=1 status=- conclusion= credits=None refreshed=false elapsed=0.01s token_len=0 refresh_len=0
```

按 `AGENTS.md` §3 硬停点 E 与 §5 退出码表，「无 token.json / 需重新登录」应返回 **exit=3**，实测却是 **exit=1**。根因与修补见 §6 问题 P1。

#### ③ 修补后：干净 clone 应落到硬停点 E（exit=3）

```bash
bash claim.sh; echo "patched_trae_exit=$?"
```

真实输出（P1 修补后）：

```
需要登录（exit=3，elapsed=0.01s）
patched_trae_exit=3
```

日志：

```
[2026-12-07T02:23:02+08:00] ERROR 凭证文件不可读: FileNotFoundError: [Errno 2] No such file or directory: '.../trae/token.json'
[2026-12-07T02:23:02+08:00] exit=3 status=- conclusion=需要登录 credits=None refreshed=false elapsed=0.01s token_len=0 refresh_len=0
```

#### ④ 复用本机既有凭据验证脚本可用（`TRAE_DIR` 外置）

```bash
TRAE_DIR=/home/user/trae-claim bash claim.sh; echo "trae_exit=$?"
```

真实输出：

```
今日已领（credits=100）（exit=0，elapsed=0.19s）
trae_exit=0
```

既有凭据目录日志尾：

```
[2026-12-07T02:23:06+08:00] exit=0 status=checked_in conclusion=今日已领（credits=100） credits=100 refreshed=false elapsed=0.19s token_len=1004 refresh_len=61
```

**结论**：clone 内 `claim.py` 在有效凭据下 **exit=0**；本次 `refreshed=false`（令牌仍在有效期，未触发续期）。干净机器无凭据时，修补后正确落到 **exit=3 硬停点 E**。

### 4.4 日志查令牌原文（三家验收 grep）

主文档 §4 命令（按实际路径）：

```bash
grep -nE 'eyJ[A-Za-z0-9_-]{20,}|[A-Za-z0-9_-]{40,}\.[A-Za-z0-9_-]{20,}\.' \
  "$HOME/workbuddy-claim.log" "$HOME/qoder-cn-claim.log" "trae/logs/"*.log 2>/dev/null \
  | grep -v 'redacted' || echo "NO_TOKEN_IN_LOG"
```

真实输出：

```
NO_TOKEN_IN_LOG
```

Trae 既有凭据目录日志单独 grep（过滤 `***` 脱敏串）：

```bash
grep -nE 'eyJ[A-Za-z0-9_-]{20,}|[A-Za-z0-9_-]{40,}\.[A-Za-z0-9_-]{20,}\.' \
  /home/user/trae-claim/logs/*.log 2>/dev/null | grep -v '\*\*\*' || echo "NO_TOKEN_IN_LOG_TRAE"
```

真实输出：

```
NO_TOKEN_IN_LOG_TRAE
```

**结论**：三家持久化日志中均查不到完整 JWT / 长令牌原文，脱敏生效。

---

## 5. 第五步：敏感文件复核

### 5.1 跟踪文件清单扫描

```bash
git ls-files | grep -E 'token\.json|state\.json|\.log$|\.wasm$|accounts/|\.pyc$|__pycache__' && echo FOUND_SENSITIVE_TRACKED || echo NONE_TRACKED
```

真实输出：`NONE_TRACKED` —— 22 个跟踪文件中**没有** `token.json` / `state.json` / `*.log` / `*.wasm` / `accounts/` / `*.pyc` / `__pycache__`。

### 5.2 工作树产物与 .gitignore 拦截

```bash
git status --porcelain
git status --porcelain --ignored | grep '^!!'
find . -path ./.git -prune -o \( -name '*.wasm' -o -name '*.pyc' -o -name '__pycache__' -o -name '*.log' -o -name 'token.json' -o -name 'state.json' -o -type d -name accounts \) -print
```

真实结果：

- `git status --porcelain` 仅一行：` M trae/claim.py`（即 §6-P1 在 clone 内的本地修补）。
- 被 `.gitignore` 挡成忽略态（`!!`）的运行时产物：

```
!! qoder/wasm/qoder_auth.wasm
!! trae/logs/
!! workbuddy/scripts/accounts/
```

- `.gitignore` 规则命中实证：

```
.gitignore:24:qoder/wasm/*.wasm   → qoder/wasm/qoder_auth.wasm
.gitignore:17:__pycache__/        → trae/__pycache__/claim.cpython-312.pyc
.gitignore:8:accounts/            → workbuddy/scripts/accounts/
```

- `accounts/` 内仅一个 0 字节 `.signin.lock`（签到锁文件，被 `.gitignore:9 .signin.lock` 一并忽略），无任何账号凭据。
- 全树扫描（排除 `.git`）未发现 `token.json` / `state.json` / `*.credentials` / `*.cred`。

**结论**：第 4 步生成的 wasm、`__pycache__`、日志、账号锁文件全部被 `.gitignore` 挡住，未进入跟踪；clone 内无凭据落盘。

---

## 6. 发现的问题与修正

### P1〔实现缺陷，已在 clone 内修补并验证；建议回灌上游〕Trae 早退退出码被 `finally` 覆盖，缺凭据时返回 1 而非契约规定的 3

- **现象**：干净 clone 无 `token.json`，`bash claim.sh` 修补前实测 **exit=1**、结论行为空；而 `AGENTS.md` §3 硬停点 E、§5 退出码表及 `trae/AGENTS.md` §6 均规定「凭据缺失 / 需重新登录」应 **exit=3**。
- **根因**：`trae/claim.py` 的 `main()` 在 `finally` 块末尾执行 `return exit_code`，而 `exit_code` 初值为 `EXIT_ERROR=1`；`try/except` 内部四条早退路径直接 `return EXIT_NEED_LOGIN` / `return EXIT_NETWORK`，其返回值被 `finally` 的 `return exit_code` 覆盖。最小复现（`/tmp/finally_repro.py`）同样得到 `exit=1`，确认是 Python `finally` 返回值覆盖语义，而非脚本入口吞码。
- **受影响的四条早退路径**（`trae/claim.py`）：
  1. 凭据文件不可读（`load_token` 异常）→ 应 3；
  2. token 过期且 RefreshToken 不可用 → 应 3；
  3. `RefreshInvalid`（refresh 失效）→ 应 3；
  4. 刷新阶段 `NetError` → 应 4。
- **修补方式（仅 clone 内 `trae/claim.py`，最小改动）**：每条早退路径在 `return` 前先写入 `exit_code` 与 `conclusion`，让 `finally` 返回正确码。diff 节选：

```diff
         except Exception as e:
             append_log(f"[{iso_now()}] ERROR 凭证文件不可读: {type(e).__name__}: {e}")
+            exit_code = EXIT_NEED_LOGIN
+            conclusion = "需要登录"
             return EXIT_NEED_LOGIN
```

（其余三处同理：refresh 不可用 / `RefreshInvalid` 写 `EXIT_NEED_LOGIN`；刷新 `NetError` 写 `EXIT_NETWORK`。）

- **验证**：
  - 修补后干净 clone 无凭据 → **exit=3**，`需要登录（exit=3，elapsed=0.01s）`，日志 `exit=3 ... conclusion=需要登录`；
  - 有效凭据回归（`TRAE_DIR=/home/user/trae-claim`）→ **exit=0**，`今日已领（credits=100）`，正常路径无回归；
  - 修补后 `python3 -m py_compile claim.py` 通过，bootstrap 第 7 节语法检查仍全绿。
- **上游状态（已回灌）**：走查当时主工作副本与 clone 修补前一致（同 HEAD `75f3561`）。**其后已把同样的修补回灌到上游主副本** `trae/claim.py`（4 条早退路径均先写 `exit_code` / `conclusion` 再返回），并在主副本上独立复验：空凭据目录 `TRAE_DIR=$(mktemp -d) bash claim.sh` → **exit=3**、结论「凭证缺失，需要登录」；`TRAE_DIR=/home/user/trae-claim` → **exit=0**、结论「今日已领（credits=100）」；`python3 -m py_compile claim.py` 通过。详见 §9。

### P2〔一致性核对通过，无需修改〕文档变量名 / 常量与脚本实现一致

详见 §2.3 表：`TRAE_DIR` / `QODER_SKILL_DIR` / `WB_SKILL_DIR`、`CLIENT_TYPE="10"`、`Cloud-IDE-JWT` 前缀、CLI 与运行时解析顺序全部与源码对得上，未发现路径写错、变量名虚构或拼写错误。

### P3〔轻微·文档建议〕根文档日志 grep 过滤词未覆盖 Trae 的 `***` 脱敏串

- 主 `AGENTS.md` §4 的 grep 原为 `grep -v 'redacted'`；Trae 日志脱敏串是 `***`（`trae/AGENTS.md` §5 对应命令过滤 `***`）。
- 实测两家日志均无令牌原文（`NO_TOKEN_IN_LOG` / `NO_TOKEN_IN_LOG_TRAE`），**不构成泄漏**。
- **已修正**：根文档 `AGENTS.md` §4 的过滤词已改为 `grep -viE 'redacted|\*\*\*'`，与 Trae 子文档对齐（见 §9）。

### P4〔轻微·工作树副作用，已被 gitignore 挡住〕`py_compile` 会在目录内留 `__pycache__`

- §2.3 及子文档的 `python3 -m py_compile <...>.py` 会在对应目录生成 `__pycache__/`；`bootstrap.sh` 专门编译到临时目录以规避此问题。
- 实测这些 `__pycache__/` 均被 `.gitignore:17` 忽略，不入库；`git status --porcelain` 不显示。

### P5〔轻微·需调用方自行适配〕默认 `REPO` 路径假设 clone 在 `$HOME` 下

- 主文档 §1 默认 `export REPO="$HOME/daily-ai-credits"`，并注明「clone 到哪就改哪」。若 Agent 克隆到其他目录（本次即在 `~/.doubao/agent_mode/workspace/` 下），必须同步改变量；文档已有提示，但默认值本身是一个需要调用方判断适配的点。

### P6〔前向引用〕README / llms.txt 指向的走查文档在 clone 内尚不存在

- `README.md:19` 与 `llms.txt:25` 引用 `docs/agent-walkthrough.md`；本次全新 clone 内该文件不存在（即本产出物）。链接在本文档随仓库提交后才生效，非命令缺陷。

### P7〔cosmetic，不影响运行〕两处文案 / 告警

- `workbuddy/README.md` 第 69、71 行两句退出码说明重复；
- `node wasm/decode.mjs` 运行时 stderr 输出 wasm-bindgen 弃用提示 `using deprecated parameters for initSync(); pass a single object instead`，不影响解码结果与退出码。

---

## 7. 仍未验证

1. **令牌过期自动刷新（无真实过期样本）**：本次两次 Trae 调用均 `refreshed=false`，未注入临近 / 已过期的 token 验证 `ExchangeToken` 静默续期与 ECDSA P-256 设备签名链路。既有凭据目录历史日志有一条 `refreshed=true`（2026-12-07 01:26:53，非本次走查产生），不能算作本次验证通过。
2. **Trae 首次凭据导出（硬停点 E）需本人操作**：干净机器上 Agent 无法自行生成 `token.json`；本次仅借本机既有凭据验证脚本可用性，未、也不应替用户导出凭据。换机 / 持久卷清空后的首次导出流程未演练。
3. **定时任务是否真按点触发**：脚本自身不创建 cron / systemd timer / launchd；本次未挂任何调度，未观察到到点自动运行。cron 行只在文档中给出，落地需平台能力或用户自行 `crontab -e`。
4. **首次「本次刚领到」CLAIMED 路径**：WorkBuddy、Qoder 本次均为 `ALREADY` / 今日已签（`claimable=0`、`claimed_benefit=1`），未观察到「本次刚领到」的成功受理返回与积分入账过程。
5. **退出码 3 / 4 / 5 的真实业务分支**：Qoder / WorkBuddy 授权失效并取证 `LOGIN_URL=`（硬停点 B / D）、网络失败 4 重试、HTTP 403 无资格 5，本次均未触发。
6. **WorkBuddy 客户端自愈安装分支**：本机持久副本 `~/.wb-runtime/WorkBuddy/workbuddy` 已存在，未进入 `sudo apt-get` / `dpkg -i` 下载安装 deb 的自愈路径。
7. **换机 / 清卷后的机器身份重建、CLI 升级后 wasm 重提取**：本次仅在本机现有 CLI（`qoderclicn-1.1.106`）上提取一次 wasm；未验证 CLI 大版本升级后锚点 / 导出表变化，也未验证无 `machine_id` 时的身份重建。

---

## 8. 结论

**「给一个 URL 就能被 Agent 接手部署」的能力基本成立**：clone、读 `AGENTS.md`、12 项环境自检、依赖探测、语法 / 编译校验、wasm 提取、幂等试跑、日志脱敏核查、敏感文件 gitignore 拦截均可全自动完成；在本机已有登录态前提下，**WorkBuddy、Qoder 端到端 exit=0**，**Trae 脚本在既有凭据下 exit=0**，干净机器缺凭据时按契约落到 exit=3 硬停点。

**必须由人工完成的环节**：三家首次登录 / 授权与凭据导出（硬停点 A–F：扫码、授权链接本人确认、Trae `token.json` 本人导出）、WorkBuddy 客户端自愈安装所需 sudo、以及在没有平台调度能力时由用户自行落地 cron。

**遗留缺陷已回灌上游**：§6-P1（Trae 早退退出码被 `finally` 覆盖）已在上游主副本修复并复验（见 §9），不再遗留。

---

## 9. 第二轮改造后的复核（License / 英文镜像 / 一致性校验）

> 本节记录第二轮（专业外观 + 英文镜像）改造后的**实跑**复核。所有数字均来自本轮实际执行，未实跑的项在 §9.7 单列。

### 9.1 本轮新增 / 变更

| 类型 | 文件 |
| --- | --- |
| 新增 | `LICENSE`（MIT，`Copyright (c) 2026 Ackermannn`）、`SECURITY.md`、`SECURITY.en.md` |
| 新增 | `README.en.md`、`AGENTS.en.md`、`workbuddy/{README,AGENTS}.en.md`、`trae/{README,AGENTS}.en.md`、`qoder/{README,AGENTS}.en.md` |
| 新增 | `scripts/check_i18n.py`（中英一致性校验脚本） |
| 变更 | `README.md`（徽章 + Disclaimer + License + Security 段）、三个子目录 `README.md`（徽章）、四个 `AGENTS.md`（语言切换行）、`llms.txt`（中英双语入口） |
| 修复 | `trae/claim.py`（P1 回灌：早退前写 `exit_code`/`conclusion`）、根 `AGENTS.md` §4 grep 过滤 `***`（P3） |

### 9.2 中英一致性校验（`scripts/check_i18n.py`）

命令与真实输出摘要：

```bash
$ python3 scripts/check_i18n.py
[ OK ] README.md  <->  README.en.md  (fences=10, headings={1: 4, 2: 8, 3: 3}, table_rows=12)
[ OK ] AGENTS.md  <->  AGENTS.en.md  (fences=18, headings={1: 13, 2: 10, 3: 3}, table_rows=44)
[ OK ] SECURITY.md  <->  SECURITY.en.md  (fences=2, headings={1: 1, 2: 5}, table_rows=0)
[ OK ] workbuddy/README.md  <->  workbuddy/README.en.md  (fences=10, headings={1: 2, 2: 7}, table_rows=23)
[ OK ] workbuddy/AGENTS.md  <->  workbuddy/AGENTS.en.md  (fences=8, headings={1: 7, 2: 8}, table_rows=41)
[ OK ] trae/README.md  <->  trae/README.en.md  (fences=8, headings={1: 1, 2: 7}, table_rows=10)
[ OK ] trae/AGENTS.md  <->  trae/AGENTS.en.md  (fences=8, headings={1: 8, 2: 8}, table_rows=23)
[ OK ] qoder/README.md  <->  qoder/README.en.md  (fences=12, headings={1: 1, 2: 8}, table_rows=22)
[ OK ] qoder/AGENTS.md  <->  qoder/AGENTS.en.md  (fences=22, headings={1: 1, 2: 7, 3: 10}, table_rows=15)

汇总 / summary: checked=9  fail=0  missing=0
RESULT: PASS
```

校验内容：**代码块逐字符一致**（9 对全部通过，命令 / 路径 / 环境变量 / 接口路径 / 退出码数字未译）、**各级标题数量一致**、**表格行数一致**、英文版有语言切换行。正文文字差异不参与比较（属翻译自由度）。

### 9.3 P1 回灌后的复验（上游主副本）

```bash
$ TRAE_DIR=$(mktemp -d) bash claim.sh ; echo "EXIT=$?"
凭证缺失，需要登录（exit=3，elapsed=0.00s）
EXIT=3
$ TRAE_DIR=/home/user/trae-claim bash claim.sh ; echo "EXIT=$?"
今日已领（credits=100）（exit=0，elapsed=0.16s）
EXIT=0
```

结论：缺凭据正确落到 **exit=3**（Hard Stop E），有效凭据仍 **exit=0**，无回归；`python3 -m py_compile claim.py` 通过。

### 9.4 bootstrap.sh 幂等复核

```bash
$ bash bootstrap.sh > a.txt 2>&1 ; echo $?     # 1
$ bash bootstrap.sh > b.txt 2>&1 ; echo $?     # 1
$ diff a.txt b.txt && echo BOOTSTRAP_IDENTICAL
BOOTSTRAP_IDENTICAL
== SUMMARY ==
  OK=23  WARN=0  FIX=1
```

两次输出逐字节一致、退出码一致。唯一 `FIX` 是 Trae 凭据缺失（仓库不含凭据，属预期）；`WARN=0` 是因为本机已提取过 `qoder_auth.wasm`——在干净 clone 首跑时该项为 `WARN`（见 §3）。

### 9.5 敏感文件复核

```bash
$ git ls-files | wc -l
35
$ git ls-files | grep -Ei 'token\.json|state\.json|\.log$|\.wasm$|\.pyc$|__pycache__|accounts/|\.lock$'
CLEAN
$ find . -path ./.git -prune -o \( -name 'token.json' -o -name 'state.json' -o -name '*.log' -o -name '*.pyc' -o -name '__pycache__' -o -name '*.lock' \) -print
（无输出）
```

`qoder/wasm/qoder_auth.wasm` 虽已在本机生成，仍被 `.gitignore` 挡住、不在 35 个跟踪文件中。

### 9.6 跟踪文件总数

`git ls-files | wc -l` = **35**（较上一轮 `75f3561` 的 22 个净增 13：非英文新增 4 个——`LICENSE`、`SECURITY.md`、`scripts/check_i18n.py`、`docs/agent-walkthrough.md`；英文新增 9 个——`.en.md` 镜像；`SECURITY.en.md` 已计入后者，不重复计数）。

### 9.7 本轮仍未验证

1. **徽章渲染**：shields.io 图片仅核对了 Markdown 语法与 URL 字符串，**未联网确认 CDN 实际返回图片**（沙箱内不便逐张拉取）。
2. **英文版在真实国际环境的部署**：本轮的英文文档只做了结构/代码一致性与通读抽查，**未在非中文环境、非本机路径下按 `AGENTS.en.md` 实跑**。
3. **跨文档链接可达性**：`README.en.md` ↔ `README.md`、`AGENTS.en.md` ↔ `AGENTS.md` 的切换链接只核对了写法，未在 GitHub 页面实际点击验证。
4. 上一轮 §7 的 7 项仍未验证（令牌过期自动刷新、Trae 首次凭据导出、定时任务到点触发、首次 CLAIMED 路径、退出码 3/4/5 真实业务分支、WorkBuddy sudo 自愈、换机身份重建），本轮未新增证据。
