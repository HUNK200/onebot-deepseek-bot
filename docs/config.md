# 参数手册

> 所有可调参数都在 `.env` 里（`.env` 不入库）。改完**重启 `bot.py`** 生效。
> 想确认某个值有没有被读到：`python tools/show_config.py`

---

## 1. 分三档看

| 档位 | 参数 | 什么时候动 |
|---|---|---|
| **必须配** | `ONEBOT_ACCESS_TOKEN`、`DEEPSEEK_API_KEY`（或 secrets 文件） | 首次部署 |
| **常调** | `BOT_ALLOWED_GROUPS`、`BOT_RATE_LIMIT`、`BOT_PERSONA_FILE`（改人设）、`DEEPSEEK_MAX_TOKENS` | 使用中按体感调 |
| **少动** | `DEEPSEEK_MODEL`、`BOT_MAX_HISTORY_CHARS`、`BOT_SESSION_TTL`、`BOT_REPLY_MAX_LEN`、`DEEPSEEK_TEMPERATURE`、`DEEPSEEK_TIMEOUT`、`DEEPSEEK_MAX_RETRIES`、`BOT_RATE_WINDOW` | 有明确需求再改 |

---

## 2. 参数总表

### 2.1 协议端连接

| 参数 | 代码默认 | `.env.example` | 说明 |
|---|---|---|---|
| `ONEBOT_WS_URLS` | — | `["ws://127.0.0.1:3001"]` | OneBot v11 正向 WS 地址，JSON 数组写法 |
| `ONEBOT_ACCESS_TOKEN` | — | 空 | **必须**。NeroNet 管理界面「OneBot 配置」里取；换号后会变 |

### 2.2 模型调用

| 参数 | 代码默认 | 常用值 | 说明 | 调它影响 |
|---|---|---|---|---|
| `DEEPSEEK_API_KEY` | 空 | `sk-...` | 也可写到 `secrets/deepseek_api_key.txt` | — |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | 同左 | 换供应商时改 | — |
| `DEEPSEEK_MODEL` | `deepseek-flash` | `deepseek-flash` / `deepseek-v4-pro` | **`deepseek-chat`/`reasoner` 已于 2026-07 下线** | 换 pro 输出成本约 ×3.3 |
| `DEEPSEEK_TEMPERATURE` | `1.3` | `0.7`~`1.5` | 越低越稳越像文档，越高越发散 | 太低会变客服腔 |
| `DEEPSEEK_MAX_TOKENS` | `800` | `300`~`1000` | 单条回复上限 | **直接决定单次成本上限** |
| `DEEPSEEK_TIMEOUT` | `60` | `30`~`90` | 单次请求超时（秒） | 太短长回答会被截断 |
| `DEEPSEEK_MAX_RETRIES` | `2` | `0`~`3` | 429/5xx 的重试次数 | 重试次数多 = 故障时更慢 |

> 每多一次重试，最坏情况耗时 ≈ `(max_retries + 1) × timeout`。默认 3 × 60s = 180s，群里体感偏久；
> 如果觉得慢，把 `DEEPSEEK_TIMEOUT` 降到 30。

### 2.3 人设

| 参数 | 默认 | 说明 |
|---|---|---|
| `DEEPSEEK_SYSTEM_PROMPT` | 空 | 环境变量级人设，优先级最高；多行难写，一般留空 |
| `BOT_PERSONA_FILE` | `persona.md` | 人设文件路径 |

解析顺序：`DEEPSEEK_SYSTEM_PROMPT` > `persona.md` > 内置默认。
人设随每次请求发送，**越长越贵**；300~600 字足够。

#### 多群 / 多人设（可选）

| 参数 | 默认 | 说明 |
|---|---|---|
| `BOT_PERSONA_DIR` | `personas` | 按群人设目录（里面放 `<id>.md`） |
| `BOT_PERSONA_MAP` | `personas.json` | 群号 → 人设 id 的映射文件（含群号，**不入库**） |

解析优先级：

```
personas.json[群号] → personas/<id>.md
        ↓ 没有映射 / 文件不存在
persona.md
        ↓ 不存在
内置默认
```

- 群内切换：`/persona`（看当前）、`/persona list`、`/persona <id>`、`/persona default`
  （权限：群主 / 管理员 / SUPERUSER）
- **切换后会自动清空该群所有用户的上下文**（否则旧人格的对话会残留）
- 同一套人设可被多个群复用（映射指向同一个 id）
- 写法与目录约定见 `personas/README.md`

### 2.4 限流（你最可能想调的）

| 参数 | 代码默认 | `.env.example` | 说明 |
|---|---|---|---|
| `BOT_RATE_LIMIT` | `3` | **`10`** | 每人每个窗口内最多请求几次 |
| `BOT_RATE_WINDOW` | `60` | `60` | 窗口长度（秒） |

**滑动窗口语义**：任意 60 秒内超过 N 次就拦，等最早那次滑出窗口后自动恢复。

