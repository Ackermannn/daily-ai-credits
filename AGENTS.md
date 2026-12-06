# AGENTS.md — 给 AI Agent 的部署指令

[中文](AGENTS.md) · [English](AGENTS.en.md)

> **任务定义**：读完本文件后，请按下面步骤，把本仓库的 WorkBuddy / Trae CN / Qoder CN 三家「每日自动领 AI 额度」脚本部署到**当前这台机器**，并挂好定时任务；遇到只能由人类本人完成的登录授权，按「硬停点」把控制权交回用户。
>
> 你可以执行命令、读写文件、安装依赖。**但登录授权类的动作必须交回人类本人**——不要索要或代填账号密码、不要代替用户过验证码、不要伪造设备指纹、不要使用他人凭据。

---

## 0. 你的交付物

按顺序完成：**环境自检 → 逐家部署 → 试跑验收 → 挂定时任务 → 按「完成后的回报格式」汇报**。

任何一步落到「§3 硬停点」，立刻停下，把控制权交回用户，并明确说清「卡在哪、需要用户做什么、做完后让用户回你一句什么」。

> 本仓库三家相互独立，用户可以只装其中一家。若用户只要一家，只做对应小节即可。

---

## 1. 前置环境自检

先定三个路径变量（**不要硬编码 `/home/user`**，用当前用户实际路径）：

```bash
# 你 clone 到哪就改哪；下面以 $HOME 下为例
export REPO="$HOME/daily-ai-credits"
export WB_BASE="$REPO/workbuddy"
export TRAE_BASE="$REPO/trae"
export QODER_BASE="$REPO/qoder"
```

> 上面是本文件内的临时简写。脚本真实读取的变量名是：Trae `TRAE_DIR`、Qoder `QODER_SKILL_DIR`、WorkBuddy `WB_SKILL_DIR`——它们**默认就是脚本自身所在目录**，所以按仓库标准布局部署时无需设置；只有把凭据/日志搬到别处才需要覆盖（下文已给出写法）。

逐条执行，缺什么按「缺失时处理」列处理：

| # | 检查项 | 检测命令 | 通过标准 | 缺失时处理 |
| --- | --- | --- | --- | --- |
| 1 | 操作系统 | `uname -s && uname -m` | Linux（WorkBuddy 仅支持 Linux x64）；macOS 只能装 Trae / Qoder | 非 Linux：跳过 WorkBuddy，并在回报里说明 |
| 2 | python3 | `python3 --version` | ≥ 3.8（实测 3.12.11） | 让用户装 Python 3 后重试 |
| 3 | node | `node --version` | 存在（Qoder 解码器用 ESM，建议 ≥ 18；实测 v22.23.4） | Qoder 不可部署；提示用户装 Node 22 |
| 4 | cryptography | `python3 -c 'import cryptography; print(cryptography.__version__)'` | 能 import（实测 50.0.2） | Trae 的 RefreshToken 静默续期需要；执行 §2.2 的安装命令 |
| 5 | requests（可选） | `python3 -c 'import requests'` | 有则更快，无也没关系 | 可跳过，Trae 会退回 urllib |
| 6 | Qoder CLI | `command -v qoderclicn \|\| ls ~/.qoder-cn/bin/qoderclicn/qoderclicn-*` | 输出一个可执行文件路径 | **硬停点 A**：需用户自行安装 Qoder CLI |
| 7 | Qoder 登录态 | `test -f ~/.qoder-cn/.auth/user && echo yes` | 输出 yes | **硬停点 B**：需用户本人登录 |
| 8 | WorkBuddy 客户端 | `test -x /opt/WorkBuddy/workbuddy \|\| ls ~/.wb-runtime/WorkBuddy/workbuddy 2>/dev/null` | 至少一处存在 | 脚本会自动尝试自愈安装（需 sudo + 网络）；先按 §2.1 直接跑，失败再**硬停点 C** |
| 9 | WorkBuddy 登录态 | `test -f ~/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info && echo yes` | 输出 yes | **硬停点 D**：需用户本人登录客户端 |
| 10 | Xvfb / xdotool | `command -v Xvfb; command -v xdotool` | 两行都有路径 | 只影响「取证登录链接」分支；缺则仅影响退出码 3 场景的排障，可先不装 |
| 11 | Trae 凭据 | `test -f "$TRAE_BASE/token.json" && echo yes` | 输出 yes | **硬停点 E**：需用户本人导出 token.json |
| 12 | git | `git --version` | 有输出 | 让用户装 git |

