# NeroNet 接入实录与操作手册

> 本文是**本机实测记录**，不是官方文档。所有命令都在下列环境中验证过。
> 环境：Windows 10 x64 · QQ **9.9.27-45758** · **NeroNet 2.2.2**
> 最后更新：2026-12-12

## 状态

| 阶段 | 内容 | 状态 |
|---|---|---|
| A | 下载与校验 | ✅ |
| B | 解压与启动 | ✅ |
| C | QQ 接入（自动识别版本） | ✅ |
| D | OneBot v11 探测 | ✅ |
| E | 群消息收发（含 @ 段、reply 段） | ✅ |
| F | 图片 / 断线重连 | ⬜ 待测 |

```text
QQ 9.9.27-45758（已绕过完整性校验）
   │  注入
   ▼
NeroNet 2.2.2
   ├ 正向 WS  127.0.0.1:3001   ← 本项目使用
   ├ HTTP     127.0.0.1:3000
   ├ 管理界面 127.0.0.1:5099
   └ 状态页   127.0.0.1:5100/status
   ▼
NoneBot2 → DeepSeek
```

---

## 1. 为什么选 NeroNet

| 候选 | 结论 | 关键理由 |
|---|---|---|
| **NeroNet 2.2.2** | ✅ **选用** | 挂接已登录 QQ，**不需要 token、不需要审核**；解压即用；自带 SHA256SUMS 并在启动时自校验；提供 `SHA256SUMS.txt.minisig` |
| LLBot 9.0.13 | ⏸ 挂起 | 已从 LiteLoader 插件变为独立平台；NTQQ 能力在 `plugin-nt-protocol` 里，而它**两种登录模式（direct / native）都需要 luckylillia.com 的 Auth Token + 人工审核** |
| NapCat | ❌ | 已删库 |
| SnowLuma | ❌ | 仓库 404 |
| SnowCat | ❌ | 主打 9.9.37，与本机 9.9.27 不匹配；已归档 |

> NeroNet 自带自定义许可（`LICENSE` / `EULA.md` / `PRIVACY.md`），非标准 OSI 许可，使用前应自行阅读。

---

## 2. 下载与校验

| 文件 | 大小 | 说明 |
|---|---|---|
| `NeroNet-2.2.2-win-x64-with-node.zip` | 38.5 MB | **推荐**，自带 Node.js 24.22.1 |
| `NeroNet-2.2.2-win-x64.zip` | 4.4 MB | 需自备 Node.js 24 x64 |
| `SHA256SUMS.txt` | 1 KB | 官方校验和 |

**官方 SHA256（win-x64-with-node）**：

```
d39d0bdaa49e089837406ec2a0a8e3c5be64caaeb4a96b1ff48c7914198eebf7
```

```powershell
# 下载后必须校验
Get-FileHash .\NeroNet.zip -Algorithm SHA256
```

> GitHub 直连较慢时可用镜像（如 `https://ghfast.top/https://github.com/...`），
> 但**务必用上面的官方 SHA256 校验**——镜像只影响下载速度，哈希一致即内容未被篡改。

---

## 3. 解压与启动

```powershell
# 解压到位（路径不要有中文/空格）
Expand-Archive NeroNet.zip -DestinationPath E:\Other_Project\qq_bot\NeroNet\app
```

| 项 | 说明 |
|---|---|
| 启动 | 双击 `start.bat` |
| 停止 | `stop.bat`（QQ 继续运行，下次启动直接接入） |
| 解压位置 | **放在仅当前账户可写的位置**（它首次启动会把 `data` 设为仅当前用户可访问） |
| 前置 | QQ 可以先启动也可以后启动，NeroNet 会等并自动接入 |

**首次启动会看到**：

```text
正在识别当前 QQ。第一次遇到一个 QQ 版本时需要一些时间 ...
NeroNet 已启动。状态：已就绪
  机器人 QQ 进程：<pid>（电脑上唯一运行的 QQ）
  管理界面：http://127.0.0.1:5099
  初始密码：<数据目录>\data\webui-initial-password.txt
  数据目录：<数据目录>\data
```

> 「正在识别当前 QQ」是它在适配这个 QQ 版本的内部结构。**看到「已就绪」即表示 9.9.27 被支持。**

---

## 4. 默认生成的 OneBot 服务

首次启动自动建好两个**仅监听本机**的服务：

