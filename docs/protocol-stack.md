# 协议栈版本台账

> 本文件记录 **QQ 客户端 + 协议端** 的确切版本、来源与备份位置。
> 每一次变更都必须登记。协议端生态已不稳定，这张表是唯一的回滚依据。
> 最后更新：2026-12-12

> **脱敏约定**：本文件随仓库公开，**不得写入**以下内容——
> 本机用户名、绝对路径中的个人目录名、QQ 号、群号、WebUI Token、API Key、
> 任何可用于定位个人的信息。
> 需要记录真实值（备份校验、密钥位置等）时，写入 `docs/local/`（已被 `.gitignore` 排除）。
> 文中 `C:\Program Files\Tencent\QQNT` 仅为默认安装路径示例，`<用户名>`、`<QQNT_DIR>` 为占位符。

---

## 1. 当前锁定状态

| 项 | 值 |
|---|---|
| QQ 版本 | **9.9.27-45758** |
| 版本一致性 | `QQ.exe` FileVersion / ProductVersion / `package.json` 三者一致 ✅ |
| 安装形态 | NTQQ 多版本布局（`versions\<版本号>\`） |
| 安装根目录 | `<QQNT_DIR>`（默认 `C:\Program Files\Tencent\QQNT`，按实际修改） |
| 实际运行目录 | `<QQNT_DIR>\versions\9.9.27-45758\resources\app` |
| 核心原生库 | `versions\9.9.27-45758\QQNT.dll`（196.9 MB） |
| 核心 JS 资源 | `resources\app\application.asar`（24.7 MB） |
| 核心时间戳 | **全部 2026/3/3**，未被热更新替换 ✅（装机 LiteLoaderQQNT 后将变更，见 §6.2） |
| 更新通道 | `Hotupdate`（`versions\channel.json`） |
| 待应用更新 | **无**（`readyVersion=""`、`readyInstaller=""`） |
| QQ 自带回滚 | **无**（`prevVersion=""`）→ 只能靠本仓库备份 |
| 自动更新 | 已关闭（设置项） |
| 热更新封锁 | `hosts`：`qqpatch.gtimg.cn` / `qqpatch.qq.com` → `0.0.0.0`，已验证解析失败 |
| 协议端 | **LLBot (LuckyLilliaBot) v9.x** — 待验证，见 §6 |

### 1.1 为什么锁定这个版本

- 它**早于** 9.9.37-54395（腾讯针对第三方客户端加固的版本），躲过了「五道防线」
- 核心资源全是安装时（2026/3/3）的时间戳，**没有混合状态**

### 1.2 已知代价

- 9.9.27 比主流协议端面向的版本**更老**，可能不在任何工具的测试矩阵内
- 腾讯随时可能在服务端拒绝该版本登录（见 §5）

### 1.3 实测发现（重要）

| 日期 | 发现 | 影响 |
|---|---|---|
| 2026-12-12 | **修改 `resources\app\package.json` 的 `main` 后启动 QQ，报「文件已损坏」；还原后恢复正常** | **9.9.27 已具备启动时的完整性校验**（原以为仅 9.9.37 才有）。因此任何「改 QQ 文件」的注入方案都必须先绕过校验，「绕过文件校验」是**必需步骤**而非可选 |
| 2026-12-12 | LLBot 走 LiteLoaderQQNT，而 LiteLoaderQQNT 的标准安装方式就是改 `package.json` 的 `main` | 冲突点明确：**必须先打校验补丁，再改 main** |
| 2026-12-12 | 回滚（还原 `package.json` + 删除 `app_launcher\`）可完全恢复正常 | 基线可恢复，试验成本可控 |

---

## 2. 备份清单

| 文件 | 大小 | 内容 | 状态 |
|---|---|---|---|
| `vendor\QQNT-9.9.27-45758.zip` | 449 MB | 整个 QQNT 安装目录（1800 条目） | ✅ 已校验不含 9.9.38 残留 |
| `vendor\data_<用户名>_..._nt_qq.zip` | 126 MB | QQ 真正的数据（数据库 / 配置） | ✅ 关键 |
| `vendor\data_<用户名>_..._Tencent_Files.zip` | 1.9 GB | Tencent Files 全部（含接收的图片/文件） | ⚠️ 体积大，非必需 |
| `vendor\data_<用户名>_..._Roaming_Tencent_QQNT.zip` | ~120 B | 空包 | ⚠️ 见待办 T2 |
| `vendor\SHA256SUMS.txt` | — | 校验清单 | ⚠️ UTF-16 编码，见待办 T1 |
| `quarantine\9.9.27-45758-9.9.38-55173.zip` | 321.8 MB | **已拦截的强制升级包** | 🚫 禁止使用 |

### 2.1 关键校验值

```
BFC1DD65E1968BC9E5435861ED4E26AA03436268B9B8CA016670A57B65D1618F  QQNT-9.9.27-45758.zip
08ED5B5899EEB93F6BE0D70571652BF66D70CEF0A821EE91076720D40864DA0D  data..._nt_qq.zip
```

> `vendor\` 合计约 **2.5 GB**，`quarantine\` 约 **322 MB**，均**不入 git**（见 `.gitignore`）。

---

## 3. 铁律

1. **永不点击** QQ 的"立即重启更新"提示
2. **永不使用** QQ 的"修复 / 检查更新"功能
3. 需要换版本时，**手动安装**镜像站上的指定版本，禁止自动更新
4. 每周复检 `resources` 时间戳 + `versions` 目录
5. 协议端包必须先算 `SHA256` 并登记，来源不明不下发到 QQ 进程
6. 任何协议端测试只用**小号**
7. 同时只运行**一个**协议端实例，禁止两个抢同一个 QQ 登录态
8. **安装/升级 LiteLoaderQQNT 或 LLBot 前，必须先备份 QQ 安装目录并记录改动清单**（§6.2）
9. **QQ 与协议端版本必须同时锁死**，不得只升一方

---

## 4. 复检例程

### 4.1 每周：确认核心资源没被改动

```powershell
# 按实际安装路径修改（默认在 C:\Program Files\Tencent\QQNT）
$QQNT = 'C:\Program Files\Tencent\QQNT'
$app  = Join-Path $QQNT 'versions\9.9.27-45758\resources\app'
Get-ChildItem $app -Recurse -Include *.node,*.asar,package.json -Force |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 5 LastWriteTime, Name | Format-Table -AutoSize
```

**期望**：安装 LLBot 之前，最新时间戳为 `2026/3/3`；
安装之后，以 §6.2 登记的「安装时刻」为新的基线。**出现基线之外的新时间戳 → 有外部改动。**

### 4.2 每周：确认没有新的待应用更新

```powershell
$QQNT = 'C:\Program Files\Tencent\QQNT'   # 按实际安装路径修改
$v = Join-Path $QQNT 'versions'
Get-Content (Join-Path $v 'config.json') -Raw
Get-ChildItem $v -Force | Format-Table LastWriteTime, Length, Name -AutoSize
```

**期望**：`readyVersion` 仍为 `""`；目录里没有新的 `.zip`；没有新的版本号文件夹。

### 4.3 确认 hosts 封锁（不要用 nslookup，它绕过 hosts）

```powershell
[System.Net.Dns]::GetHostAddresses('qqpatch.gtimg.cn')   # 期望抛异常
ping -n 1 qqpatch.gtimg.cn                                # 期望：找不到主机
Resolve-DnsName qq.com -ErrorAction SilentlyContinue | Select-Object -First 2 Name, IPAddress  # 对照组：应正常
```

---

## 5. 应急处理

### 5.1 症状：QQ 提示「当前版本过低，请升级」

**含义**：腾讯在服务端拒绝 9.9.27 登录。这是最坏情况。

**处理顺序**：
1. **不要**点 QQ 的升级按钮（会直接跳到 9.9.38+）
2. 查当前协议端声明支持哪个 QQ 版本
3. 手动安装**该协议端明确支持的最低版本**（很可能是 9.9.33-52230）
4. 装完重新执行 §3 的封锁与 §6.2 的登记

### 5.2 症状：`versions` 里出现新版本文件夹或新 `.zip`

1. 立刻**关闭 QQ**
2. 把新包移到 `quarantine\`
3. 检查 `config.json` 的 `readyVersion` 是否被写过
4. 若已被写，改回 `""`（先备份原文件）
5. 检查 hosts 是否仍生效

### 5.3 症状：QQ 界面出现更新提示框

直接关闭窗口，**不要点「立即更新」**。若无法关闭，结束 QQ 进程。

### 5.4 症状：装了 LiteLoaderQQNT 后 QQ 打不开 / 报文件损坏

1. 用 `vendor\QQNT-9.9.27-45758.zip` 还原安装目录
2. 检查 QQ 是否被升级到新版本（`(Get-Item $QQNT\QQ.exe).VersionInfo`）
3. 若版本已变 → 走 §5.1

---

## 6. 协议端登记

| 日期 | 协议端 | 版本 | 来源 | SHA256 | 支持 QQ 版本 | 冒烟 7 项 | 状态 |
|---|---|---|---|---|---|---|---|
| 2026-12-12 | **NeroNet** | **2.2.2** | `RinkaSK/NeroNet` · 自定义许可 | `d39d0bda…8eebf7`（官方 SHA256SUMS） | ✅ **9.9.27-45758**（首次启动自动识别成功） | **5/7**：登录信息 / 收群消息 / 发消息 / @ 段 / reply 段 ✅（**已用主号 @ 小号，走真实 `post_type=message` 路径验证**）；图片、断线重连待测 | 🟢 **在用**（机器人 = 小号，`reportSelfMessage=false`） |
| 2026-12-12 | LLBot (LuckyLilliaBot) | v9.0.13 | `LuckyLilliaDev/LuckyLilliaBot` · GPL-2.0 | 包已下载未入库 | 未验证 | 未测 | ⏸ 挂起（NTQQ 插件需 Auth Token + 人工审核） |

### 6.1 冒烟验收记录

| # | 项 | 结果 | 备注 |
|---|---|---|---|
| 1 | `get_login_info` | — | |
| 2 | 收群消息 | — | |
| 3 | `send_group_msg` | — | |
| 4 | @ 段解析 | — | |
| 5 | `reply` 引用段 | — | |
| 6 | 发图片 | — | |
| 7 | 断线重连 | — | |

### 6.2 LLBot / LiteLoaderQQNT 改动清单（已登记）

> ⚠️ LiteLoaderQQNT 会**修改 QQ 安装目录**，导致 §1 中「全部文件 2026/3/3」的基线失效。
> 安装前必须整目录备份；安装后逐项登记被改动的文件，以便一键还原。
> 详细步骤与实测记录见 [llbot-setup.md](./llbot-setup.md)。

| 项 | 值 |
|---|---|
| 安装时刻 | 2026-12-12 15:10 |
| LiteLoaderQQNT | **1.4.1**（MIT） |
| 安装目录 | `<仓库路径>\LLQQNT` |
| 插件目录 | `<仓库路径>\LLQQNT\plugins\`（由 LiteLoader 自动创建） |
| LLBot 版本 | 待填（阶段 D） |
| 补丁工具 | `QQNTPatcher.exe`（自报签名 `QQNT Patcher · By sysR@M`） |
| 补丁 · `QQNT.dll` | `<VER>\QQNT.dll` @ `0x004D1BC7`；`A7FDBCA3…` → `C866B863…` |
| 补丁 · `wrapper.node` | `<APP>\wrapper.node` @ `0x0344E845`；`586F2284…` → `28ED18D7…` |
| 未打补丁 | `QQ.exe`（`Sig not Found`） |
| 新增文件 | `<APP>\app_launcher\LiteLoader.js`（一行 `require`） |
| 修改文件 | `<APP>\package.json` 的 `main` → `./app_launcher/LiteLoader.js` |
| 原始文件备份 | `vendor\qqnt-orig\`（`QQNT.dll` / `wrapper.node` / `package.json`） |
| 还原方法 | 见 [llbot-setup.md §8 回滚](./llbot-setup.md#8-回滚) |

> ⚠️ LLBot 的 WebUI Token、配置里的账号信息属于敏感数据，**不得粘贴到本文件**。

---

## 7. 变更记录

| 日期 | 动作 | 结果 |
|---|---|---|
| 2026-12-12 | 定位安装结构，确认为 NTQQ 多版本布局 | ✅ |
| 2026-12-12 | 确认核心资源全部为 2026/3/3，无热更新污染 | ✅ |
| 2026-12-12 | 发现并隔离升级包 `9.9.27-45758-9.9.38-55173.zip` | ✅ |
| 2026-12-12 | hosts 封锁 `qqpatch.gtimg.cn`，验证解析失败 | ✅ |
| 2026-12-12 | 备份安装目录（449 MB，1800 条目，已校验干净） | ✅ |
| 2026-12-12 | 备份用户数据 3 份 | ⚠️ 见 T1 / T2 |
| 2026-12-12 | 确认无腾讯更新计划任务 / 无更新进程 | ✅ |
| 2026-12-12 | **选定协议端：LLBot（ADR-009，见 PLAN）** | ✅ |
| 2026-12-12 | 待办：查证 LLBot 对 9.9.27 的支持、备份后将改动文件登记到 §6.2 | ⏳ |

---

## 8. 待办

| # | 待办 | 原因 |
|---|---|---|
| T1 | `SHA256SUMS.txt` 重写为 UTF-8 | PowerShell 5.1 的 `Tee-Object` 默认写 UTF-16 |
| T2 | 确认 `AppData\Roaming\Tencent\QQNT` 是否为空；为空则删掉 120 B 空 zip | 空备份会给人「已备份」的错觉 |
| T3 | 评估是否删除 1.9 GB 的 `Tencent Files` 全量备份（`nt_qq` 已覆盖关键数据） | 节省 1.9 GB |
| T4 | 找到并登记 9.9.33-52230 安装包（作为 R1 的备选） | 服务端强制升级时的唯一出路 |
| T5 | **查证 LLBot v9.x 是否支持 9.9.27-45758** | Phase 0.5 第一门槛 |
| T6 | **安装 LiteLoaderQQNT 前整目录备份，安装后填写 §6.2** | 会破坏 §1 基线 |
| T7 | 首次冒烟测试后补全 §6.1 | — |

---

## 附录 A：`versions\config.json` 当前快照

```json
{
  "baseVersion": "9.9.27-45758",
  "curVersion": "9.9.27-45758",
  "prevVersion": "",
  "onErrorVersions": [],
  "buildId": "45758",
  "unzipRetryCount": 0,
  "readyVersion": "",
  "readyInstaller": ""
}
```

> `readyVersion` 为空 → 没有任何已「装填」的更新。这是当前安全的核心证据。

## 附录 B：协议端选型记录（ADR-009 摘要）

| 候选 | 结论 | 关键理由 |
|---|---|---|
| **LLBot** | ✅ **选用** | 90 天 264 提交、42 贡献者、~4k star、GPL-2.0、OneBot 11 覆盖 100+ action、WebUI、多传输方式 |
| NeroNet | ❌ 备选 | 单人项目、仓库不足一月、**无 LICENSE**、断线不补发 |
| SnowCat 系 | ❌ 否决 | 主打 QQ 9.9.37，与本机 9.9.27 不匹配；仓库曾归档；6 个来源不明 fork |
| NapCat 旧版镜像 | ❌ 兜底 | 已删库，冻结不可更新 |
| SnowLuma | ❌ 不可用 | 仓库 404 |
