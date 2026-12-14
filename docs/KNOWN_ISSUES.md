# 已知问题

> 记录**已复现但原因未完全查清**的缺陷。
> 每条都要写：现象 → 证据 → 判断 → 处置 → 状态。
> 最后更新：2026-12-12

---

## B1：电脑睡眠导致服务中断

| 项 | 内容 |
|---|---|
| 现象 | 机器睡眠后，机器人不再响应；唤醒后有时能自己恢复，有时不能 |
| 影响 | 高 —— 等于"随机宕机" |
| 状态 | 🟡 已定位，可规避 |

### 证据

```
powercfg /q SCHEME_CURRENT SUB_SLEEP STANDBYIDLE

  当前交流电源设置索引: 0x00000000   ← 交流电：0 秒 = 永不睡眠 ✅
  当前直流电源设置索引: 0x00000384   ← 电池：0x384 = 900 秒 = 15 分钟 ❌
```

另外还有独立的两项：

| 项 | 含义 | 当前 |
|---|---|---|
| `STANDBYIDLE` | 睡眠 | AC 从不 / **DC 15 分钟** |
| `HIBERNATEIDLE` | 休眠 | 需单独查 |

### 判断

- 插着电源时**本来就不会进睡眠**，所以 B1 如果发生在台式机/常插电的机器上，多半是**手动睡眠**或**合盖**造成的
- 笔记本用电池时会 15 分钟睡眠

### 处置（一次性锁死）

```powershell
# 交流电 + 电池都设为永不睡眠/休眠
powercfg /change standby-timeout-ac 0
powercfg /change standby-timeout-dc 0
powercfg /change hibernate-timeout-ac 0
powercfg /change hibernate-timeout-dc 0

# 显示器可以关（不影响进程），硬盘别关
powercfg /change monitor-timeout-ac 20
powercfg /change monitor-timeout-dc 10
powercfg /change disk-timeout-ac 0
powercfg /change disk-timeout-dc 0
```

**如果是笔记本**：

```powershell
# 合盖不睡眠（只关屏）
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
powercfg /setdcvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
powercfg /setactive SCHEME_CURRENT
```

### 残留风险

即使不睡眠，**网络切换/断网**仍会掐断 WebSocket：

| 连接 | 断后能否自愈 |
|---|---|
| NoneBot2 → NeroNet(3001) | ✅ 适配器会自动重连 |
| NeroNet → QQ 进程 | ⚠️ 依赖注入组件，可能不自愈（需看门狗） |

---

## B2：QQ 进程周期性消失（原因未知）

| 项 | 内容 |
|---|---|
| 现象 | 运行一段时间后机器人失联；重新登录 QQ 后恢复 |
| 影响 | 致命 —— 机器人彻底停摆，且不会自愈 |
| 状态 | 🔴 **根因已确认：腾讯风控**（2026-12-12 晚，小号被要求身份审核） |

### 证据一：NeroNet 日志里的进程更替

```
15:55:34  NeroNet 接入 pid=32912
17:52:14  ❌ nativeTransportFault  reason=NERONET_NATIVE_CLOSED  pid=32912
17:52:56  NeroNet 接入 pid=14296        ← 42 秒后换了新进程
19:57:02  ❌ nativeTransportFault  reason=NERONET_NATIVE_CLOSED  pid=14296
21:01:51  NeroNet 接入 pid=42364        ← 又换了新进程
```

**间隔：约 2 小时 → 2 小时 → 1 小时。**

`NERONET_NATIVE_CLOSED` 的含义是"注入到 QQ 里的原生传输通道关闭了"，
最直接的解释就是 **QQ 进程本身结束了**。

### 证据二：不是典型崩溃

`应用日志里没有 QQ.exe 的 1000/1001 事件`（同期崩溃的是 `Wow.exe`、`explorer.exe`、`QQNTPatcher.exe`），
也没有找到 `.dmp` 转储文件。

> 如果是未捕获异常崩溃，通常会在 Application 日志留下 Event ID 1000 并带 faulting module。
> **没有 → 更可能是"被正常结束"而不是"崩了"。**

### 证据三：当前存在两个 QQ 主进程

```
主进程 28968（父 31252）启动 15:57:18  398 MB
  └ 子进程 ×10（其中两个是 18:38、19:44 才起来的）
主进程 42364（父 30524）启动 19:57:02  352 MB
  └ 子进程 ×5
```

