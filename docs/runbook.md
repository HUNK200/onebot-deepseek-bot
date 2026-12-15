# 运维手册（本地版）

> QQ 接入暂停期间，一切都在**本地（假协议端）**跑。本手册覆盖：
> 怎么启动、日志在哪、坏了怎么查。

---

## 一、三种启动方式

### ① 一键启动（推荐）

双击 `scripts\run_local.bat`：

1. 弹出一个新窗口跑 **假 OneBot 协议端**（在那里输入消息）
2. 当前窗口跑 **bot.py**

### ② 带看门狗（崩了自动拉起）

```powershell
cd <REPO>
python tools\watchdog.py
```

它会同时守护：
- `tools/fake_onebot.py`（假协议端）
- `bot.py`（NoneBot2）

任一退出 → 自动重启（退避：3s / 6s / 12s / …，最多 5 次）。

常用参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `--no-fake` | 关 | 不启动假协议端（只用真实协议端时） |
| `--interval 5` | 5 秒 | 巡检间隔 |
| `--max-restarts 5` | 5 | 单个子进程最多重启几次，超过就从看门狗退出 |
| `--backoff 3` | 3 秒 | 重启退避基数（指数增长，上限 60s） |
| `--grace 20` | 20 秒 | 启动后多久才做端口健康检查 |

### ③ 手动两窗口

```powershell
# 窗口 A
python tools\fake_onebot.py

# 窗口 B
python bot.py
```

---

## 二、日志在哪

| 日志 | 路径 | 内容 |
|---|---|---|
| 机器人主日志 | `logs/bot-YYYY-MM-DD.log` | NoneBot2 + 插件全部输出 |
| 协议端/子进程输出 | `logs/child-fake_onebot-YYYY-MM-DD.log`、`logs/child-bot-YYYY-MM-DD.log` | 看门狗捕获的 stdout/stderr |
| 看门狗日志 | `logs/watchdog-YYYY-MM-DD.log` | 启停/重启/健康检查记录 |

- **按天切分**（每天 00:00 换文件，文件名带日期）
- 默认**保留 14 天**（`LOG_RETENTION` 可调）
- 目录已在 `.gitignore` 里，不会入库

常用命令：

```powershell
# 看今天的日志
Get-Content logs\bot-$(Get-Date -Format yyyy-MM-dd).log -Tail 50

# 实时跟踪
Get-Content logs\bot-$(Get-Date -Format yyyy-MM-dd).log -Wait

# 找报错
Select-String -Path logs\bot-*.log -Pattern "ERROR|WARNING"
```

---

## 三、怎么停止

| 启动方式 | 停止 |
|---|---|
| `run_local.bat` | 两个窗口分别 `Ctrl+C` |
| `watchdog.py` | `Ctrl+C`（会先停掉子进程再退出） |
| 手动 | 两个窗口分别 `Ctrl+C` |

> 如果窗口卡住关不掉：任务管理器 → 结束 `python.exe`（注意别把别的 python 也杀掉）。

---

## 四、看门狗的判定逻辑

```
每 5 秒巡检一次：

① 进程还在吗？        → 不在：退避后重启（记 restarts）
② 端口能连上吗？      → .env 里的 HOST:PORT（默认 127.0.0.1:8080）
                         连续 3 次连不上 → 认为卡死 → 停掉重启
```

**为什么要有宽限期**：`bot.py` 刚启动时 uvicorn 还没绑定端口，
所以启动后 20 秒不健康检查（`--grace`）。

---

## 五、排障表

| 现象 | 先看哪 | 常见原因 / 处理 |
|---|---|---|
| 假协议端里输入没反应 | `logs\bot-*.log` | ① `bot.py` 没起；② 群号不在白名单（先 `/group 1137566106`） |
| 机器人不回消息但进程活着 | 看 `logs\bot-*.log` 有没有 `[message.group...]` | 没有 = 消息没进来；有 = 看后面有没有 `Matcher` 匹配 |
| 看门狗一直重启 bot.py | `logs\bot-*.log` 的 ERROR | 端口被占 / 依赖缺失 / `.env` 配错 |
| 端口被占（8080/3001） | `netstat -ano \| findstr ":8080"` | 关掉占用进程，或改 `.env` 的 `PORT` |
| 日志文件没生成 | 看是否在**仓库根目录**启动 | 日志目录固定为 `<repo>/logs` |
| 想改日志级别 | `.env` 的 `LOG_LEVEL` | `DEBUG` / `INFO` / `WARNING` |
| 想改保留天数 | `.env` 的 `LOG_RETENTION` | 如 `7 days` |

> `LOG_DIR` / `LOG_RETENTION` 是环境变量，也可以写进 `.env`。

---

## 六、验收清单（本地）

| # | 项 | 怎么验 |
|---|---|---|
| 1 | 日志落盘 | 跑一次后 `logs\bot-YYYY-MM-DD.log` 存在且有内容 |
| 2 | 按天切分 | 文件名带日期；看门狗日志同理 |
| 3 | 一键启动 | 双击 `scripts\run_local.bat`，两个窗口起来，能对话 |
| 4 | 看门狗能自愈 | 跑 `watchdog.py`，任务管理器结束 `python.exe`（bot 的那个），几秒后自动重启 |
| 5 | 健康检查 | 同上，看 `logs\watchdog-*.log` 有重启记录 |
| 6 | 退出干净 | `Ctrl+C` 后没有残留 `python.exe` |

---

## 七、以后真要接 QQ 时

看门狗有一个开关：

```powershell
python tools\watchdog.py --no-fake
```

这时它只守护 `bot.py`；协议端（NeroNet）需要在别处单独启动。
这部分等 QQ 风控解除后再启用，见 [KNOWN_ISSUES.md](KNOWN_ISSUES.md) 与
[qq-official-bot.md](qq-official-bot.md)。
