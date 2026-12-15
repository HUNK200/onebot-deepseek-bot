# QQ 群 AI 机器人

基于 **DeepSeek** 的 QQ 群聊机器人：群友 `@机器人` 时，由大模型生成回复。

```text
@bot 今天适合洗车吗
→ bot  （引用回复）今天多云转晴，风力 3 级，适合洗车。不过傍晚可能有雨，建议早点去。
```

> ## 当前状态：⏸ **暂停（账号被腾讯风控）**
>
> **功能已全部跑通**：QQ 9.9.27 接入 → OneBot v11 → NoneBot2 → DeepSeek，
> 群内 `@机器人` 实测通过，51 项单测全绿。
>
> **但这条路被账号风控终止了**：机器人小号在运行数小时内被判定异常，
> 进程被反复强制结束，最终要求身份审核。换号只能延后，治不了根 ——
> 详见 [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) 的 **B2**。
>
> 下一步候选：**转 QQ 官方机器人平台**（合规、不会因第三方客户端被封，
> 代价是需要认证与能力受限），评估清单见
> [docs/qq-official-bot.md](docs/qq-official-bot.md)。
>
> 好消息：DeepSeek 客户端 / 记忆 / 限流 / 人设这些代码与平台无关，可原样复用。

---

## 架构

三层，只有中间那层是「消耗品」：

```text
        QQ 群 / 私聊
              │  QQ 私有协议
              ▼
   QQ 9.9.27-45758（官方客户端，已绕过完整性校验）
              │  注入
              ▼
   NeroNet 2.2.2                        ← 会变的一层，可替换
   OneBot v11 · 正向 WS 127.0.0.1:3001
              │  WebSocket
              ▼
   NoneBot2（事件路由 + 插件）           ← 本项目主体
              │  HTTPS
              ▼
   DeepSeek API（deepseek-flash）
```

**设计原则**：换协议端 = 改一行 `.env`，业务代码零改动。
前提是**只用 OneBot v11 标准 action**，不碰任何协议端私有扩展。

---

## 项目状态

| 阶段 | 内容 | 状态 |
|---|---|---|
| **Phase 0** | QQ 环境锁定：备份、封锁热更新、绕过完整性校验 | ✅ 完成 |
| **Phase 0.5** | **NeroNet 接入**：解压 → 自动识别 QQ → OneBot 收发验证 | ✅ 完成<br>小号实测：真实 `post_type=message` 路径通过<br>详见 [docs/qq-connect.md](docs/qq-connect.md) |
| **Phase 1** | DeepSeek 客户端（`AsyncOpenAI` + 重试 + usage） | ✅ 完成 + 真机验证 |
| **Phase 2** | 对话 MVP（@ 触发 + 引用回复 + 群白名单） | ✅ 完成 + 群内实测通过 |
| **Phase 3** | 记忆与稳定性（多轮 / TTL / 并发锁 / 限流） | ✅ 完成（38 项单测） |
| Phase 4 | 上线加固（自启 / 看门狗 / 日志） | ⬜ 下一步 |
| Phase 5 | 可选扩展（函数调用 / 图片理解 / 多人设） | ⬜ |

### 技术选型一览

| 层 | 选择 | 理由 |
|---|---|---|
| 框架 | **NoneBot2** | 代码归自己、异步、插件生态大、无 Docker 依赖 |
| 协议端 | **NeroNet 2.2.2** | 挂接已登录 QQ，**不需要 token、不需要审核**；解压即用；自带 SHA256 校验 |
| 模型 | **`deepseek-flash`**（关闭 thinking） | 便宜、快；群聊不需要长思考 |
| 部署 | 本机 Windows 10 原生 | 省掉 Docker Desktop / WSL2 |
| 触发 | 仅 `@` 与私聊 | 成本、风控、群友体验三者最优 |