### 最可能的三个假设

| # | 假设 | 支持 | 反对 |
|---|---|---|---|
| H1 | **多开/残留实例互踢**：同一机器上跑了多个 QQ，互相抢会话 | 证据三；间隔像"一个被踢→另一个起来" | QQ 通常会提示"当前账号已登录，无法重复登录" |
| H2 | **腾讯风控/会话校验**：注入被识别或会话过期，客户端自行退出 | `NERONET_NATIVE_CLOSED` 很像服务端先断 | 无 crash 日志，符合"被结束" |
| H3 | **用户手动重启**：发现机器人不响应后手动重开 QQ | 时间点集中在使用时段 | 需要你确认 |

### 证据四（关键）：只有小号受影响

用户确认：

- **没有手动重启过 QQ**
- 机器上**同时开着大号和小号**两个 QQ 客户端
- **大号一直正常，只有小号周期性退出**

这条证据把范围收窄了：出问题的不是"这台机器"或"QQ 本身"，
而是**被 NeroNet 注入的那个实例**，或者**小号这个账号**。

### 修正后的假设排序

> 上一版把「多实例互踢」排第一是错的：互踢要求**同一个号**登录两次，
> 而这里是大号 + 小号（不同账号），不会互相抢会话。

| # | 假设 | 支持 | 反驳 / 判断方法 |
|---|---|---|---|
| **H1** | **注入导致不稳定**：NeroNet 组件让那个 QQ 进程变脆弱 | 只有被注入的小号出问题，大号干净稳定 | 让 NeroNet 改注入大号，看大号是否也开始退 |
| **H2** | **小号账号质量**：新号/低活跃/未实名，风控更严 | 只有小号退；新号被处置很常见 | 换一个养过的老号当机器人 |
| **H3** | **小号在别处也登录**（手机端互踢） | 会"顶号" | **但通常进程仍在、只回登录界面**，与我们观察到的"进程消失"不符 |
| H4 | 双开共享全局资源冲突（同一份数据目录/命名管道） | 双开时才出现 | 只开小号观察是否还退 |

**关于 H3 的判据**：被顶号后 QQ 一般停留在登录页，**进程不会消失**。
我们观察到的 `NERONET_NATIVE_CLOSED` + pid 更替，更像**进程真的没了**。
所以 H3 优先级低，但仍值得花 1 分钟确认。

### 判定实验（按成本从低到高）

#### 实验 0（推荐，最决定性）：不注入，只跑小号

**为什么这个最划算**：大号和小号用的是同一个 `QQ.exe`、同一套补丁、同一台机器。
两者真正的差异只有两个 —— **账号不同**、**小号被注入**。
关掉 NeroNet 就等于去掉了"注入"这个变量，剩下的差异只有账号。

```powershell
# 1) 停掉 NeroNet（解除注入）
& "<REPO>\NeroNet\app\NeroNet-2.2.2-win-x64-with-node\stop.bat"

# 2) 关掉所有 QQ，只启动小号
Get-Process QQ,QQEX -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 3
& "C:\Program Files\Tencent\QQNT\QQ.exe"
```

然后**什么都不做，等 2~3 小时**。

| 结果 | 结论 | 下一步 |
|---|---|---|
| 小号**仍然退出** | **H2 成立：账号问题**，与协议端无关 | 换一个养过的老号 |
| 小号**稳定不掉** | **H1 成立：注入导致不稳定** | 换协议端或等 NeroNet 更新；看门狗必须做 |

> 这个实验的代价：这 2~3 小时里机器人是离线状态。
> 建议放在你不用机器人的时段（比如睡前）。

#### 实验 3（5 分钟）：查小号是否在别处登录

手机 QQ → 设置 → 账号安全 → 登录设备管理，
看小号是否有其他在线设备。有就退出它们，观察是否还退。

#### 实验 1（30 分钟准备 + 3 小时观察）：只开小号

```powershell
Get-Process QQ,QQEX -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 3
# 只启动小号，登录后让 NeroNet 接入
& "C:\Program Files\Tencent\QQNT\QQ.exe"
```

| 结果 | 说明 |
|---|---|
| 小号**仍然退** | 与双开无关 → 是 H1（注入）或 H2（账号） |
| 小号**不再退** | → H4（双开资源冲突）成立 |

#### 实验 2（2 小时，最决定性）：换大号当机器人

