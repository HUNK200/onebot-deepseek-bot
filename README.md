# QQ 群 AI 机器人

基于 **DeepSeek** 的 QQ 群聊机器人：群友 `@机器人` 时，由大模型生成回复。

```text
@bot 今天适合洗车吗
→ bot  （引用回复）今天多云转晴，风力 3 级，适合洗车。不过傍晚可能有雨，建议早点去。
```

> ## ⚠️ 当前状态：**还不能用**
>
> **Phase 0 已完成**（QQ 侧环境锁定），**Phase 0.5 进行中**（LLBot 接入验证）。
>
> 2026 年 11 月，QQ 协议端生态发生重大变动：NapCat 删库、SnowLuma 仓库 404、
> 腾讯向旧版客户端推送强制升级包。本项目因此采用「协议端可插拔 + 旧版 QQ 冻结」
> 的架构，并选定 **LLBot (LuckyLilliaBot)** 作为协议端。
> **在 LLBot 跑通之前，本仓库只有文档和备份。**
>
> 完整背景、决策记录与阶段计划见 [docs/PLAN.md](docs/PLAN.md)。

---

## 架构

三层，只有中间那一层是「消耗品」：

```text
        QQ 群 / 私聊
              │
              ▼
   LLBot（LuckyLilliaBot）            ← 会变的一层，可替换
   LiteLoaderQQNT 插件 · OneBot v11 · GPL-2.0
              │  WebSocket
              ▼
   NoneBot2（事件路由 + 插件）         ← 本项目主体
              │  HTTPS
              ▼
   DeepSeek API（OpenAI 兼容）        ← 稳定
```

**设计原则**：换协议端 = 改一行 `.env`，业务代码零改动。
具体做法是**只用 OneBot v11 标准 action**，不碰任何协议端私有扩展（包括 LLBot 自己的 `llonebot` 扩展 action）。

---

## 项目状态

| 阶段 | 内容 | 状态 |
|---|---|---|
| **Phase 0** | QQ 环境锁定：备份、封锁热更新、版本台账 | ✅ 完成 |
| **Phase 0.5** | **LLBot 接入验证**：LiteLoaderQQNT + 插件 + 冒烟 7 项 | 🔄 进行中<br>校验补丁 ✅ · LiteLoader ✅ · 详见 [docs/llbot-setup.md](docs/llbot-setup.md) |
| Phase 1 | DeepSeek 客户端（`AsyncOpenAI` + 重试 + usage） | ⬜ 待开始 |
| Phase 2 | 对话 MVP（@ 触发 + 引用回复 + 群白名单） | ⬜ 待开始 |
| Phase 3 | 记忆与稳定性（多轮 / TTL / 并发锁 / 限流） | ⬜ 待开始 |
| Phase 4 | 上线加固（自启 / 看门狗 / 日志） | ⬜ 待开始 |
| Phase 5 | 可选扩展（函数调用 / 图片理解 / 多人设） | ⬜ 待开始 |

### 技术选型一览

| 层 | 选择 | 理由 |
|---|---|---|
| 框架 | **NoneBot2** | 代码归自己、异步、插件生态大、无 Docker 依赖 |
| 协议端 | **LLBot (LuckyLilliaBot) v9.x** | 唯一活跃维护的实现：90 天 264 次提交、42 贡献者、OneBot 11 覆盖 100+ action、有 WebUI。**GPL-2.0** |
| 模型 | **`deepseek-flash`**（关闭 thinking） | 便宜、快；群聊不需要长思考 |
| 部署 | 本机 Windows 10 原生 | 省掉 Docker Desktop / WSL2 |
| 触发 | 仅 `@` 与私聊 | 成本、风控、群友体验三者最优 |

