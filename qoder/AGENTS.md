# AGENTS.md — Qoder CN 每日 Credits 自动领取（单家部署指令）

[中文](AGENTS.md) · [English](AGENTS.en.md)

> **任务定义**：在当前这台机器上把 Qoder CN 每日活动 Credits 领取脚本部署、自检、试跑并验收；只能由账号本人完成的登录授权，按「§3 硬停点」把控制权交回用户。本文件只覆盖 Qoder 一家；登录授权类动作必须交回人类本人——不要索要或代填账号密码、不要代过验证码、不要伪造设备指纹、不要使用他人凭据。

---

## 1. 前置依赖检测

先定目录变量（**不要硬编码 `/home/user`**，用当前用户实际路径）：

```bash
export QODER_BASE="$HOME/daily-ai-credits/qoder"   # 改成你本机 clone 的实际路径
cd "$QODER_BASE"
```

逐条执行，缺什么按「缺失时处理」列办：

| # | 检查项 | 检测命令 | 通过标准 | 缺失时处理 |
| --- | --- | --- | --- | --- |
| 1 | python3 | `python3 --version` | ≥ 3.8（实测 3.12.11）；仅标准库，无需 pip install | 让用户装 Python 3 后重试 |
| 2 | node | `node --version` | ≥ 18（实测 v22.23.4）；WASM 解码走 ESM | 让用户装 Node 18+（建议 22） |
| 3 | Qoder CLI 可执行 | `command -v qoderclicn \|\| ls "$HOME/.qoder-cn/bin/qoderclicn/qoderclicn-"*` | 输出一个可执行文件路径（软链或版本二进制） | **硬停点 A**（§3） |
| 4 | Qoder 登录态 | `test -f "$HOME/.qoder-cn/.auth/user" && echo yes` | 输出 `yes` | **硬停点 B**（§3） |
| 5 | git | `git --version` | 有版本输出 | 让用户装 git（仅 clone / 更新仓库需要） |

> CLI 路径解析顺序（脚本真实实现）：`QODER_CLI` 环境变量 > `~/.local/bin/qoderclicn` 软链 > glob `~/.qoder-cn/bin/qoderclicn/qoderclicn-*`（不钉版本号）。

---

## 2. 部署步骤（命令可直接复制执行）

> **顺序很重要**：`wasm/qoder_auth.wasm` 是从本机 CLI 提取的第三方二进制、**不随仓库分发**（已在 `.gitignore`），必须先跑提取脚本生成，否则解码器不可用。交付顺序：依赖检测 → 提取 wasm → 语法自检 → 脱敏验证 → 试跑 → §5 验收 → §7 回报。

先进入目录：

```bash
cd "$QODER_BASE"
```

### 2.1 提取 WASM（必须先跑，排在所有自检之前）

```bash
python3 extract-wasm.py
echo "extract_exit=$?"
```

退出码：`0`=成功（stdout 打印 `OK: 写出 .../wasm/qoder_auth.wasm（N 字节；导出含 credential_storage_decrypt）`）；`1`=未找到合法 wasm（魔数 / section 结构 / 导出表 `credential_storage_decrypt` 校验未过），确认 CLI 可执行且版本较新，必要时 `QODER_CLI=/abs/path/to/qoderclicn python3 extract-wasm.py` 显式指定；`2`=CLI 二进制缺失或不可读，先走 **硬停点 A**，不要找第三方二进制凑。

### 2.2 确认产物落盘

```bash
ls -l wasm/qoder_auth.wasm
```

文件应存在、非空（提取脚本设权限 `0644`）。

### 2.3 语法自检（不联网、不写凭据）

```bash
bash -n qoder-claim.sh && echo "SH_OK"
python3 -m py_compile qoder_claim.py auth_decode.py extract-wasm.py && echo "PY_OK"
node --check wasm/decode.mjs && node --check wasm/glue.mjs && echo "NODE_OK"
```

三行分别打印 `SH_OK` / `PY_OK` / `NODE_OK` 才算通过；任一报错先修语法，不要进入试跑。