用大号做机器人，让 NeroNet 注入大号，观察 2 小时：

| 结果 | 结论 |
|---|---|
| 大号**也开始退** | **H1 成立** —— 是注入/协议端的问题，与账号无关 |
| 大号**不退** | **H2 成立** —— 是小号账号质量问题，换个养过的号即可 |

> 实验 2 要清 NeroNet 的 `data` 重新绑定账号（见 `qq-connect.md §6`），
> 并且之后要改回小号，成本最高，建议放在前两个之后再决定要不要做。

### 下次发生时，先抓现场（别急着重启）

**在重启之前**执行，把输出存下来：

```powershell
cd <REPO>
$ts = Get-Date -Format "yyyyMMdd-HHmmss"
$out = "docs/local/qq-exit-$ts"

# 1) 当前还有哪些 QQ 进程、各自什么时候启动的
Get-CimInstance Win32_Process -Filter "Name='QQ.exe'" |
    Select-Object ProcessId, ParentProcessId, CreationDate,
        @{n='MemMB';e={[math]::Round($_.WorkingSetSize/1MB)}} |
    Sort-Object CreationDate | Format-Table -AutoSize | Out-File "$out-process.txt"

# 2) 谁启动的它们（看父进程是不是同一个 launcher）
Get-CimInstance Win32_Process |
    Where-Object { $_.ProcessId -in (Get-Process QQ).Id -or $_.Name -match 'QQEX|launcher' } |
    Select-Object ProcessId, Name, ParentProcessId, CommandLine |
    Out-File "$out-parents.txt"

# 3) NeroNet 最近日志
Get-Content "NeroNet\app\*\data\logs\neronet-*.log" -Tail 60 |
    Out-File "$out-neronet.txt"

# 4) 系统事件（近 30 分钟）
Get-WinEvent -FilterHashtable @{
    LogName='Application'; StartTime=(Get-Date).AddMinutes(-30)
} -ErrorAction SilentlyContinue |
    Select-Object TimeCreated, Id, ProviderName, LevelDisplayName |
    Out-File "$out-events.txt"
```

### 立即缓解（三条，按优先级）

| 顺序 | 措施 | 说明 |
|---|---|---|
| 1 | **保证只有一个 QQ 实例** | 出问题时先全杀，再启动一次；别多开、别留残留窗口 |
| 2 | **看门狗**（P4） | 发现 QQ 进程消失就自动拉起 + 重接 NeroNet |
| 3 | 记录"存活时长" | 在台账里记下每次退出时间，攒够 5 次就能看出规律 |

### 目前不能排除的

- 是否与**我们打的完整性校验补丁**有关（补丁让 QQ 少了一层自检，理论上更脆弱）
- 是否与 **NeroNet 注入组件**本身有关（换协议端可对比验证）
- 是否与**小号账号质量**有关（新号异地/异常登录更易被处置）

---

### 结论（2026-12-14 更新）：**设备级风控**

腾讯报错原文：

> **设备存在外挂或者其他软件影响 QQ 正常使用**

这是**设备维度**的判定，不是账号维度：

| | 账号级风控 | **设备级风控（本次）** |
|---|---|---|
| 换号能否解决 | ✅ 能 | ❌ **不能**，同机换号照样被标记 |
| 影响范围 | 单个账号 | 这台机器上的 QQ |
| 解除方式 | 申诉 / 等冷却 | 清理第三方组件 + 等冷却 |

#### 直接原因：换协议端时没回滚 LiteLoaderQQNT

我们从 LLBot 换到 NeroNet 时，**没有清理上一套（LiteLoaderQQNT）的注入痕迹**，
导致 QQ 同时留下：

| 残留 | 为什么会被判「外挂」 |
|---|---|
| `package.json` 的 `main` → `./app_launcher/LiteLoader.js` | 每次启动都加载第三方插件加载器 |
| `app_launcher/LiteLoader.js` | 注入入口文件（唯一多出来的文件） |
| `QQNT.dll` / `wrapper.node` 被改过 | 文件与官方版本不一致 |
| 同机的 NeroNet / LLQQNT / `%TEMP%\lucky-lillia-node` | 第三方组件痕迹 |

> 这是操作疏漏：**换协议端的同时必须把上一套的注入痕迹清干净**。

#### 恢复原版 QQ（解除设备标记的第一步）

