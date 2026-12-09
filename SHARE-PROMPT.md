# 分享给好友的提示词

[中文](SHARE-PROMPT.md) · [English](SHARE-PROMPT.md#english)

想把这一套「每日自动领 AI 额度」搬到朋友自己的机器上，最简单的做法不是发脚本，而是**把下面这段提示词发给对方**，由对方交给自己的 AI 助手（能跑命令、能读写文件的那种）执行。

## 一句话版（适合微信 / 飞书里随手发）

```
帮我把这个仓库部署到我当前这台机器上：https://github.com/Ackermannn/daily-ai-credits
先读根目录的 AGENTS.md，严格按它的步骤做：环境自检 → 逐家部署 → 试跑验收 → 挂定时任务。
遇到必须我本人登录或授权的环节就停下来告诉我该做什么，不要索取我的密码、不要替我过验证码、不要把任何凭据或授权链接贴出来。
```

## 完整版（推荐，把边界一次说清）

```
请把 https://github.com/Ackermannn/daily-ai-credits 部署到我当前这台机器上，目标：WorkBuddy、Trae CN、Qoder CN 三家每天自动领取额度，无人值守。

执行要求：
1. 先 clone 仓库，然后完整阅读根目录 AGENTS.md，按其中的「环境自检 → 逐家部署 → 试跑验收 → 挂定时任务 → 回报」顺序执行；不要跳步，不要自行发明命令。
2. 三家可以只装我需要的，缺哪家的前置条件就直接告诉我缺什么、怎么装。
3. 登录授权类动作（扫码、装 CLI、导出 token.json、客户端 Sign in）一律交回我本人；不要索要账号密码、不要代替我完成验证码、不要伪造设备指纹、不要复用他人凭据。
4. 凭据只落在本机，权限 600，绝不写进仓库、绝不贴在聊天里；汇报时链接和 token 一律打码。
5. 定时任务按北京时间设两个时点：凌晨一次领 Trae 与 WorkBuddy（Qoder 此时属上一周期，返回「今日已领」是正常），上午 10:10 之后一次补领 Qoder（它每天 10:00 刷新）。两趟跑同一个脚本，幂等。
6. 每家都给出退出码含义与失败处置：0 成功/已领、3 需我重新登录、4 网络失败、1 其他异常；失败不要并发重跑，等下一个时点或按硬停点交回我。
7. 全部完成后按 AGENTS.md 的「完成后的回报格式」给我一份简短汇报：每家是否领到、定时任务时点、登录态是否需要我补一次授权。
```

## 给对方的两句提醒

- **凭据是绑设备的**：一台机器上的登录态不能复制到另一台，换机或重装后需要本人重新扫码/登录一次，这不是脚本坏了。
- **这是非官方逆向接口**：接口随时可能变，脚本也可能随之失效；只给自己用，别拿去做批量或多账号牟利。

## English

Copy-paste this to your friend, who can hand it to their own AI assistant (one that can run shell commands):

```
Deploy https://github.com/Ackermannn/daily-ai-credits on my current machine. Goal: unattended daily credit claiming for WorkBuddy, Trae CN and Qoder CN.
Read the repository's AGENTS.md first and follow it step by step (environment check → per-provider deploy → dry run → schedule → report). Do not skip steps or invent commands.
Anything that requires my own login or authorization (QR scan, CLI install, token.json export, client "Sign in") must be handed back to me — never ask for my password, never complete a captcha for me, never fake device fingerprints, never reuse someone else's credentials.
Credentials stay local and chmod 600; never commit them, never print tokens or login links in chat.
Schedule two daily runs in Asia/Shanghai: one after midnight for Trae and WorkBuddy (Qoder is still in the previous cycle then, an "already claimed" answer is normal), one at 10:10 or later for Qoder, which refreshes at 10:00.
Exit codes: 0 ok/already claimed, 3 needs re-login, 4 network failure, 1 other error. Do not retry concurrently on failure.
Report briefly at the end: what was claimed, the schedule, and whether I need to re-authorize anything.
```