| 场景 | 建议 |
|---|---|
| 自己小群随便聊 | `BOT_RATE_LIMIT=20`、`BOT_RATE_WINDOW=60` |
| 几十人的群 | `10/60`（默认推荐） |
| 陌生人可能进来的群 | `5/60` |
| 完全不限 | `BOT_RATE_LIMIT=9999` |

> `SUPERUSERS` 里的人**永远不受限流**，方便你调试。

### 2.5 记忆与输出

| 参数 | 代码默认 | 常用值 | 说明 | 调它影响 |
|---|---|---|---|---|
| `BOT_MAX_HISTORY_CHARS` | `4000` | `2000`~`8000` | 历史对话的字符预算，超出从最老的丢 | **直接决定输入成本**；越大越"记得住" |
| `BOT_SESSION_TTL` | `1800` | `600`~`3600` | 多久没说话就清空上下文（秒） | 太短会"失忆"，太长会用昨天的话答今天 |
| `BOT_REPLY_MAX_LEN` | `500` | `200`~`1000` | 回复截断长度（字符） | 太长群里刷屏 |

> 记忆上限也可以按"轮数"控制（代码里的 `max_turns=12`），但它没有暴露到 .env；
> 需要改的话在 `plugins/deepseek_chat/__init__.py` 里给 `ConversationMemory` 传参。

### 2.6 群与权限

| 参数 | 默认 | 说明 |
|---|---|---|
| `BOT_ALLOWED_GROUPS` | 空（不限制） | 逗号分隔，支持全角逗号；**留空 = 任何群 @ 都回复** |
| `SUPERUSERS` | — | JSON 数组，可用 `/reset`，且不受限流 |
| `COMMAND_START` | `["/"]` | 命令前缀 |

---

## 3. 三套现成预设

### ① 自己小群（省钱 + 宽松）

```dotenv
BOT_ALLOWED_GROUPS=你的群号
BOT_RATE_LIMIT=20
BOT_RATE_WINDOW=60
DEEPSEEK_MAX_TOKENS=500
BOT_MAX_HISTORY_CHARS=2500
BOT_SESSION_TTL=1800
BOT_REPLY_MAX_LEN=300
```

单次成本约 **0.002 元**。

### ② 几十人的活跃群（默认推荐）

```dotenv
BOT_ALLOWED_GROUPS=群号1,群号2
BOT_RATE_LIMIT=10
BOT_RATE_WINDOW=60
DEEPSEEK_MAX_TOKENS=800
BOT_MAX_HISTORY_CHARS=4000
BOT_SESSION_TTL=1800
BOT_REPLY_MAX_LEN=500
```

### ③ 省钱模式

```dotenv
DEEPSEEK_MAX_TOKENS=300
BOT_MAX_HISTORY_CHARS=1500
BOT_SESSION_TTL=600
BOT_RATE_LIMIT=5
BOT_REPLY_MAX_LEN=200
```

---

## 4. 参数校验

程序会在启动时检查明显不合理的值，并在日志里给 WARNING（不会崩，只是提示）：

| 条件 | 提示 |
|---|---|
| `BOT_RATE_LIMIT < 1` | 限流额度小于 1，等于禁用回复 |
| `BOT_RATE_WINDOW < 1` | 窗口小于 1 秒，几乎必然触发限流 |
| `DEEPSEEK_MAX_TOKENS > 4000` | 单次输出上限过高，成本可能失控 |
| `BOT_MAX_HISTORY_CHARS > 20000` | 历史预算过大，输入成本会显著上升 |
| `BOT_REPLY_MAX_LEN > 2000` | 回复过长，群里会刷屏 |
| `BOT_SESSION_TTL < 60` | 会话 TTL 过短，几乎记不住上文 |
| `DEEPSEEK_TEMPERATURE` 不在 `0~2` | 温度越界 |
| `BOT_ALLOWED_GROUPS` 为空 | 任何群 @ 都会回复 |
| 没配 API Key | 机器人不会回复 |

---

## 5. 验证是否生效

```powershell
cd <REPO>
python tools\show_config.py
```

输出里会逐项列出「生效值 / 来源 / 是否与默认不同」，并附带上面那些告警。

---

## 6. 常见误区

| 误区 | 事实 |
|---|---|
| 「改完 .env 立即生效」 | **必须重启 `bot.py`**，配置只在启动时读一次 |
| 「限流是按群算的」 | 按 **群 × 用户**；同群不同人互不影响 |
| 「把 `BOT_ALLOWED_GROUPS` 留空就是不响应」 | 反过来，**留空 = 不限制** |
| 「人设写在 .env 里更保险」 | 多行中文在 `.env` 里极难维护，用 `persona.md` |
| 「`max_tokens` 是输入上限」 | 是**输出**上限；输入上限由 `BOT_MAX_HISTORY_CHARS` 间接控制 |
| 「重试次数越多越稳」 | 越慢。故障时最坏耗时 = `(重试+1) × 超时` |