### 2.4 解码器脱敏验证

```bash
node wasm/decode.mjs
```

只输出脱敏摘要 JSON：`ok`、`accessTokenLen`、`refreshTokenLen`、`expiresAt`、`refreshTokenExpiresAt`、`uid`、`loginMethod`；**不输出任何令牌本体**。`ok: true` 即解码器与本地登录态可用；`ok: false` 或非 0 退出按 §6 排查。

### 2.5 试跑领取（幂等，可重复跑）

```bash
bash qoder-claim.sh
echo "exit=$?"
```

stdout 第一行机读 JSON，第二行结论行；退出码口径见 §4。

### 2.6 凭据落盘位置与权限

凭据与机器身份全部由 **Qoder CLI 自己维护**，脚本只读取存在性与结构、不落盘任何明文令牌：

- `~/.qoder-cn/.auth/user`：WASM 加密登录态源（解码器首选），`0600`，CLI 维护。
- `~/.qoder-cn/.auth/machine_id`：密钥材料（取前 16 字符参与派生），`0600`，CLI 维护。
- `~/.qoder-cn/.auth/token.json`：扁平凭据回落候选，`0600`，CLI 维护。
- `~/.qoder-cn/umid-cache.json`：umid 缓存（machineCode / machineToken / machineType），`0600`，CLI 维护。

脚本不向仓库、日志、stdout 写 `accessToken` / `refreshToken` / `idToken` / `machineToken` / cookie；令牌长串输出前打码为 `<redacted>`。`wasm/qoder_auth.wasm` 在 `.gitignore` 内，**不要提交**。默认日志 `$HOME/qoder-cn-claim.log`（`QODER_LOG` 可覆盖）。其余覆盖变量：`QODER_CREDS` / `QODER_NODE` / `QODER_SKILL_DIR` / `QODER_REGION` / `QODER_API_BASE` / `QODER_FETCH_TIMEOUT` / `QODER_MACHINE_ID_FILE` / `QODER_UMID_FILE` / `QODER_AUTH_DIR`，另有 `PY`；默认值见 README.md。

---

## 3. 硬停点：必须把控制权交回人类

### 硬停点 A — 本机没有 Qoder CN CLI

- **触发**：§1 第 3 项找不到可执行 CLI；`extract-wasm.py` 退出码 2；`qoder-claim.sh` 报「Qoder CLI 运行时缺失」（退出码 1）。
- **交回用户**：告知「需要先安装 Qoder CN CLI 并完成一次登录」，请用户从官方渠道装好、跑过一次 `qoderclicn login` 后再叫你继续。
- **禁止**：不要下载第三方来源的 `qoderclicn` 二进制；不要用不明版本二进制凑 wasm 提取。

### 硬停点 B — 未登录 / 退出码 3 且有 `LOGIN_URL=`

- **触发**：§1 第 4 项无 `.auth/user`；或领取返回退出码 3（`NO_AUTH` / `AUTH`：凭据缺失 / 损坏，或 401 后续期仍失败），stdout 出现机读行 `LOGIN_URL=<url>`。
- **交回用户**：把 `LOGIN_URL=` 那一行**原样**给用户，让其在自己设备浏览器打开完成授权；提醒链接一次性、有时效。若 `LOGIN_URL=` 为空（取证超时 / 子进程提前退出），提示用户手动执行 `qoderclicn login`。
- **禁止**：不代替用户点「授权」；不分享 / 转发授权链接，不写进日志 / 仓库 / 截图 / 回报；不使用他人凭据（账号、token、cookie）；不伪造 `machine_id` / `machineToken` / 设备签名；不把任何令牌、cookie、授权链接写入仓库、日志或回报给第三方。

---

## 4. 退出码表与处理策略

