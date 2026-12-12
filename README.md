# QQ 群 AI 机器人

基于 **DeepSeek** 的 QQ 群聊机器人：群友 `@机器人` 时，由大模型生成回复。

```text
@bot 今天适合洗车吗
→ bot  （引用回复）今天多云转晴，风力 3 级，适合洗车。不过傍晚可能有雨，建议早点去。
```

> ## ⚠️ 当前状态：**还不能用**
>
> **Phase 0 已完成**（QQ 侧环境锁定），**Phase 0.5 进行中**（协议端待验证）。
>
> 2026 年 11 月，QQ 协议端生态发生重大变动：NapCat 删库、SnowLuma 仓库 404、
> QQ 推送了针对第三方客户端的加固版本。本项目因此采用了「协议端可插拔 + 旧版 QQ 冻结」
> 的架构来应对。**在协议端跑通之前，本仓库只有文档和备份。**
>
> 完整背景与计划见 [docs/PLAN.md](docs/PLAN.md)。

---

## 架构

三层，只有最下面可变的那一层是「消耗品」：

```text
        QQ 群 / 私聊
              │
              ▼
   协议端（OneBot v11 实现）          ← 会变的一层，可插拔
   NapCat / LLBot / NeroNet / ...
              │  WebSocket
              ▼
   NoneBot2（事件路由 + 插件）         ← 本项目主体
              │  HTTPS
              ▼
   DeepSeek API（OpenAI 兼容）        ← 稳定
```

**设计原则**：换协议端 = 改一行 `.env`，业务代码零改动。
具体做法是**只用 OneBot v11 标准 action**，不碰任何协议端私有扩展。

---

## 项目状态

| 阶段 | 内容 | 状态 |
|---|---|---|
| **Phase 0** | QQ 环境锁定：备份、封锁热更新、版本台账 | ✅ 完成 |
| **Phase 0.5** | 协议端验证：找到能收发群消息的 OneBot v11 端点 | 🔄 进行中 |
| Phase 1 | DeepSeek 客户端（`AsyncOpenAI` + 重试 + usage） | ⬜ 待开始 |
| Phase 2 | 对话 MVP（@ 触发 + 引用回复 + 群白名单） | ⬜ 待开始 |
| Phase 3 | 记忆与稳定性（多轮 / TTL / 并发锁 / 限流） | ⬜ 待开始 |
| Phase 4 | 上线加固（自启 / 看门狗 / 日志） | ⬜ 待开始 |
| Phase 5 | 可选扩展（函数调用 / 图片理解 / 多人设） | ⬜ 待开始 |

### 技术选型一览

| 层 | 选择 | 理由 |
|---|---|---|
| 框架 | **NoneBot2** | 代码归自己、异步、插件生态大、无 Docker 依赖 |
| 协议端 | **待定**（优先 NapCat 4.18.x） | 上游已删库，需从镜像验证 |
| 模型 | **`deepseek-flash`**（关闭 thinking） | 便宜、快；群聊不需要长思考 |
| 部署 | 本机 Windows 10 原生 | 省掉 Docker Desktop / WSL2 |
| 触发 | 仅 `@` 与私聊 | 成本、风控、群友体验三者最优 |

