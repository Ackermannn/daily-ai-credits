# WorkBuddy 每日自动领取 AI 额度（claim.sh）

[中文](README.md) · [English](README.en.md)

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Status: experimental](https://img.shields.io/badge/Status-experimental-orange.svg)

无人值守的每日签到 / 领积分脚本：自动定位客户端运行时、调用签到主脚本 `scripts/signin.py`，
按返回结果分类并以约定退出码退出；认证失效时额外取证一条登录链接，供人工完成授权。

> ⚠️ **授权与凭据提醒（务必先读）**
>
> - **登录授权必须由账号本人完成**：扫码 / 登录链接只能在你自己的设备上点开并确认，本仓库与脚本都不会、也不应保存你的登录态。
> - **凭据 / token 不共享、不入库**：登录凭据文件（加密信封）、`token.json`、`state.json`、日志目录、任何含 refreshToken / 私钥 / 账号密码的文件，一律**不要**提交到仓库；README 中也不会出现真实令牌或授权链接。
> - 脚本对凭据文件**只判断是否存在，绝不读取其内容**；取证到的登录链接只走 stdout，不写入持久化日志。

## 目录布局

```
workbuddy/
├── claim.sh          # 本脚本（入口）
├── README.md
└── scripts/
    └── signin.py     # 签到主脚本（由 claim.sh 调用，需与本目录同级的 scripts/ 下）
```

脚本默认以**自身所在目录**作为技能 / 脚本目录（`WB_SKILL_DIR`），即 `scripts/signin.py`
应位于 claim.sh 同级的 `scripts/` 子目录；可用环境变量 `WB_SKILL_DIR` 覆盖。

## 前置依赖

- Linux（x64），`bash`、`python3`
- 取证登录链接分支需要：`xdotool`、`Xvfb`
- 客户端自愈安装分支需要：`sudo` 权限，可执行 `apt-get install` / `dpkg -i`
- 已在本机完成过 WorkBuddy 客户端登录（凭据文件存在）；首次使用需先在客户端手动登录一次

## 部署步骤

1. 克隆仓库并进入本目录：

   ```bash
   git clone <repo-url>
   cd daily-ai-credits/workbuddy
   ```

2. 确认 `scripts/signin.py` 就位，按需调整可配置环境变量（见下文清单）。
3. 先手动跑一次验证：

   ```bash
   bash claim.sh
   ```

   - 末行是人类可读结论；认证失效分支会额外输出一行 `LOGIN_URL=<url>`，在你自己的设备上打开完成授权。
4. 确认退出码符合预期后，再接入定时任务（见下）。

## 定时任务建议

WorkBuddy 建议在每天 **00:05** 运行（错开整点高峰）。crontab 示例：

```cron
# 分 时 日 月 周
5 0 * * * /bin/bash /absolute/path/to/daily-ai-credits/workbuddy/claim.sh >>/dev/null 2>&1
```

- 脚本自身**不创建** crontab / systemd timer，调度由上层定时任务负责。
- 如需指定客户端路径、日志路径等，可在 crontab 行前注入环境变量，例如：

  ```cron
  5 0 * * * WB_EXE=/opt/WorkBuddy/workbuddy /bin/bash /absolute/path/to/claim.sh >>/dev/null 2>&1
  ```

## 退出码说明

与仓库内其它两家脚本统一的约定如下；脚本退出码取自主流程的分类结果：

已对齐跨家统一约定；脚本退出码取自主流程的分类结果：

| 退出码 | 含义 | 是否可重试 | 脚本当前映射 |
| --- | --- | --- | --- |
| `0` | 已领 / 本轮已领 / 无可领（成功或幂等成功） | — | `CLAIMED`、`ALREADY` → 0 ✅ |
| `1` | 异常 / 未分类 | 视情况人工排查 | `UNKNOWN`（运行时不可用、未识别返回、兜底未分类等）→ 1 ✅ |
| `3` | 需重新授权 | 需本人重新登录 | `AUTH`（认证 / 登录态失效、401 等）→ 3 ✅ |
| `4` | 网络失败 / 限流 | 可重试 | `NETWORK`（断连、超时、429 限流等）→ 4 ✅ |
| `5` | 无资格（不重试） | 不重试 | `NO_QUALIFY`（HTTP 403 / `FORBIDDEN`，账号权限或活动条件不满足）→ 5 ✅ |

> 说明：403/FORBIDDEN 属资格类拒绝，按统一约定归入 `5`（不重试），不再落到 `1`；其余 `UNKNOWN` 异常仍为 `1`，`0/3/4` 保持不变。

## 可配置环境变量清单

所有变量均可在调用前通过环境变量覆盖；未设置时使用下表默认值（默认值基于 `$HOME` 与脚本自身目录，可移植）。

| 变量 | 作用 | 默认值 |
| --- | --- | --- |
| `WB_EXE` | 客户端可执行文件；显式设置且可执行时优先级最高 | 未设置则回落到 `WB_OPT_EXE` |
| `WB_AUTH` | 登录凭据文件路径（脚本只判断存在性，不读取内容） | `$HOME/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info` |
| `WB_SKILL_DIR` | 脚本目录，其下 `scripts/signin.py` 为签到主脚本 | 脚本自身所在目录（`dirname` 定位） |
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

## 运行时解析顺序

显式 `WB_EXE`（可执行） → `/opt` 安装 → 持久副本（`WB_PERSIST_EXE`） → 都缺失时进入自愈安装分支；
安装完成后重新走一遍选择逻辑。
