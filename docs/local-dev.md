# 本地开发与测试（不接 QQ）

> **背景**：机器人小号被腾讯**设备级风控**（见 [KNOWN_ISSUES.md](KNOWN_ISSUES.md) 的 B2），
> QQ 接入暂停。但**功能开发和测试不需要 QQ** —— 本文给出两条本地测试路径。

---

## 两条路径，选一条

| | A. 本地对话 CLI | B. 假 OneBot 协议端 |
|---|---|---|
| 文件 | `tools/chat_cli.py` | `tools/fake_onebot.py` |
| 绕过什么 | **全部**（连 NoneBot 都绕过） | 只绕过 NeroNet / QQ |
| 测什么 | 人设、记忆、限流、清洗、成本 | 以上 + 插件层（@ 触发、白名单、命令、引用回复） |
| 启动 | 一条命令 | 两个终端 |
| 速度 | 最快 | 中等 |

**日常调人设 / 看效果用 A；验证插件逻辑用 B。**

---

## A. 本地对话 CLI（`tools/chat_cli.py`）

```powershell
cd <REPO>
python tools\chat_cli.py
```

直接输入文字 = 群里 `@机器人` 发了一条消息。

### 示例

```
本地对话 CLI（不经过 QQ）
Settings(model='deepseek-flash', ..., persona=485字, rate=10/60.0s)

[群10001 · 用户20001] > 用一句话介绍你自己

  🤖 我是小鱼，群里混着的 AI，平时帮着接话、答点问题啥的。

  tokens 307+19 · 历史 2 条 · 累计调用 1 次
```

### 命令

| 命令 | 作用 |
|---|---|
| `/reset` | 清空当前会话上下文 |
| `/user <id>` | 切换发言人（测"不同人各记各的"） |
| `/group <id>` | 切换群 |
| `/persona` | 看当前生效的人设（改完重启 CLI 即可对比） |
| `/stats` | 本次会话的调用次数 / tokens |
| `/quit` | 退出 |

### 非交互（管道，适合写脚本）

```powershell
echo "你好" | python tools\chat_cli.py
```

---

## B. 假 OneBot 协议端（`tools/fake_onebot.py`）

它扮演 **NeroNet** 的角色：起一个 OneBot v11 的正向 WebSocket 服务端，
让 NoneBot2 连上来，然后你在终端里输入文字，它就造一条群消息事件推给 NoneBot。

```powershell
# 终端 A：启动假协议端（默认 127.0.0.1:3001）
python tools\fake_onebot.py

# 终端 B：启动 NoneBot2（.env 的 ONEBOT_WS_URLS 指向 3001）
python bot.py

# 回到终端 A 输入文字
[假QQ 群10001 · 用户20001] 发消息 > 今晚吃什么
  ↪ 事件已推送给 NoneBot，等待它的回复……

  📤 机器人发出 → send_group_msg 目标=10001
     @20001 可以试试火锅，这个天吃正合适。
```

### 命令

| 命令 | 作用 |
|---|---|
| `/user <id>` | 切换发言人（测多用户各自的记忆） |
| `/group <id>` | 切换群（测白名单：不在 `BOT_ALLOWED_GROUPS` 里会被拦） |
| `/noat` | 关掉 @ 段（测"不 @ 就不回复"） |
| `/quit` | 退出 |

### token 怎么办

`fake_onebot.py` 会自动从 `.env` 读 `ONEBOT_ACCESS_TOKEN`，和 `bot.py` 用的是同一个，
**不用手动传**。想显式指定：

```powershell
python tools\fake_onebot.py --token 你的token
# 或者完全不校验
python tools\fake_onebot.py --token ""
```

### ⚠️ 端口冲突

如果 NeroNet 还在跑（占着 3001），换成别的端口并同步改 `.env`：

```powershell
python tools\fake_onebot.py --port 3002
# .env: ONEBOT_WS_URLS=["ws://127.0.0.1:3002"]
```

---

## 能测什么 / 不能测什么

| 能 ✅ | 不能 ❌ |
|---|---|
| 人设效果、temperature 调参 | 真实 QQ 的 @ 段格式细节 |
| 多轮记忆、裁剪、TTL | QQ 特有消息（图片 / 表情 / 合并转发） |
| 限流、白名单、命令 | 真实网络延迟与断线重连 |
| 输出清洗、长度截断、`[CQ:` 过滤 | 账号风控 / 协议端兼容性 |
| 成本统计（tokens） | |
| 引用回复（假协议端能看到 `reply` 段） | |

---

## 常见问题

| 现象 | 原因 | 解决 |
|---|---|---|
| 假协议端里输入后没反应 | `bot.py` 没启动，或连不上 | 看终端 A 有没有「NoneBot 已连接」 |
| 认证失败、被断开 | token 不一致 | 不传 `--token`（自动读 .env），或两边设成一样 |
| 机器人不回复 | 群号 `10001` 不在 `BOT_ALLOWED_GROUPS` | 用 `/group <你的群>`，或临时清空白名单 |
| 回复很慢 | 重试 × 超时 | 见 `docs/config.md` 的 `DEEPSEEK_TIMEOUT` |
| 改完 `persona.md` 没变化 | 配置只在启动时读一次 | 重启 CLI / `bot.py` |

---

## 相关文档

- [config.md](config.md) —— 参数手册
- [KNOWN_ISSUES.md](KNOWN_ISSUES.md) —— 为什么暂停 QQ 接入（B2）
- [qq-official-bot.md](qq-official-bot.md) —— 恢复 QQ 接入的两条备选路