| 类型 | 地址 | 说明 |
|---|---|---|
| HTTP | `127.0.0.1:3000` | 路径 `/` |
| **正向 WebSocket** | **`127.0.0.1:3001`** | 路径 `/`，`role: Universal` |
| 消息格式 | `array` | 默认已是数组格式 |

**访问令牌在管理界面「OneBot 配置」里查看**，也可从配置文件读：

```
<数据目录>\data\config\onebot_<机器人QQ号>.json
```

> ⚠️ 该文件名含机器人 QQ 号，**绝不能提交进公开仓库**（本仓库已在 `.gitignore` 排除 `NeroNet/`）。

### 4.1 用脚本直接读 token（避开 PowerShell 编码坑）

```powershell
cd E:\Other_Project\qq_bot
python tools\smoke_onebot.py --ws ws://127.0.0.1:3001 --token-json "NeroNet/app/*/data/config/onebot_*.json" --probe
```

**不要**用 `Get-Content ... | ConvertFrom-Json`：PowerShell 5.1 默认按 ANSI 读文件，
UTF-8 中文会被读成乱码并破坏 JSON 结构（`"#状态"` → `"#鐘舵€?`），导致解析失败。
必须加 `-Encoding UTF8`，或交给 Python 读。

---

## 5. 验收记录（2026-12-12 实测）

### 5.1 协议探测

```text
[1/3] get_version_info   {'app_name': 'NeroNet', 'app_version': '2.2.2', 'protocol_version': 'v11'}
[2/3] get_login_info     登录账号: <已登录>  昵称: 正常
[3/3] get_status         {'online': True, 'good': True}
```

### 5.2 数据读取

```text
get_group_list   61 个群
get_friend_list  143 个好友
```

### 5.3 消息收发（7 项中的 4 项）

```text
[消息] group 群=... 用户=... @=['<机器人QQ>'] （自己发的） | /echo 你好
       已发送 message_id=626701087
```

随后收到自己的回复事件，证明 **reply 引用段正确送出**：

```json
"message": [{"type":"reply","data":{"id":"626701086"}}, {"type":"text","data":{"text":"收到：你好"}}]
```

---

## 6. 三个必须知道的坑

### 6.1 `message_sent` vs `message`

| `post_type` | 含义 | 何时出现 |
|---|---|---|
| `message` | 别人发的消息 | **生产环境**（群友 @ 机器人） |
| `message_sent` | 机器人自己发的消息 | 仅在开启 `reportSelfMessage` 时 |

**自测能过 ≠ 生产能过**，两者走不同分支。生产验证需要用**另一个 QQ 号**发消息。

### 6.2 `reportSelfMessage` 默认关闭

默认 `false` → 机器人自己发的消息不上报 → 用同一账号自测时「发了但没反应」。

自测时可临时开启（改配置文件后 `stop.bat` + `start.bat`）：

```json
"networks": { "wsServers": [{ "reportSelfMessage": true }] }
```

> 生产环境建议改回 `false`。本项目插件只订阅 `MessageEvent`，不会因自身消息触发。

### 6.3 管理界面密码会被重置

若 `data\webui-initial-password.txt` 存在且从未改过密码，重启时会**重新生成并覆盖**，
日志里会有 `previous bootstrap password was never rotated; regenerated a new one`。
首次登录后应立即在「安全与访问」里改密码。

---

## 7. 日常运维

| 操作 | 命令 / 位置 |
|---|---|
| 启动 | `start.bat` |
| 停止 | `stop.bat` |
| 管理界面 | `http://127.0.0.1:5099` |
| 状态页 | `http://127.0.0.1:5100/status` |
| 配置与令牌 | 管理界面「OneBot 配置」 |
| 故障诊断 | `diagnostics.bat`（生成脱敏诊断包） |
| 日志 | `<数据目录>\data\logs\neronet-<日期>.log` |

**禁行**：不点 QQ「修复」、不重装 QQ、不让 QQ 自动更新、协议端只用小号。

---

## 8. 换回其他协议端

NeroNet 只是「会变的那一层」。换掉它时只需改 NoneBot2 的一行配置：

```dotenv
PROTOCOL_WS_URL=ws://127.0.0.1:3001
PROTOCOL_TOKEN=<新的 token>
```

业务代码零改动的前提是：**只用 OneBot v11 标准 action，不用任何协议端私有扩展。**