> 也可以直接跑仓库自带的 `bash "$REPO/bootstrap.sh"`——它把上面检测串起来、尝试补装 Python 依赖并打印下一步。它**不会**写任何凭据、不改系统配置。

---

## 2. 三家部署（命令可直接复制执行）

### 2.1 WorkBuddy（每日签到领积分）

依赖：Linux x64 + python3；取证登录链接需要 Xvfb / xdotool；自愈安装需要 sudo。

```bash
cd "$WB_BASE"

# 1) 语法自检（不联网、不写凭据）
bash -n claim.sh && python3 -m py_compile scripts/signin.py && echo "SYNTAX_OK"

# 2) 试跑（幂等；首次可能触发客户端自愈安装，需 sudo）
bash claim.sh
echo "exit=$?"
```

- 凭据位置：`~/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info`（脚本**只判断存在性，不读取内容**）。
- 日志：默认 `$HOME/workbuddy-claim.log`，可用 `WB_LOG` 覆盖。
- 若机器没有 `/opt/WorkBuddy`（容器里很常见），脚本会自动回落到 `~/.wb-runtime/WorkBuddy/workbuddy`，再不行走自愈安装分支。**不要**手动往 `/opt` 塞文件。
- Electron 客户端启动参数已由脚本处理（`--no-sandbox --disable-gpu`），你不需要改。

### 2.2 Trae CN（每日签到领 Credits）

依赖：python3；`cryptography`（续期/签名用）。

```bash
cd "$TRAE_BASE"

# 1) 依赖（幂等：已装则跳过）
python3 -c 'import cryptography' 2>/dev/null || python3 -m pip install --user cryptography

# 2) 凭据：必须由用户本人导出，生成 token.json 后收紧权限
#    若 §1 第 11 项为 no，停在这里走硬停点 E，不要自己造 token.json
test -f token.json && chmod 0600 token.json && echo "CREDS_OK"

# 3) 语法自检
bash -n claim.sh && python3 -m py_compile claim.py && echo "SYNTAX_OK"

# 4) 试跑
bash claim.sh
echo "exit=$?"
```

- 凭据/状态/日志都在 `$TRAE_DIR`（默认脚本目录）：`token.json`（**含真实令牌，0600，绝不入库/外发**）、`state.json`、`logs/`。
- 如需把凭据放到别处：`TRAE_DIR=/abs/path bash claim.sh`。

### 2.3 Qoder CN（每日活动 Credits）

依赖：python3（仅标准库）+ Node 22 + Qoder CLI 已登录。

> **顺序很重要**：`qoder_auth.wasm` 是第三方二进制、**不随仓库分发**，必须先从本机 CLI 里提取，否则解码器不可用。

```bash
cd "$QODER_BASE"

# 1) 提取 wasm（必须先跑；退出码 0=成功，1=没找到，2=CLI 缺失）
python3 extract-wasm.py
echo "extract_exit=$?"
ls -l wasm/qoder_auth.wasm

# 2) 语法自检
bash -n qoder-claim.sh && python3 -m py_compile qoder_claim.py auth_decode.py extract-wasm.py && echo "SYNTAX_OK"
node --check wasm/decode.mjs && node --check wasm/glue.mjs && echo "NODE_OK"

# 3) 可选：验证能解出本地登录态（只输出脱敏摘要，不含令牌）
node wasm/decode.mjs

# 4) 试跑
bash qoder-claim.sh
echo "exit=$?"
```

- 提取脚本按本机 CLI 路径自动解析：`QODER_CLI` > `~/.local/bin/qoderclicn` > `~/.qoder-cn/bin/qoderclicn/qoderclicn-*`；CLI 升级后重跑第 1 步即可。
- 凭据由 CLI 自己维护（`~/.qoder-cn/.auth/user`，0600 由 CLI 保证）；脚本不落盘任何明文令牌。
- 日志：默认 `$HOME/qoder-cn-claim.log`，可用 `QODER_LOG` 覆盖。

