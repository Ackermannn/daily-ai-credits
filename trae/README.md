# Trae CN 每日自动签到领 Credits

[中文](README.md) · [English](README.en.md)

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Status: experimental](https://img.shields.io/badge/Status-experimental-orange.svg)

无人值守的 Trae CN（api.trae.cn）每日签到脚本：检查签到状态，未领则领取并复查结果；Token 临近过期时用 RefreshToken 静默续期，凭证原子写回并保持 `0600` 权限。

## 简介

- `claim.py`：主逻辑（状态检查 → 领取 → 复查 → 续期 → 落日志/状态）。
- `claim.sh`：便捷入口，按脚本自身目录定位 `claim.py`，便于 cron 调用。
- 凭证、状态、日志均存放在脚本所在目录（可用环境变量 `TRAE_DIR` 覆盖）：
  - `token.json`：凭证文件（**含 Token / RefreshToken / 设备信息 / 设备密钥对，绝不入库**）。
  - `state.json`：非敏感运行状态（上次结果、设备 id、令牌长度等，不存令牌原文）。
  - `logs/`：按天一个 `claim-YYYY-MM-DD.log`。

## 前置依赖

- Python 3（推荐 3.8+）。
- 可选依赖：
  - `requests`：安装后优先使用；未安装时自动退回标准库 `urllib`。
  - `cryptography`：仅在需要用 RefreshToken 静默续期、做 ECDSA P-256 设备签名时使用。
  - 安装：`pip install requests cryptography`

## 部署步骤

> ⚠️ **登录授权必须由本人完成，凭据 / token 不共享、不入库、不贴进 README 或 issue。**

1. Clone 仓库，进入本目录：
   ```bash
   cd daily-ai-credits/trae
   ```
2. **本人在已登录 Trae 的环境中导出凭证**，生成 `token.json` 放入本目录（或 `TRAE_DIR` 指定目录），并收紧权限：
   ```bash
   chmod 0600 token.json
   ```
   脚本只在运行时从该文件读取真实令牌，代码内不含任何内嵌凭据。
3. 手动跑一次验证：
   ```bash
   bash claim.sh
   # 或
   python3 claim.py
   ```
4. 看到结论行且退出码为 `0`（今日已领 / 刚领到）即部署成功。

## 定时任务建议

Trae 建议每天 **09:05** 执行一次。crontab 示例（路径按实际 clone 位置替换）：

```cron
5 9 * * * /path/to/daily-ai-credits/trae/claim.sh >> /path/to/daily-ai-credits/trae/logs/cron.log 2>&1
```

> 若把凭证/状态放到非脚本目录，可在命令前注入 `TRAE_DIR`，例如：
> `TRAE_DIR=/opt/trae-claim /path/to/claim.sh`

## 退出码说明

本脚本退出码**已对齐跨家统一约定**：

| 退出码 | 含义 | 是否可重试 |
| --- | --- | --- |
| `0` | 成功：今日已领 / 本次刚领到（幂等成功） | — |
| `1` | 其他非网络异常：响应解析失败、业务 code 非 0、刷新响应缺结果、领取后复查未确认等 | 视情况可重试 |
| `3` | 需要重新授权：Token 与 RefreshToken 都不可用 / refresh 失效 | 否，需本人重新登录 |
| `4` | 网络失败 / 限流：连接超时、连接错误、请求异常、HTTP 429 / 5xx、刷新网络失败等 | 是，可重试 |
| `5` | 无资格：`enable=false`（活动未开放 / 不可领） | 否，不重试 |

> cron 编排建议：按 `4` 重试、`5` 不重试；`3` 需人工重新登录授权。

## 可配置环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `TRAE_DIR` | 脚本所在目录 | 覆盖凭证 / 状态 / 日志所在的根目录；`token.json`、`state.json`、`logs/` 均从该目录派生。 |

其余参数（`APP_VERSION`、`REQ_TIMEOUT`、`MAX_RETRY`、`CLOCK_SKEW` 等）为脚本内常量，如需调整请直接在 `claim.py` 顶部修改。

## 安全提醒

- `token.json` 是真实凭据，**严禁提交到 Git、严禁外发**；建议把 `token.json`、`state.json`、`logs/` 加入 `.gitignore`。
- 脚本日志与状态文件已对敏感字段（token、refreshToken、UserJwt、私钥、Authorization 等）做脱敏，不会记录令牌原文。
- 若退出码为 `3`，说明授权已失效，需要本人重新登录导出新的 `token.json`。
