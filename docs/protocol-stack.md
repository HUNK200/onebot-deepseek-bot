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
| 核心时间戳 | **全部 2026/3/3**，未被热更新替换 ✅ |
| 更新通道 | `Hotupdate`（`versions\channel.json`） |
| 待应用更新 | **无**（`readyVersion=""`、`readyInstaller=""`） |
| QQ 自带回滚 | **无**（`prevVersion=""`）→ 只能靠本仓库备份 |
| 自动更新 | 已关闭（设置项） |
| 热更新封锁 | `hosts`：`qqpatch.gtimg.cn` / `qqpatch.qq.com` → `0.0.0.0`，已验证解析失败 |

### 1.1 为什么锁定这个版本

- 它**早于** 9.9.37-54395（腾讯针对第三方客户端加固的版本），躲过了"五道防线"
- 核心资源全是安装时（2026/3/3）的时间戳，**没有混合状态**，协议端适配文档里写"支持 9.9.27"对它成立

### 1.2 已知代价

- 9.9.27 比 NapCat 4.18.30 官方配套的 9.9.33-52230 **更老**，可能需要找更早的协议端版本，或手动升级 QQ
- 腾讯随时可能在服务端拒绝该版本登录（见 §5）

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

**期望**：最新时间戳仍为 `2026/3/3`。出现更晚的时间戳 → 封锁有漏。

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
2. 查当前哪个协议端声明支持哪个 QQ 版本
3. 手动安装**该协议端明确支持的最低版本**（可能是 9.9.33-52230）
4. 装完重新执行 §3 的封锁，并复检

### 5.2 症状：`versions` 里出现新版本文件夹或新 `.zip`

**含义**：更新包被重新下载了。

**处理**：
1. 立刻**关闭 QQ**
2. 把新包移到 `quarantine\`
3. 检查 `config.json` 的 `readyVersion` 是否被写过
4. 若已被写，把值改回 `""`（先备份原文件）
5. 检查 hosts 是否仍生效

### 5.3 症状：QQ 界面出现更新提示框

**处理**：直接关闭窗口，**不要点"立即更新"/"稍后"以外的任何按钮**。若无法关闭，结束 QQ 进程。

---

## 6. 协议端登记（待补充）

| 日期 | 协议端 | 版本 | 来源 | SHA256 | 支持 QQ 版本 | 冒烟 7 项 | 状态 |
|---|---|---|---|---|---|---|---|
| — | — | — | — | — | — | — | 待验证 |

### 6.1 冒烟验收记录模板

| # | 项 | 结果 | 备注 |
|---|---|---|---|
| 1 | `get_login_info` | — | |
| 2 | 收群消息 | — | |
| 3 | `send_group_msg` | — | |
| 4 | @ 段解析 | — | |
| 5 | `reply` 引用段 | — | |
| 6 | 发图片 | — | |
| 7 | 断线重连 | — | |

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

---

## 8. 待办

| # | 待办 | 原因 |
|---|---|---|
| T1 | `SHA256SUMS.txt` 重写为 UTF-8 | PowerShell 5.1 的 `Tee-Object` 默认写 UTF-16，跨工具读取会乱码 |
| T2 | 确认 `AppData\Roaming\Tencent\QQNT` 是否为空；为空则删掉那个 120 B 的空 zip | 空备份会给人"已备份"的错觉 |
| T3 | 评估是否删除 1.9 GB 的 `Tencent Files` 全量备份（`nt_qq` 已覆盖关键数据） | 节省 1.9 GB |
| T4 | 找到并登记 9.9.33-52230 安装包（作为 R1 的备选） | 服务端强制升级时的唯一出路 |
| T5 | 首次协议端验证后，补全 §6 登记表 | — |

---

## 附录：`versions\config.json` 当前快照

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

> `readyVersion` 为空 → 没有任何已"装填"的更新。这是当前安全的核心证据。