---

## 3. 硬停点：必须把控制权交回人类

以下情况**只能由账号本人完成**。停下、说明、等用户回复；禁止绕过。

| 编号 | 触发场景 | 你要做的 | 你绝不能做 |
| --- | --- | --- | --- |
| A | 本机没有 Qoder CN CLI | 告诉用户「需要先安装 Qoder CN CLI 并登录」，给出官方下载方式，等用户装完 | 不要随便下载第三方来源的 `qoderclicn` 二进制 |
| B | Qoder 未登录 / 退出码 3 且 stdout 有 `LOGIN_URL=` | 把 `LOGIN_URL=` 那一行**原样**给用户，让其在自己设备上打开完成授权；提醒链接一次性、勿分享 | 不要代替用户点「授权」；不要把该链接写进日志/提交/截图 |
| C | WorkBuddy 客户端不存在且自愈安装失败 | 报告缺什么（sudo？网络？deb 源？），请用户决定是否安装 | 不要 `sudo` 静默安装来源不明的包 |
| D | WorkBuddy 未登录 / 退出码 3 | 把 stdout 的 `LOGIN_URL=` 交给用户；或请用户打开客户端扫码登录 | 不要伪造设备指纹、不要代过验证码 |
| E | Trae 无 `token.json` / 退出码 3 | 请用户**本人在已登录的 Trae 环境**里导出凭据，生成 `token.json` 放入 `$TRAE_BASE`，并 `chmod 0600` | 不要索要用户的账号密码；不要使用他人的 token.json |
| F | 任何脚本要求短信/邮箱验证码 | 明确告诉用户「这一步需要你本人操作」 | 不要代替用户输入验证码 |

**通用红线**：不伪造 `machine_id` / `machineToken` / 设备签名；不把任何令牌、cookie、授权链接写入仓库、日志、或回报给第三方。

---

## 4. 验收标准（必须真跑，不能只看代码）

对每家已部署的工具，逐条确认：

1. **连续跑两次**：第二次必须是「今日已领」类结论且**退出码 0**。
   ```bash
   bash <入口> ; echo "first=$?"
   bash <入口> ; echo "second=$?"     # 第二次应为 0，且结论是「已领 / 本轮已领 / 无可领」
   ```
2. **令牌过期能自动刷新**：若某家退出码为 3，说明续期失败（不是正常路径）；正常情况下面向过期的 `expiresAt` 应能静默续期并仍返回 0。**没有真实过期样本时，此项标注「未验证」，不要谎称通过。**
3. **日志里查不到令牌原文**：
   ```bash
   grep -nE 'eyJ[A-Za-z0-9_-]{20,}|[A-Za-z0-9_-]{40,}\.[A-Za-z0-9_-]{20,}\.' \
     "$HOME/workbuddy-claim.log" "$HOME/qoder-cn-claim.log" "$TRAE_BASE"/logs/*.log 2>/dev/null \
     | grep -viE 'redacted|\*\*\*' || echo "NO_TOKEN_IN_LOG"
   ```
   只应看到 `<redacted>` / `***` 之类的脱敏占位或字段名，不应出现完整 JWT。

---

## 5. 退出码表与处理策略

三家统一：

| 退出码 | 含义 | 你的处理 |
| --- | --- | --- |
| `0` | 已领 / 本轮已领 / 无可领（成功或幂等成功） | 成功，不重试 |
| `1` | 异常 / 未分类（运行时不可用、解析失败、未识别返回） | 查日志定位；不要盲目重试 |
| `3` | 需重新授权（令牌失效、401 续期失败、凭据缺失） | **停下找人**，走 §3 硬停点；不要自动重试 |
| `4` | 网络失败 / 限流（超时、断连、429、5xx） | **可重试**（间隔 ≥ 10 分钟）；429 时不要并发 |
| `5` | 无资格（活动未开放 / 403 资格拒绝） | **不要重试**，属明确不可领 |

