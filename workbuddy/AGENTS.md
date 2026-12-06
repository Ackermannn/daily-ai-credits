# AGENTS.md — WorkBuddy 每日签到（单家部署指令）

[中文](AGENTS.md) · [English](AGENTS.en.md)

> **任务定义**：读完本文件，把本机的 WorkBuddy 每日签到脚本部署到当前这台机器，并挂好定时任务；只能由账号本人完成的登录授权，按「§4 硬停点」把控制权交回用户。
>
> 本文件只覆盖 WorkBuddy 一家。跨家总纲（统一退出码口径、排查总表、回报格式）在上级目录 `../AGENTS.md`；用户只想装这一家时，照本文件执行即可。

---

## 1. 前置依赖检测

先定位本目录（路径用变量，不要写死 `/home/user`）：

```bash
export WB_BASE="$HOME/daily-ai-credits/workbuddy"   # 按实际 clone 位置改
cd "$WB_BASE"
```

逐条执行下表，每项给「检测命令 + 通过标准 + 缺失怎么办」：

| # | 检查项 | 检测命令 | 通过标准 | 缺失怎么办 |
| --- | --- | --- | --- | --- |
| 1 | 操作系统 / 架构 | `uname -s && uname -m` | 输出 `Linux` 与 `x86_64` | 非 Linux x64：WorkBuddy 不支持，停止部署并在回报里说明 |
| 2 | python3 | `python3 --version` | 版本 ≥ 3.8 | 让用户先安装 Python 3，再重试 |
| 3 | 客户端可执行文件 | `if [ -x /opt/WorkBuddy/workbuddy ] || [ -x "$HOME/.wb-runtime/WorkBuddy/workbuddy" ]; then echo CLIENT_OK; else echo CLIENT_MISSING; fi` | 输出 `CLIENT_OK` | 两处都缺时，`claim.sh` 会在试跑阶段走自愈安装（需 sudo + 网络）；自愈失败 → 硬停点 C |
| 4 | 登录态凭据文件 | `test -f "$HOME/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info" && echo AUTH_OK || echo AUTH_MISSING` | 输出 `AUTH_OK` | 脚本只判断存在性、不读取内容；文件缺失 → 硬停点 D，需用户本人在客户端登录一次 |
| 5 | Xvfb / xdotool | `command -v Xvfb; command -v xdotool` | 两行都输出可执行文件路径 | 只影响「取证登录链接」分支；缺失可先不装，需要时 `sudo apt-get install -y xvfb xdotool` |

> 客户端运行时解析顺序（脚本真实实现）：显式 `WB_EXE`（可执行）→ `/opt/WorkBuddy/workbuddy` → `$HOME/.wb-runtime/WorkBuddy/workbuddy` → 都缺才进自愈安装分支。

---

## 2. 可配置环境变量（不设置即用默认值）

| 变量 | 作用 | 默认值 |
| --- | --- | --- |
| `WB_EXE` | 客户端可执行文件；显式设置且可执行时优先级最高 | 未设置则回落 `WB_OPT_EXE` |
| `WB_AUTH` | 登录凭据文件路径（脚本只判断存在性，不读取内容） | `$HOME/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info` |
| `WB_SKILL_DIR` | 脚本目录，其下 `scripts/signin.py` 为签到主脚本 | 脚本自身所在目录 |
| `WB_LOG` | 持久化日志文件 | `$HOME/workbuddy-claim.log` |
| `WB_XVFB_DISPLAY` | 取证用 X display | `:99` |
| `WB_CLIENT_LOG` | 客户端后台拉起时的 stdout 日志 | `$HOME/.local/share/workbuddy/claim-client.log` |
| `WB_FETCH_TIMEOUT` | 取证登录链接全过程总超时（秒） | `90` |
| `STALE_OBSERVE` | 沿用已在运行旧客户端时的短观察窗（秒） | `15` |
| `WB_OPT_EXE` | `/opt` 安装的可执行文件路径（测试 / 自定义覆盖用） | `/opt/WorkBuddy/workbuddy` |
| `WB_PERSIST_EXE` | 持久副本可执行文件路径（容器内无 `/opt` 时兜底） | `$HOME/.wb-runtime/WorkBuddy/workbuddy` |
| `WB_PERSIST_LIB` | 持久副本兜底库目录（附加 `LD_LIBRARY_PATH`） | `$HOME/.wb-runtime/lib` |
| `WB_DEB_INDEX_URL` | 客户端 deb 目录索引（自愈安装分支解析最新版本） | `https://download.codebuddy.cn/workbuddy/saas/linux-x64-deb/` |
| `WB_INSTALL_DRY_RUN` | 置为 `1` 时安装分支只记日志，不下载 deb、不执行 `apt/dpkg`（干跑验收用） | `0` |
| `PY` | Python 解释器 | `python3` |

---

## 3. 部署步骤（命令可直接复制）

```bash
# 1) 进入本目录（变量按实际 clone 位置改，不写死 /home/user）
export WB_BASE="$HOME/daily-ai-credits/workbuddy"
cd "$WB_BASE"

# 2) 补依赖：python3 必须有；Xvfb/xdotool 按需补（仅取证登录链接需要）
command -v python3 >/dev/null 2>&1 || { echo "需先安装 Python 3"; exit 1; }
command -v Xvfb >/dev/null 2>&1 || sudo apt-get install -y xvfb
command -v xdotool >/dev/null 2>&1 || sudo apt-get install -y xdotool

# 3) 语法自检（不联网、不写凭据）
bash -n claim.sh && python3 -m py_compile scripts/signin.py && echo "SYNTAX_OK"

# 4) 首次试跑（幂等；客户端缺失时可能触发自愈安装，需要 sudo）
bash claim.sh
echo "exit=$?"
```