选型对比与被否决方案（LLBot / NapCat / SnowLuma / SnowCat / AstrBot）见
[docs/PLAN.md §3.2 ADR](docs/PLAN.md#32-决策记录adr)。

---

## 仓库结构

```text
qq_bot/
├── README.md                    # 本文件
├── .gitignore                   # 排除 vendor/ quarantine/ NeroNet/ LLQQNT/ .env
├── docs/
│   ├── PLAN.md                  # 整体计划：定位、决策、阶段、风险
│   ├── protocol-stack.md        # 协议栈版本台账：版本、备份、复检、应急
│   ├── neronet-setup.md         # NeroNet 接入实录（本次实测）
│   └── llbot-setup.md           # LLBot 接入实录（已挂起，留作参考）
├── tools/
│   └── smoke_onebot.py          # 协议端冒烟测试（跨实现通用）
├── vendor/                      # QQ 与数据备份（2.5 GB，不入库）
├── quarantine/                  # 已拦截的强制升级包（322 MB，不入库）
├── NeroNet/                     # 协议端（含 QQ 号，不入库）
└── LLQQNT/                      # LiteLoaderQQNT（已不需要，保留）
```

> `vendor/`、`quarantine/`、`NeroNet/`、`LLQQNT/` 均被 `.gitignore` 排除。
> **`vendor/` 才是这个项目最关键的资产**——上游仓库已删，网上教程链接正在失效。

---

## 快速开始

### 前置条件

| 项 | 要求 |
|---|---|
| 操作系统 | Windows 10 / 11 x64 |
| QQ | **9.9.27-45758**（已锁定，勿升级） |
| Python | 3.10+（建议 3.11 / 3.12） |
| DeepSeek | 在 [platform.deepseek.com](https://platform.deepseek.com) 申请 API Key |

### 协议端（已完成，需要时会用到）

```powershell
# 启动 / 停止
& "NeroNet\app\NeroNet-2.2.2-win-x64-with-node\start.bat"
& "NeroNet\app\NeroNet-2.2.2-win-x64-with-node\stop.bat"
```

| 服务 | 地址 |
|---|---|
| 正向 WebSocket（本项目用） | `ws://127.0.0.1:3001` |
| HTTP | `http://127.0.0.1:3000` |
| 管理界面 | `http://127.0.0.1:5099` |
| 状态页 | `http://127.0.0.1:5100/status` |

### 验证协议端

```powershell
pip install websockets
cd <REPO>
python tools\smoke_onebot.py --ws ws://127.0.0.1:3001 `
    --token-json "NeroNet/app/*/data/config/onebot_*.json" --probe
```

期望：

```text
[1/3] get_version_info   {'app_name': 'NeroNet', 'app_version': '2.2.2', 'protocol_version': 'v11'}
[2/3] get_login_info     登录账号: <QQ号>  昵称: <昵称>
[3/3] get_status         {'online': True, 'good': True}
探测结果: 通过 ✅
```

### NoneBot2 侧（下一步）

```powershell
pip install nb-cli
nb create                # 适配器选 OneBot V11，驱动器选 FastAPI
```

`.env` 关键项：

```dotenv
DRIVER=~fastapi+~websockets
ONEBOT_WS_URLS=["ws://127.0.0.1:3001"]
ONEBOT_ACCESS_TOKEN=<NeroNet 管理界面里的 token>
DEEPSEEK_API_KEY=<你的 key>
```

---

## 运行环境约束（重要）

1. **永不点击** QQ 的「立即重启更新」
2. **永不使用** QQ 的「修复 / 检查更新」（会覆盖校验补丁）
3. 换版本只能**手动安装**镜像站指定版本，禁止自动更新
4. 协议端只用**小号**
5. 同时只跑**一个**协议端实例

完整操作手册见 [docs/protocol-stack.md](docs/protocol-stack.md)。

---

## 风险提示

| 风险 | 说明 |
|---|---|
| **账号** | 第三方协议端本质是模拟客户端，有封号风险。务必用小号 |
| **服务端强制升级** | 腾讯可能随时拒绝 9.9.27 登录。已有完整备份，但这是**确定性会到来的**风险 |
| **协议端来源** | 上游删库后，任何下载都无法与上游校验。NeroNet 提供官方 SHA256，务必核对 |
| **许可** | NeroNet 使用自定义许可（非 OSI），本项目为 MIT，二者独立 |
| **文档腐化** | 社区教程链接会陆续 404。请以本仓库台账为准 |

---

## 文档

| 文档 | 内容 |
|---|---|
| [docs/PLAN.md](docs/PLAN.md) | 整体计划：定位、背景事件、ADR、阶段、风险、待决问题 |
| [docs/protocol-stack.md](docs/protocol-stack.md) | 协议栈台账：锁定版本、备份校验值、铁律、复检脚本、应急流程 |
| [docs/qq-connect.md](docs/qq-connect.md) | **把 QQ 接上：完整流程**（锁定版本 → 绕过校验 → NeroNet → 验证 → 换小号） |
| [docs/config.md](docs/config.md) | **参数手册**：限流 / 额度 / 记忆 / 输出，含三套预设与校验规则 |
| [docs/RETRO.md](docs/RETRO.md) | **复盘与技术栈**：复盘流程、坑表、技术栈清单、学习路线 |
| [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) | **已知问题**：睡眠中断、QQ 进程周期性消失（未定位）及其诊断脚本 |
| [docs/local-dev.md](docs/local-dev.md) | **本地开发与测试**：不接 QQ 也能开发（本地对话 CLI / 假 OneBot 协议端） |
| [docs/runbook.md](docs/runbook.md) | **运维手册（本地版）**：启动方式 / 日志位置 / 看门狗 / 排障表 |
| [docs/neronet-setup.md](docs/neronet-setup.md) | NeroNet 接入实录：校验、启动、OneBot 配置、三个坑 |
| [docs/llbot-setup.md](docs/llbot-setup.md) | LLBot 接入实录（挂起中：需要 Auth Token 审核） |
| [OneBot v11 标准](https://github.com/botuniverse/onebot-11) | 协议端与框架之间的唯一契约 |
| [NoneBot2 文档](https://nonebot.dev) | 框架与插件开发 |
| [DeepSeek API 文档](https://api-docs.deepseek.com) | 模型、定价、思考模式 |

---

## 许可

本项目以 [MIT License](LICENSE) 开源。

QQ 客户端、NeroNet、DeepSeek API 的许可与使用条款各自独立，与本项目无关。
使用第三方协议端接入个人 QQ 号可能违反《QQ 用户协议》，并存在账号被限制的风险，
**请自行评估并承担后果**。本项目仅用于技术学习与研究。
