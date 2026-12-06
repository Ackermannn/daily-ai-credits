# AGENTS.md — Trae CN 每日签到领 Credits（单家部署指令）

[中文](AGENTS.md) · [English](AGENTS.en.md)

> **任务定义**：读完本文件，把本机的 Trae CN 每日签到脚本部署到当前这台机器，并挂好定时任务；只能由账号本人完成的凭据导出，按「§4 硬停点 E」把控制权交回用户。
>
> 本文件只覆盖 Trae CN 一家。跨家总纲（统一退出码口径、排查总表、回报格式）在上级目录 `../AGENTS.md`；用户只想装这一家时，照本文件执行即可。

---

## 1. 前置依赖检测

先定位本目录（路径用变量，不要写死 `/home/user`）：

```bash
export TRAE_DIR="$HOME/daily-ai-credits/trae"   # 凭据 / 状态 / 日志都从这里派生
cd "$TRAE_DIR"
```

逐条执行下表，每项给「检测命令 + 通过标准 + 缺失怎么办」：

| # | 检查项 | 检测命令 | 通过标准 | 缺失怎么办 |
| --- | --- | --- | --- | --- |
| 1 | python3 | `python3 --version` | 版本 ≥ 3.8 | 让用户先安装 Python 3，再重试 |
| 2 | cryptography | `python3 -c 'import cryptography; print(cryptography.__version__)'` | 能 import 并打印版本号 | RefreshToken 静默续期 / ECDSA P-256 设备签名需要；执行 §3 的安装命令 |
| 3 | 凭据 token.json | `test -f "$TRAE_DIR/token.json" && stat -c '%a %n' "$TRAE_DIR/token.json"` | 文件存在，权限位为 `600` | 缺失 / 不可读 / 权限不对 → 硬停点 E，需用户本人在已登录的 Trae 环境导出 |

> `requests` 为可选依赖：装了优先使用，没装脚本自动退回标准库 `urllib`，不阻塞部署。

---

## 2. 路径与环境变量

| 变量 | 作用 | 默认值 |
| --- | --- | --- |
| `TRAE_DIR` | 凭证 / 状态 / 日志所在根目录；`token.json`、`state.json`、`logs/` 均从该目录派生 | 脚本所在目录 |

- `token.json`：真实凭据（Token / RefreshToken / 设备信息 / 设备密钥对），**0600，绝不入库、绝不外发**。
- `state.json`：非敏感运行状态（上次结果、设备 id、令牌长度等，不存令牌原文）。
- `logs/claim-YYYY-MM-DD.log`：按天一个日志文件，每天一行结论，ERROR 细节追加到同一天日志。
- 其余参数（`APP_VERSION`、`REQ_TIMEOUT`、`MAX_RETRY`、`CLOCK_SKEW` 等）是 `claim.py` 顶部常量，需调整时直接改源码。

---

## 3. 部署步骤（命令可直接复制）

```bash
# 1) 进入本目录（变量按实际 clone 位置改，不写死 /home/user）
export TRAE_DIR="$HOME/daily-ai-credits/trae"
cd "$TRAE_DIR"

# 2) 依赖（幂等：已装则跳过）
python3 -c 'import cryptography' 2>/dev/null || python3 -m pip install --user cryptography

# 3) 凭据权限收紧（文件缺失则走硬停点 E，不要自己造 token.json）
test -f token.json && chmod 0600 token.json && echo "CREDS_OK"

# 4) 语法自检（不联网、不写凭据）
bash -n claim.sh && python3 -m py_compile claim.py && echo "SYNTAX_OK"

# 5) 首次试跑
bash claim.sh
echo "exit=$?"
```

- 如需把凭据放到脚本目录之外：`TRAE_DIR=/abs/path bash claim.sh`，并保证该目录下 `token.json` 为 0600。
- `claim.sh` 是便捷入口，按自身目录定位 `claim.py`，等价于 `python3 claim.py`。

---

## 4. 硬停点 E：必须把控制权交回人类