```powershell
# 管理员 PowerShell；先退出 QQ
Get-Process QQ,QQEX -ErrorAction SilentlyContinue | Stop-Process -Force

$VER = 'C:\Program Files\Tencent\QQNT\versions\9.9.27-45758'
$APP = "$VER\resources\app"
$BK  = '<REPO>\vendor'

Copy-Item "$BK\qqnt-orig\QQNT.dll"        "$VER\QQNT.dll"        -Force
Copy-Item "$BK\qqnt-orig\wrapper.node"    "$APP\wrapper.node"    -Force
Copy-Item "$BK\qqnt-app-package.json.bak" "$APP\package.json"    -Force
Remove-Item "$APP\app_launcher" -Recurse -Force

# 校验：应回到原始哈希
Get-FileHash "$VER\QQNT.dll" -Algorithm SHA256        # 期望 A7FDBCA3…
Get-FileHash "$APP\wrapper.node" -Algorithm SHA256    # 期望 586F2284…
Select-String -Path "$APP\package.json" -Pattern '"main"'
# 期望 ./application.asar/app_launcher/index.js
```

其他要清掉的第三方痕迹：

- `<REPO>\NeroNet`、`<REPO>\LLQQNT`
- `%TEMP%\lucky-lillia-node`
- hosts 里那两行 `qqpatch` 建议删掉，让 QQ 恢复正常更新
  （“停在旧版本不更新”本身也是异常信号）

**清理完不要再装任何协议端**，正常使用 QQ 几天～一周，看限制是否解除。

#### 原来的判断（保留供参考）

假设 **H2 成立**：**小号被腾讯风控处置**，最终表现为要求身份审核。

这个结果同时说明了一件更重要的事：

> **不是"新号质量差"这么简单 —— 是"注入型协议端 + 新号"的组合在数小时内就被识别了。**

判断依据回顾：

| 现象 | 对风控的解释 |
|---|---|
| 进程周期性消失、无崩溃日志 | 腾讯侧强制结束客户端，不产生本地崩溃记录 |
| 大号稳定、只有被注入的小号出事 | 风控针对的是**被注入的那个客户端会话** |
| 几小时内反复发生 | 不是随机故障，是持续检测 |
| 最终要求身份审核 | 风控处置的标准后续动作 |

**对项目的意义**：这不是看门狗能"绕过"的问题。看门狗能让机器人更快恢复，
但**恢复的是"被风控的账号"，治不了被封**。

### 三条路的权衡

| 路径 | 能否根治 | 代价 |
|---|---|---|
| 换一个养过的老号继续 | ❌ 只是延后 | 老号被封损失更大；风险仍在 |
| 做身份审核后继续 | ❌ 且风险更集中 | 真实身份绑定到违规使用的账号上；再封可能牵连同证件下的其他号 |
| **转 QQ 官方机器人平台** | ✅ 合规，不会因第三方客户端被封 | 需开发者认证；能力分级受限；不能当普通好友私聊 |

---

## B3：白名单拒绝时静默（已修复）

| 项 | 内容 |
|---|---|
| 现象 | 换到白名单外的群，机器人完全不回话，日志里也没有线索 |
| 根因 | `_group_allowed()` 用 `logger.debug` 静默 `return` |
| 修复 | 改为首次遇到时打 WARNING，带群号、当前白名单和修复方法（`bb049a7`） |
| 状态 | ✅ 已修复 |

---

## B4：单账号无法自测（已规避）

| 项 | 内容 |
|---|---|
| 现象 | 用机器人自己的号发消息，机器人不响应 |
| 根因 | `reportSelfMessage=false` 时自身消息不上报；且 `post_type` 是 `message_sent`，与 `message` 不同分支 |
| 处置 | 用第二个 QQ 号测试；或临时开 `reportSelfMessage`（自测后记得关） |
| 状态 | ✅ 已规避，文档化 |

---

## 通用诊断脚本位置

| 问题 | 先看哪里 |
|---|---|
| 机器人不回话 | `bot.py` 窗口日志 → 有没有「配置检查」「不在白名单」「触发限流」 |
| 协议端掉了 | `NeroNet\app\*\data\logs\neronet-<日期>.log` |
| QQ 掉线/退出 | 上面 B2 的抓现场脚本 |
| 模型报错 | `bot.py` 日志里的 `模型调用失败` 行 + `tools/test_deepseek.py` |
| 配置是否生效 | `python tools/show_config.py` |
