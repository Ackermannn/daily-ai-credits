# Qoder CN 每日 Credits 自动领取

[中文](README.md) · [English](README.en.md)

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Status: experimental](https://img.shields.io/badge/Status-experimental-orange.svg)

无人值守领取 Qoder CN 账号每日活动 Credits 的脚本集合，仅使用 Python 标准库 +
Node 自带能力，不需要 `pip install`。领取链路幂等，可重复运行。

## 简介

- 读取本地 OAuth 凭据（优先用内置 WASM 解码器从 `.auth/user` 现解最新令牌，
  回落扁平 `token.json`，再回落旧嵌套 oauth 文件）；
- 带齐全量风控头拉取活动列表 `GET /sash/api/v1/me/campaigns`；
- 只对 `actionType=CLAIM_BENEFIT` 且未领取、落在本轮窗口内的活动发起
  `POST .../claim`；浏览 / 任务类活动不发 POST；
- 领取幂等：活动已领或重复领取被服务端退回，一律按「本轮已领」归类（退出码 0）；
- 认证失效、网络失败、明确无资格、其他失败分别归类到固定退出码，供定时任务
  判断是否兜底重试。

## 前置依赖

1. **Qoder CN CLI 已安装且已完成一次登录**：执行过 `qoderclicn login`，本地凭据
   已落盘。脚本不会代你登录；未登录的环境只会给出「需要重新授权」结论。
2. **Python 3**（`python3 --version` 可用；脚本只用标准库）。
3. **Node 22**（`node` 可用；WASM 解密通过 Node 胶水调用）。

## 目录结构

```
qoder/
├── qoder-claim.sh      # 自愈包装入口：运行时/凭据检查、退出码分类、日志落盘
├── qoder_claim.py      # 领取主逻辑（仅 Python 标准库）
├── auth_decode.py      # WASM 解码器 Python 入口（进程内调用 / 脱敏 CLI 模式）
├── extract-wasm.py     # 从 CLI 单文件二进制提取 qoder_auth.wasm（纯标准库）
├── extract-wasm.sh     # extract-wasm.py 的薄封装
├── README.md
└── wasm/
    ├── decode.mjs      # 解码器薄封装（脱敏摘要 / --raw 进程内通道）
    ├── glue.mjs        # wasm-bindgen 胶水代码
    └── qoder_auth.wasm # 提取脚本生成；第三方二进制，不随仓库分发
```

## 部署步骤

> `qoder_auth.wasm` 是从本机 CLI 里提取的第三方二进制，**不随仓库提交**，
> 首次使用前先跑提取脚本生成。

1. 进入本目录：

   ```bash
   cd qoder
   ```

2. 提取 WASM 模块（二选一）：

   ```bash
   python3 extract-wasm.py
   # 或
   bash extract-wasm.sh
   ```

   - CLI 路径解析顺序：命令行第一个参数 > `QODER_CLI` 环境变量 >
     `~/.local/bin/qoderclicn` > glob `~/.qoder-cn/bin/qoderclicn/qoderclicn-*`；
   - 脚本会在二进制中定位 wasm 头 base64 锚点，解码后校验魔数、section 结构与
     导出表（含 `credential_storage_decrypt`），命中才写出 `wasm/qoder_auth.wasm`；
   - CLI 版本升级后，重跑一次本命令即可刷新 wasm。

3. （可选）验证解码器能正常解出本地登录态，只输出脱敏摘要：

   ```bash
   node wasm/decode.mjs
   ```

4. 日常领取（幂等，可重复跑）：

   ```bash
   bash qoder-claim.sh
   ```

## 定时任务建议

活动按 UTC+8 每天 **10:00** 刷新。建议主跑 10:10，兜底两轮：10:40、11:10。
crontab 示例（把路径换成你本机的实际路径）：

```cron
10 10 * * *  cd /path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
40 10 * * *  cd /path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
10 11 * * *  cd /path/to/daily-ai-credits/qoder && bash qoder-claim.sh >> /tmp/qoder-claim.cron.log 2>&1
```

- 退出码 0 / 3 / 5 不需要重试；退出码 4（网络失败 / 限流）可由后两轮兜底重试；
- 脚本自身不创建 crontab / systemd timer / launchd 配置，调度由上层负责。

## 退出码说明

| 退出码 | 结果分类 | 含义 | 是否重试 |
| --- | --- | --- | --- |
| `0` | `CLAIMED` | 本次领取成功，领取请求已受理 | 否（当天不要重复提交） |
| `0` | `ALREADY` | 每日活动已领取，或重复领取被服务端退回（幂等成功） | 否 |
| `0` | `NO_CAMPAIGN` | 列表为空，或只剩浏览 / 任务类活动，本轮无可领 | 否，等下一轮刷新 |
| `1` | `UNKNOWN` | 其他非预期状态码或未分类异常，需查日志与返回体 | 视情况 |
| `3` | `NO_AUTH` / `AUTH` | 凭据缺失 / 损坏，或 401 后续期仍失败，需人工重新授权 | 否，先重新登录 |
| `4` | `NETWORK` | 连不上、超时、DNS 失败，或 HTTP 429 限流 / 处理中 | **可重试**；429 时不要并发重复提交 |
| `5` | `DENIED` | 服务端资格类拒绝（HTTP 403 eligibility / 无资格、不可领） | **不重试**，属明确不可领 |

> 裁决约定：`4` 始终是网络失败（可重试），`5` 才是明确无资格（不重试），两类不共码。

## 可配置环境变量（均为 `QODER_` 前缀）

| 变量 | 默认值 | 用途 |
| --- | --- | --- |
| `QODER_CLI` | `~/.local/bin/qoderclicn`，兜底 glob `~/.qoder-cn/bin/qoderclicn/qoderclicn-*` | CLI 可执行文件路径 |
| `QODER_CREDS` | 解码器现解 → `~/.qoder-cn/.auth/token.json`（回落旧嵌套 oauth 文件） | 凭据文件路径；显式设置后不再走解码器与回落候选 |
| `QODER_NODE` | `node` | 解码器调用的 Node 可执行文件 |
| `QODER_SKILL_DIR` | 脚本自身所在目录 | 其下 `qoder_claim.py` 为主脚本 |
| `QODER_LOG` | `~/qoder-cn-claim.log` | 持久化日志文件 |
| `QODER_REGION` | 第一个账号 | 嵌套多账号结构时指定 region |
| `QODER_API_BASE` | `https://openapi.qoder.com.cn` | 接口基址（测试用） |
| `QODER_FETCH_TIMEOUT` | `30` | 取证授权链接的总超时（秒） |
| `QODER_MACHINE_ID_FILE` | `~/.qoder-cn/.auth/machine_id` | 机器身份 ID 文件 |
| `QODER_UMID_FILE` | `~/.qoder-cn/umid-cache.json` | umid 缓存文件（machineCode / machineToken / machineType） |
| `QODER_AUTH_DIR` | `~/.qoder-cn/.auth` | 解码器读取凭据与机器身份的目录（内部使用） |

另外 `PY` 可覆盖 Python 解释器（默认 `python3`）。

## ⚠️ 授权与凭据纪律

- **登录授权必须本人完成**：`qoderclicn login` 是交互式浏览器流程，脚本不会
  代点确认；登录态无法自愈，换机或持久卷被清空后需要本人重新授权。
- **凭据 / token 不共享**：`accessToken`、`refreshToken`、`idToken`、
  `machineToken`、cookie，以及 `LOGIN_URL=` 输出的一次性授权链接（含
  `challenge`、`nonce`、`machine_token`）都属于个人敏感信息——不要分享给他人、
  不要提交到仓库、不要贴进 issue / 截图 / 日志。
- 本目录不包含任何凭据文件；日志与 stdout 输出前已对令牌类长串打码。
- 授权链接只出现在退出码 3 分支的 stdout `LOGIN_URL=<url>` 行，临时取证文件
  用后即删，不落持久卷。