| 编号 | 触发场景 | 你要做的 | 你绝不能做 |
| --- | --- | --- | --- |
| E | 无 `token.json` / 文件不可读，或退出码 3（Token 与 RefreshToken 都不可用、refresh 失效） | 请用户**本人在已登录的 Trae 环境**里导出凭据，生成 `token.json` 放入 `$TRAE_DIR`，并 `chmod 0600 token.json`；完成后让用户回你一句「已放好」再试跑 | 不索要用户的账号密码；不使用他人的 `token.json`；不伪造设备指纹 / 设备签名；不代过验证码；不把 `token.json` 提交 Git 或外发 |

**通用红线**：不伪造 `MachineID` / `DeviceID` / 设备密钥对；不把任何令牌、cookie、授权链接写入仓库、日志或回报给第三方。

---

## 5. 验收标准（必须真跑，不能只看代码）

```bash
# 1) 连跑两次；第二次必须是「今日已领」类结论且退出码 0
bash claim.sh; echo "first=$?"
bash claim.sh; echo "second=$?"     # second=0，结论为 今日已领 / 刚领到

# 2) 日志里查不到令牌原文（只应看到 *** 或字段名）
grep -nE 'eyJ[A-Za-z0-9_-]{20,}|[A-Za-z0-9_-]{40,}\.[A-Za-z0-9_-]{20,}\.' \
  "$TRAE_DIR"/logs/*.log 2>/dev/null | grep -v '\*\*\*' || echo "NO_TOKEN_IN_LOG"
```

> 没有真实过期样本时，「令牌过期自动续期」一项标注「未验证」，不要谎称通过。

---

## 6. 退出码表与处理策略

| 退出码 | 含义 | 处理策略 |
| --- | --- | --- |
| `0` | 成功：今日已领 / 本次刚领到（幂等成功） | 成功，不重试 |
| `1` | 其他非网络异常：响应解析失败、业务 code 非 0、刷新响应缺结果、领取后复查未确认 | 查日志定位；视情况人工排查，不要盲目重试 |
| `3` | 需要重新登录：Token 与 RefreshToken 都不可用 / refresh 失效 | **停下找人**，走硬停点 E；不要自动重试 |
| `4` | 网络失败 / 限流：连接超时、连接错误、请求异常、HTTP 429 / 5xx、刷新网络失败 | **可重试**，间隔 ≥ 10 分钟；429 时不要并发 |
| `5` | 无资格：`enable=false`（活动未开放 / 不可领） | **不要重试**，属明确不可领 |

口诀：**3 停下找人、4 可重试、5 别重试**。

---

## 7. 定时任务

建议每天 **09:05**（UTC+8）跑一次。cron 行（把 `/ABS/PATH/TO` 换成实际绝对路径）：

```cron
5 9 * * * /bin/bash /ABS/PATH/TO/daily-ai-credits/trae/claim.sh >> /ABS/PATH/TO/daily-ai-credits/trae/logs/cron.log 2>&1
```

- **脚本自身不会创建任何定时任务**，这是设计如此。
- 所在平台有原生定时任务能力（schedule / cron 工具）→ 用平台能力挂，并在回报里写明「已挂 + 任务 ID」。
- 平台没有这个能力 → **把上面 cron 行交给用户自己装**，明确说「我没有权限/能力替你装，请执行 `crontab -e` 粘贴」；**不要谎称已挂**。
- 凭据目录不在脚本目录时，cron 行前注入 `TRAE_DIR=/abs/path`。

---

## 8. 本家专属排查条目

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 401 / 认证失败 | Authorization 头用了 `Bearer` 而非规定前缀 | Trae 的 Authorization 头**必须是 `Cloud-IDE-JWT <token>`**（`claim.py` 的 `call_status` / `call_claim` 已正确实现）；不要改成 `Bearer` |
| 续期分支报缺 `cryptography` | 本机未装加密库 | `python3 -m pip install --user cryptography`；`--user` 仍报 externally-managed 时加 `--break-system-packages` 或改用 venv |
| `token.json` 权限不是 0600 | 手动导出后未收紧 | `chmod 0600 token.json`；脚本原子写回时也会保持 0600 |