为什么不用 AstrBot、为什么不用 Docker、为什么锁旧版 QQ —— 全部记录在
[docs/PLAN.md §3 决策记录](docs/PLAN.md#3-技术选型与决策记录)。

---

## 仓库结构

```text
qq_bot/
├── README.md                    # 本文件
├── .gitignore                   # 排除 vendor/ quarantine/ .env
├── docs/
│   ├── PLAN.md                  # 整体计划：定位、决策、阶段、风险
│   └── protocol-stack.md        # 协议栈版本台账：版本、备份、复检、应急
├── tools/                       # 冒烟测试等（待建）
├── plugins/                     # NoneBot2 插件（待建）
├── vendor/                      # QQ 与数据备份（2.5 GB，不入库）
└── quarantine/                  # 已拦截的强制升级包（322 MB，不入库）
```

> `vendor/` 与 `quarantine/` 已被 `.gitignore` 排除。
> **但它们才是这个项目最关键的资产**——上游仓库已删，网上教程链接正在陆续失效。

---

## 快速开始

### 前置条件

| 项 | 要求 |
|---|---|
| 操作系统 | Windows 10 / 11 x64 |
| QQ | **9.9.27-45758**（已锁定，勿升级） |
| Python | 3.10+（建议 3.11 / 3.12） |
| DeepSeek | 在 [platform.deepseek.com](https://platform.deepseek.com) 申请 API Key |

### 当前可执行的部分

协议端尚未就绪，但以下操作不依赖 QQ：

```powershell
# 按实际安装路径修改（默认在 C:\Program Files\Tencent\QQNT）
$QQNT = 'C:\Program Files\Tencent\QQNT'
$app  = Join-Path $QQNT 'versions\9.9.27-45758\resources\app'

# 1. 环境是否仍然健康（建议每周复检）
Get-ChildItem $app -Recurse -Include *.node,*.asar -Force |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 5 LastWriteTime, Name
# 期望：最新时间戳仍是 2026/3/3

# 2. 热更新是否仍被封锁
ping -n 1 qqpatch.gtimg.cn
# 期望：找不到主机

# 3. 备份是否完整（与 docs/protocol-stack.md 登记的值比对）
Get-FileHash '.\vendor\QQNT-9.9.27-45758.zip' -Algorithm SHA256
```

### 协议端跑通之后

```powershell
pip install nb-cli
nb create                # 适配器选 OneBot V11，驱动器选 FastAPI
# 配置 .env 的 PROTOCOL_WS_URL / DEEPSEEK_API_KEY
nb run
```

---

## 运行环境约束（重要）

这个项目运行在一个**被主动冻结**的环境里，几条铁律：

1. **永不点击** QQ 的"立即重启更新"
2. **永不使用** QQ 的"修复 / 检查更新"
3. 换版本只能**手动安装**镜像站的指定版本，禁止自动更新
4. 协议端只用**小号**
5. 同时只跑**一个**协议端实例

完整操作手册（复检例程、应急处理、备份清单）见
[docs/protocol-stack.md](docs/protocol-stack.md)。

---

## 风险提示

| 风险 | 说明 |
|---|---|
| **账号** | 第三方协议端本质是模拟客户端，有封号风险。务必用小号，不要绑定有价值的数据 |
| **服务端强制升级** | 腾讯可能随时拒绝 9.9.27 登录。已有完整备份，但这是**确定性会到来的**风险 |
| **协议端断供** | 上游已删库。现在下载的任何协议端都无法与上游校验，来源可信度需自行评估 |
| **文档腐化** | 社区教程链接会陆续 404。请以本仓库的台账为准 |

---

## 文档

| 文档 | 内容 |
|---|---|
| [docs/PLAN.md](docs/PLAN.md) | 整体计划：项目定位、背景事件、8 条决策记录、6 个阶段、风险登记、待决问题 |
| [docs/protocol-stack.md](docs/protocol-stack.md) | 协议栈台账：锁定版本、备份校验值、7 条铁律、复检脚本、应急流程 |
| [OneBot v11 标准](https://github.com/botuniverse/onebot-11) | 协议端与框架之间的唯一契约 |
| [NoneBot2 文档](https://nonebot.dev) | 框架与插件开发 |
| [DeepSeek API 文档](https://api-docs.deepseek.com) | 模型、定价、思考模式 |

---

## 许可

本项目以 [MIT License](LICENSE) 开源。

QQ 客户端、第三方协议端、DeepSeek API 的许可与使用条款各自独立，与本项目无关。
使用第三方协议端接入个人 QQ 号可能违反《QQ 用户协议》，并存在账号被限制的风险，
**请自行评估并承担后果**。本项目仅用于技术学习与研究。