> 记住口诀：**3 停下找人、4 可重试、5 别重试**。

---

## 6. 挂定时任务

建议时间（UTC+8，已错开高峰并覆盖刷新窗口）：

| 工具 | 主跑 | 兜底 |
| --- | --- | --- |
| WorkBuddy | 00:05 | — |
| Trae CN | 09:05 | — |
| Qoder CN | 10:10 | 10:40、11:10 |

**安装方式取决于平台能力，别谎称已挂：**

- 有原生定时任务能力（如某些 Agent 平台的 schedule / cron 工具）→ 用平台能力挂，并在回报里写明「已挂 + 任务 ID」。
- 没有 → **把下面 cron 行交给用户自己装**，明确说「我没有权限/能力替你装，请执行 `crontab -e` 粘贴」：
  ```cron
  5 0 * * *   /bin/bash REPO/workbuddy/claim.sh   >>/dev/null 2>&1
  5 9 * * *   /bin/bash REPO/trae/claim.sh        >> REPO/trae/logs/cron.log 2>&1
  10 10 * * * cd REPO/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
  40 10 * * * cd REPO/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
  10 11 * * * cd REPO/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
  ```
  把 `REPO` 换成实际绝对路径。
- 有 systemd（Linux）→ 也可给 `~/.config/systemd/user/*.service` + `*.timer`，`systemctl --user enable --now`。
- macOS → `launchd` plist（`~/Library/LaunchAgents/`）。

**脚本自身不会创建任何定时任务**，这是设计如此。

---

## 7. 失败排查速查表

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| WorkBuddy：`/opt/WorkBuddy` 不存在（容器/docker） | 容器里没有宿主的 `/opt` | 让脚本回落 `~/.wb-runtime/...`，或让它走自愈安装；不要手工造 `/opt` |
| WorkBuddy：Electron 报 sandbox / SUID 错误 | 容器内无 user namespace | 脚本已带 `--no-sandbox --disable-gpu`；若仍失败，检查是否被 `WB_EXE` 覆盖成裸启动 |
| 任何一家：`net::ERR_FAILED` / TLS 握手失败 | 公司代理或 TLS 中间人（MITM） | 让用户确认代理/证书；不要 `--insecure` 跳过校验 |
| Qoder：接口 200 但活动列表为空 | `Cosy-ClientType` 不是 `10` | 该头**必须是 `10`**（桌面端）；`13` 是 CLI 取值，会被服务端过滤成空 |
| Trae：401 / 认证失败 | 用了 `Bearer` 而非 `Cloud-IDE-JWT` | Trae 的 Authorization 头**必须是 `Cloud-IDE-JWT <token>`**，脚本已正确实现，不要改成 Bearer |
| 退出码 3 且无 `LOGIN_URL=` | 取证失败（无 Xvfb / 超时） | 装 `Xvfb`+`xdotool` 后重试，或直接让用户手动登录 |
| `python3 -m pip install` 报 externally-managed | Debian/Ubuntu 新策略 | 用 `--user` 仍失败则加 `--break-system-packages`，或改用 venv |

---

## 8. 完成后的回报格式

给用户一行一家，**不要贴令牌/链接**：

```
WorkBuddy  : 已部署 | 需授权（原因） | 失败（原因）
Trae CN    : 已部署 | 需授权（原因） | 失败（原因）
Qoder CN   : 已部署 | 需授权（原因） | 失败（原因）
定时任务    : 已挂（方式/ID） | 未挂（已给用户 cron 行）
未验证项    : 令牌过期自动刷新（无过期样本）等
```

---

## 附：仓库结构

```
daily-ai-credits/
├── AGENTS.md          # 本文件
├── README.md          # 人类入口
├── bootstrap.sh       # 环境自检 + 依赖补装 + 下一步提示
├── llms.txt           # 给支持 llms.txt 的客户端的清单
├── workbuddy/         # claim.sh + scripts/signin.py + AGENTS.md
├── trae/              # claim.sh + claim.py + AGENTS.md
└── qoder/             # qoder-claim.sh + qoder_claim.py + auth_decode.py + extract-wasm.py + wasm/ + AGENTS.md
```