选型对比与被否决方案（NeroNet / SnowCat / NapCat 镜像）见
[docs/PLAN.md §3.2 ADR-009](docs/PLAN.md#32-决策记录adr)。

---

## 仓库结构

```text
qq_bot/
├── README.md                    # 本文件
├── .gitignore                   # 排除 vendor/ quarantine/ docs/local/ .env
├── docs/
│   ├── PLAN.md                  # 整体计划：定位、决策、阶段、风险
│   └── protocol-stack.md        # 协议栈版本台账：版本、备份、复检、应急
├── tools/                       # 冒烟测试等（待建）
├── plugins/                     # NoneBot2 插件（待建）
├── vendor/                      # QQ 与数据备份（2.5 GB，不入库）
└── quarantine/                  # 已拦截的强制升级包（322 MB，不入库）
```

> `vendor/` 与 `quarantine/` 已被 `.gitignore` 排除。
> **但它们才是这个项目最关键的资产**——NapCat / SnowLuma 上游已删库，网上教程链接正在陆续失效。

---

## 快速开始

### 前置条件

| 项 | 要求 |
|---|---|
| 操作系统 | Windows 10 / 11 x64 |
| QQ | **9.9.27-45758**（已锁定，勿升级）；需为**原版、未装其他插件** |
| Python | 3.10+（建议 3.11 / 3.12） |
| DeepSeek | 在 [platform.deepseek.com](https://platform.deepseek.com) 申请 API Key |
| LLBot | v9.x，需配 **LiteLoaderQQNT** |

### 当前可执行的部分（不依赖 QQ）

```powershell
# 按实际安装路径修改（默认在 C:\Program Files\Tencent\QQNT）
$QQNT = 'C:\Program Files\Tencent\QQNT'
$app  = Join-Path $QQNT 'versions\9.9.27-45758\resources\app'

# 1. 环境是否仍然健康（建议每周复检）
Get-ChildItem $app -Recurse -Include *.node,*.asar -Force |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 5 LastWriteTime, Name
# 期望：最新时间戳仍是 2026/3/3
# 注意：装完 LiteLoaderQQNT 后这条基线会失效，届时以台账 §6.2 的改动清单为准

# 2. 热更新是否仍被封锁
ping -n 1 qqpatch.gtimg.cn
# 期望：找不到主机

# 3. 备份是否完整（与 docs/protocol-stack.md 登记的值比对）
Get-FileHash '.\vendor\QQNT-9.9.27-45758.zip' -Algorithm SHA256
```

### LLBot 接入（Phase 0.5，进行中）

> ⚠️ 第 1 步是**硬门槛**，不通过就别往下做。

| # | 步骤 | 说明 |
|---|---|---|
| 1 | **查版本支持** | 在 LLBot 文档 / release 说明里确认是否支持 `9.9.27-45758`。v9.x 面向较新 NTQQ，**此项尚未确认** |
| 2 | **备份 QQ 目录** | LiteLoaderQQNT 会修改 QQ 安装目录，先整目录备份并记录改动清单 |
| 3 | 安装 **LiteLoaderQQNT** | 插件加载器，按官方文档 |
| 4 | 安装 **LLBot 插件** | 放入 LiteLoaderQQNT 的 plugins 目录 |
| 5 | 配置 **OneBot 11** | 打开 `http://localhost:3080`；启用正向 WS（默认 3001）、设置 Token、**消息格式必须 `array`** |
| 6 | 跑**冒烟 7 项** | 见 [docs/PLAN.md §4.2](docs/PLAN.md#42-冒烟验收-7-项任何协议端通用) |

详细步骤、风险与降级路径见 [docs/PLAN.md §4 阶段计划](docs/PLAN.md#4-阶段计划)。

### NoneBot2 侧（协议端跑通之后）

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
6. **LLBot 与 QQ 版本都要锁死**，不盲目升级任何一方

完整操作手册（复检例程、应急处理、备份清单）见
[docs/protocol-stack.md](docs/protocol-stack.md)。

---

## 风险提示

| 风险 | 说明 |
|---|---|
| **账号** | 第三方协议端本质是模拟客户端，有封号风险。务必用小号，不要绑定有价值的数据 |
| **服务端强制升级** | 腾讯可能随时拒绝 9.9.27 登录。已有完整备份，但这是**确定性会到来的**风险 |
| **版本不匹配** | LLBot v9.x 可能不支持 QQ 9.9.27。不通过则按 PLAN §4.4 降级（NeroNet / 升到 9.9.33） |
| **基线被改动** | LiteLoaderQQNT 必然修改 QQ 安装目录，会破坏「全部文件 2026/3/3」这条基线，需重新登记 |
| **许可** | LLBot 为 **GPL-2.0**；本项目为 MIT。二者独立，若分发修改版 LLBot 需遵守 GPL |
| **文档腐化** | 社区教程链接会陆续 404。请以本仓库的台账为准 |

---

## 文档

| 文档 | 内容 |
|---|---|
| [docs/PLAN.md](docs/PLAN.md) | 整体计划：项目定位、背景事件、9 条决策记录、6 个阶段、风险登记、待决问题 |
| [docs/protocol-stack.md](docs/protocol-stack.md) | 协议栈台账：锁定版本、备份校验值、铁律、复检脚本、应急流程、协议端登记 |
| [LLBot 文档](https://luckylillia.com) | 安装、配置、API 列表 |
| [OneBot v11 标准](https://github.com/botuniverse/onebot-11) | 协议端与框架之间的唯一契约 |
| [NoneBot2 文档](https://nonebot.dev) | 框架与插件开发 |
| [DeepSeek API 文档](https://api-docs.deepseek.com) | 模型、定价、思考模式 |

---

## 许可

本项目以 [MIT License](LICENSE) 开源。

QQ 客户端、第三方协议端（LLBot 为 GPL-2.0）、DeepSeek API 的许可与使用条款各自独立，
与本项目无关。使用第三方协议端接入个人 QQ 号可能违反《QQ 用户协议》，并存在账号被
限制的风险，**请自行评估并承担后果**。本项目仅用于技术学习与研究。