| 退出码 | 结果分类 | 含义 | 处理策略 |
| --- | --- | --- | --- |
| `0` | `CLAIMED` / `ALREADY` / `NO_CAMPAIGN` | 本次已领 / 今日已领幂等成功 / 本轮无可领 | 成功，不重试；当天不要重复提交 |
| `1` | `UNKNOWN` | 其他非预期状态码、解析失败、运行时不可用 | 查日志定位；不要盲目重试 |
| `3` | `NO_AUTH` / `AUTH` | 凭据缺失 / 损坏，或 401 后续期仍失败 | **停下找人**，走硬停点 B；不要自动重试 |
| `4` | `NETWORK` | 连不上、超时、DNS 失败，或 429 限流 / 处理中 | **可重试**（间隔 ≥ 10 分钟）；429 时不要并发提交 |
| `5` | `DENIED` | 服务端资格类拒绝（HTTP 403 eligibility / 无资格） | **不重试**，属明确不可领 |

> 口诀：**3 停下找人、4 可重试、5 别重试**。`4` 始终是网络失败（可重试），`5` 才是明确无资格（不重试），两类不共码。

---

## 5. 验收标准（必须真跑，不能只看代码）

### 5.1 连续跑两次，第二次幂等成功

```bash
bash qoder-claim.sh; echo "first=$?"
bash qoder-claim.sh; echo "second=$?"
```

第二次必须是「今日已领 / 无可领」类结论且**退出码 0**（分类 `ALREADY` 或 `NO_CAMPAIGN`）。第一次若非 0，先按 §4 策略处理，不要把首次失败当通过。

### 5.2 日志里查不到令牌原文

```bash
grep -nE 'eyJ[A-Za-z0-9_-]{20,}|[A-Za-z0-9_-]{40,}\.[A-Za-z0-9_-]{20,}\.' \
  "$HOME/qoder-cn-claim.log" 2>/dev/null \
  | grep -v '<redacted>' || echo "NO_TOKEN_IN_LOG"
```

只应看到 `<redacted>` 或字段名；出现完整 JWT / 长令牌即判失败。令牌过期自动刷新无真实过期样本时，标注「未验证」，不要谎称通过。

---

## 6. 失败排查速查

- **接口 200 但活动列表为空**：先查 `Cosy-ClientType` 头，该头**必须是 `10`**（桌面端，源码 `CLIENT_TYPE = "10"`）；`13` 是 CLI 取值，会被服务端过滤成空列表，不要改成 13。
- **`net::ERR_FAILED` / TLS 握手失败**：公司代理或 TLS 中间人（MITM）拦截；让用户确认代理 / 根证书，不要用 `--insecure` 跳过校验。
- **CLI 升级后解码器失效 / wasm 校验不过**：内嵌 wasm 随版本变化，重跑 `python3 extract-wasm.py` 刷新 `wasm/qoder_auth.wasm`，再做 §2.3 自检。
- **退出码 3 且无 `LOGIN_URL=`**：取证链接失败（超时 / 登录子进程提前退出）；让用户手动 `qoderclicn login` 完成授权后再试。
- **`node wasm/decode.mjs` 解码失败**：确认 wasm 已提取、`~/.qoder-cn/.auth/machine_id` 存在；换机或持久卷清空后需本人重新登录。

---

## 7. 定时任务与回报

活动按 UTC+8 每天 **10:00** 刷新。建议主跑 10:10，兜底两轮 10:40、11:10（覆盖网络失败 / 限流的重试窗口）。**脚本自身不创建任何定时任务**（不写 crontab / systemd timer / launchd），调度由上层负责：

- 有原生定时任务能力（Agent 平台 schedule / cron）→ 用平台能力挂，回报写明「已挂 + 任务 ID」。
- 没有平台能力 → **把下面 cron 行交给用户自己装**，明确说「我没有权限 / 能力替你装，请执行 `crontab -e` 粘贴」；不要谎称已挂。把路径换成实际绝对路径：

```cron
10 10 * * *  cd /abs/path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
40 10 * * *  cd /abs/path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
10 11 * * *  cd /abs/path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
```

完成后一行结论汇报，**不要贴令牌 / 授权链接**：

```
Qoder CN : 已部署 | 需授权（原因） | 失败（原因）
定时任务  : 已挂（方式/ID） | 未挂（已给用户 cron 行）
未验证项  : 令牌过期自动刷新（无过期样本）等
```