- 凭据默认 `$HOME/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info`，脚本只判断存在性，不读取内容。
- 日志默认 `$HOME/workbuddy-claim.log`，可用 `WB_LOG` 覆盖。
- Electron 客户端启动参数已由脚本带上 `--no-sandbox --disable-gpu`，不要手工改成裸启动。

---

## 4. 硬停点：必须把控制权交回人类

| 编号 | 触发场景 | 你要做的 | 你绝不能做 |
| --- | --- | --- | --- |
| C | 客户端可执行文件两处都不存在，且自愈安装失败（sudo 无权限 / 网络不通 / deb 源不可达） | 报告缺什么（sudo？网络？deb 源？），请用户决定是否安装 | 不要 `sudo` 静默安装来源不明的包；不要手工往 `/opt` 塞文件 |
| D | 凭据文件缺失，或退出码 3（AUTH / 401 / 登录态失效） | 若 stdout 有 `LOGIN_URL=<url>`：把该行**原样**交给用户，让其在自己设备上打开完成授权；提醒链接一次性、勿分享。若 `LOGIN_URL=` 为空：请用户打开客户端手动点 Sign in 扫码登录 | 不伪造设备指纹 / `machine_id` / `machineToken`；不代过验证码、不代点授权；不使用他人凭据；不索要账号密码；不把登录链接写进仓库、日志或截图 |

**通用红线**：不伪造设备签名；不把任何令牌、cookie、授权链接写入仓库、日志或回报给第三方。

---

## 5. 验收标准（必须真跑，不能只看代码）

```bash
# 1) 连跑两次；第二次必须是「今日已签」类结论且退出码 0
bash claim.sh; echo "first=$?"
bash claim.sh; echo "second=$?"     # second=0，结论为 领到积分 / 今日已签 / 无可领

# 2) 日志里查不到令牌原文（只应看到 [REDACTED] 或字段名）
grep -nE 'eyJ[A-Za-z0-9_-]{20,}|[A-Za-z0-9_-]{40,}\.[A-Za-z0-9_-]{20,}\.' \
  "${WB_LOG:-$HOME/workbuddy-claim.log}" 2>/dev/null \
  | grep -vi 'redacted' || echo "NO_TOKEN_IN_LOG"
```

> 没有真实过期样本时，「令牌过期自动续期」一项标注「未验证」，不要谎称通过。

---

## 6. 退出码表与处理策略

| 退出码 | 含义 | 处理策略 |
| --- | --- | --- |
| `0` | 已领 / 本轮已领 / 无可领（CLAIMED、ALREADY，成功或幂等成功） | 成功，不重试 |
| `1` | 异常 / 未分类（UNKNOWN：运行时不可用、解析失败、未识别返回） | 查日志定位；不要盲目重试 |
| `3` | 需重新授权（AUTH：登录态失效、401、凭据缺失） | **停下找人**，走硬停点 D；不要自动重试 |
| `4` | 网络失败 / 限流（NETWORK：断连、超时、429、5xx） | **可重试**，间隔 ≥ 10 分钟；429 时不要并发 |
| `5` | 无资格（NO_QUALIFY：HTTP 403 / FORBIDDEN，账号权限或活动条件不满足） | **不要重试**，属明确不可领 |

口诀：**3 停下找人、4 可重试、5 别重试**。

---

## 7. 定时任务

建议每天 **00:05**（UTC+8，错开整点高峰）跑一次。cron 行（把 `/ABS/PATH/TO` 换成实际绝对路径）：

```cron
5 0 * * * /bin/bash /ABS/PATH/TO/daily-ai-credits/workbuddy/claim.sh >>/dev/null 2>&1
```

- **脚本自身不会创建任何定时任务**，这是设计如此。
- 所在平台有原生定时任务能力（schedule / cron 工具）→ 用平台能力挂，并在回报里写明「已挂 + 任务 ID」。
- 平台没有这个能力 → **把上面 cron 行交给用户自己装**，明确说「我没有权限/能力替你装，请执行 `crontab -e` 粘贴」；**不要谎称已挂**。
- 如需注入变量，可在 cron 行前加，例如 `WB_EXE=/opt/WorkBuddy/workbuddy /bin/bash ...`。

---

## 8. 本家专属排查条目

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| `/opt/WorkBuddy` 不存在（容器 / docker 场景常见） | 容器里没有宿主的 `/opt` | 让脚本回落 `$HOME/.wb-runtime/WorkBuddy/workbuddy`，或走自愈安装；不要手工造 `/opt` |
| Electron 报 sandbox / SUID 错误 | 容器内无 user namespace | 脚本已带 `--no-sandbox --disable-gpu`；若仍失败，检查 `WB_EXE` 是否被覆盖成裸启动 |
| `net::ERR_FAILED` / TLS 握手失败 | 公司代理或 TLS 中间人（MITM） | 让用户确认代理 / 证书；不要加 `--insecure` 跳过校验 |
| 退出码 3 且 `LOGIN_URL=` 为空 | 取证失败（无 Xvfb / 超时 / 主窗口未定位） | 装 `Xvfb` + `xdotool` 后重试，或直接让用户在客户端手动登录 |
