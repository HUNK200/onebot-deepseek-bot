# LLBot 接入实录与操作手册

> 本文是**本机实测记录**，不是官方文档。所有命令都在下列环境中验证过。
> 环境：Windows 10 x64 · QQ **9.9.27-45758** · LiteLoaderQQNT **1.4.1** · LLBot v9.x
> 最后更新：2026-12-12

## 状态看板

| 阶段 | 内容 | 状态 |
|---|---|---|
| A | 快照与备份 | ✅ 完成 |
| B | 打完整性校验补丁 | ✅ 完成 |
| C | 安装 LiteLoaderQQNT | ✅ 完成（QQ 正常启动，设置可见 LiteLoader） |
| D | 安装 LLBot 插件 | ⬜ 待执行 |
| E | 配置 OneBot 11 | ⬜ 待执行 |
| F | 冒烟测试 7 项 | ⬜ 待执行 |

```text
QQ 9.9.27-45758
   │  ← 阶段 B：QQNT.dll + wrapper.node 打补丁，绕过完整性校验
   │  ← 阶段 C：改 package.json 的 main → app_launcher/LiteLoader.js
   ▼
LiteLoaderQQNT 1.4.1        ← 阶段 D：插件放 <LiteLoader>\plugins\
   ▼
LLBot（OneBot v11）          ← 阶段 E：WebUI localhost:3080
   ▼
NoneBot2 → DeepSeek
```

**路径速查**

| 变量 | 含义 | 示例 |
|---|---|---|
| `<QQNT_DIR>` | QQ 安装根目录 | `C:\Program Files\Tencent\QQNT` |
| `<VER>` | 版本目录 | `<QQNT_DIR>\versions\9.9.27-45758` |
| `<APP>` | 应用目录 | `<VER>\resources\app` |
| `<LLQQNT>` | LiteLoaderQQNT 安装目录 | `<仓库路径>\LLQQNT` |

---

## 1. 为什么必须先打补丁

### 1.1 实测证据

只做 LiteLoader 的标准安装（改 `package.json` 的 `main`），**QQ 会报「文件已损坏」并拒绝启动**；还原后恢复正常。

这说明 **QQ 9.9.27 存在启动时的完整性校验**（此前误以为只有 9.9.37 才有）。

### 1.2 校验在哪两个文件里

用 `QQNTPatcher.exe` 对三个候选文件逐一试打（都在副本上试，见 §3）：

| 文件 | 结果 | 结论 |
|---|---|---|
| `QQ.exe` | `[-] Sig not Found!` | 无校验，**不需要打** |
| `<VER>\QQNT.dll` | `[+] Found at 0x004D1BC7` → `[+] Patched!` | ✅ 必须打 |
| `<APP>\wrapper.node` | `[+] Found at 0x0344E845` → `[+] Patched!` | ✅ 必须打 |

**校验是双份的，两处都要打。** 只改文件不补丁 → 必然失败。

### 1.3 补丁前后的哈希

| 文件 | 原始 SHA256 | 补丁后 SHA256 |
|---|---|---|
| `QQNT.dll` | `A7FDBCA3374BE866A8452CEADB6F928B842B5C19C0161B61054EC9E5CCB8D74A` | `C866B863AFB340F5B2B32F4799B4B66EE5E045AD7D0EA3B8E9429D62E4396406` |
| `wrapper.node` | `586F2284B2F9371826DC6E09A22EEF14ADA59DDB09760273998964B08399DA08` | `28ED18D72C5F909C218BF602B8C2CA17453D57FA5F11AD809A425FD5E910B229` |

> 哈希只对**这个 QQ 版本**有效。换版本后偏移和哈希都会变。

---

## 2. 阶段 A：快照与备份

**目的**：万一失败能一键还原。这一步不要省。

```powershell
$QQNT = 'C:\Program Files\Tencent\QQNT'
$VER  = "$QQNT\versions\9.9.27-45758"
$APP  = "$VER\resources\app"
$local = '<仓库路径>\docs\local'
New-Item -ItemType Directory -Force -Path $local | Out-Null

# 1) 全量文件清单（装完后 diff 用）
Get-ChildItem $QQNT -Recurse -File -Force -ErrorAction SilentlyContinue |
    Select-Object FullName, Length, LastWriteTime |
    Export-Csv "$local\qqnt-before-llbot.csv" -NoTypeInformation -Encoding UTF8

# 2) 单独备份将被改/被打补丁的文件
$bk = '<仓库路径>\vendor\qqnt-orig'
New-Item -ItemType Directory -Force -Path $bk | Out-Null
Copy-Item "$VER\QQNT.dll"     "$bk\QQNT.dll"     -Force
Copy-Item "$APP\wrapper.node" "$bk\wrapper.node" -Force
Copy-Item "$APP\package.json" "$bk\package.json" -Force

# 3) 记录原始哈希
Get-ChildItem $bk -File | ForEach-Object {
    "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash, $_.Name
} | Tee-Object "$bk\SHA256SUMS.txt"
```

> 前提：QQ 必须完全退出（`(Get-Process QQ).Count` 为 0），否则文件被占用。

---

## 3. 阶段 B：打补丁

### 3.1 为什么先在副本上试

`QQNTPatcher.exe` 是黑盒。直接往 196 MB 的核心 DLL 上打，风险不对称。
**先在副本上验证「它认不认识这个版本」**，再决定要不要动真文件。

```powershell
$tmp = '<仓库路径>\docs\local\patchtest'
New-Item -ItemType Directory -Force -Path $tmp | Out-Null

Copy-Item "$VER\QQNT.dll"       "$tmp\QQNT.dll"     -Force
Copy-Item "$APP\wrapper.node"   "$tmp\wrapper.node" -Force
Copy-Item "$QQNT\QQ.exe"        "$tmp\QQ.exe"       -Force

Get-ChildItem $tmp -File | Where-Object { $_.Extension -in '.dll','.node','.exe' } |
    ForEach-Object {
        "{0}  {1}  {2}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash, $_.Length, $_.Name
    } | Tee-Object "$tmp\before.txt"
```

### 3.2 逐个试打

```powershell
& '<仓库路径>\LLQQNT\QQNTPatcher.exe'
```

对上面三个副本各运行一次（弹文件对话框时选中该文件）。

**期望输出**：

```text
[*] PEFile Path: ...\QQ.exe
[*] Backup At: ...\QQ.exe.bak
[+] PE file is 64bit!
[-] Sig not Found!          ← QQ.exe 没有校验，正常
```

```text
[*] PEFile Path: ...\QQNT.dll
[*] Backup At: ...\QQNT.dll.bak
[+] PE file is 64bit!
[+] Found at 0x004D1BC7     ← 找到了特征
[+] Patched!
```

```text
[*] PEFile Path: ...\wrapper.node
[*] Backup At: ...\wrapper.node.bak
[+] PE file is 64bit!
[+] Found at 0x0344E845
[+] Patched!
```

> 补丁工具会在目标同目录自动生成 `.bak`。
> **如果输出是 `[-] Sig not Found!`，说明这个版本的校验点不同，立即停止并转其他方案。**

### 3.3 确认副本是否真的被改

```powershell
Get-ChildItem $tmp -File | Where-Object { $_.Extension -in '.dll','.node','.exe' } |
    ForEach-Object {
        "{0}  {1}  {2}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash, $_.Length, $_.Name
    } | Tee-Object "$tmp\after.txt"
```

### 3.4 覆盖到真实安装目录

```powershell
# 管理员 PowerShell
Get-Process QQ,QQEX -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2

Copy-Item "$tmp\QQNT.dll"     "$VER\QQNT.dll"     -Force
Copy-Item "$tmp\wrapper.node" "$APP\wrapper.node" -Force

# 校验（期望 C866B863… / 28ED18D7…）
(Get-FileHash "$VER\QQNT.dll"     -Algorithm SHA256).Hash
(Get-FileHash "$APP\wrapper.node" -Algorithm SHA256).Hash
```

---

## 4. 阶段 C：安装 LiteLoaderQQNT

### 4.1 解压后的目录应该长这样

```text
<LLQQNT>\
├── LICENSE
├── package.json          ← main 必须是 "./src/main.js"
├── src\                  ← 加载器源码
├── QQNTPatcher.exe       ← 补丁工具（另下载）
└── plugins\              ← LiteLoader 运行时自动创建，LLBot 放这里
```

### 4.2 ⚠️ 两个必须避开的坑

**坑 1：`<LLQQNT>\package.json` 的 `main` 被改成了 `./app_launcher/LiteLoader.js`**

原始值是 `./src/main.js`。如果被改成 `app_launcher/LiteLoader.js`，会形成死循环：

```
require(<LLQQNT>) → package.json.main → app_launcher/LiteLoader.js
                  → require(<LLQQNT>) → 又回到上面
```

**修正**：把 `main` 改回 `"./src/main.js"`。

**坑 2：`app_launcher\LiteLoader.js` 放错了位置**

这个文件必须放在 **QQ 的** `<APP>\app_launcher\` 下，**不是**放在 `<LLQQNT>\app_launcher\` 下。
`<LLQQNT>` 里如果出现 `app_launcher\` 目录，删掉。

### 4.3 安装命令

```powershell
# 管理员 PowerShell
$APP = 'C:\Program Files\Tencent\QQNT\versions\9.9.27-45758\resources\app'

# 1) 引导文件：一行 require，指向 LiteLoader 安装目录（必须绝对路径）
New-Item -ItemType Directory -Force -Path "$APP\app_launcher" | Out-Null
[System.IO.File]::WriteAllText(
    "$APP\app_launcher\LiteLoader.js",
    'require(String.raw`<仓库路径>\LLQQNT`);',
    [System.Text.UTF8Encoding]::new($false))

# 2) 只改 main，其他字段原样保留（UTF-8 无 BOM）
$pkg = "$APP\package.json"
$new = [regex]::Replace(
    [System.IO.File]::ReadAllText($pkg),
    '"main"\s*:\s*"[^"]*"',
    '"main": "./app_launcher/LiteLoader.js"')
[System.IO.File]::WriteAllText($pkg, $new, [System.Text.UTF8Encoding]::new($false))

# 3) 确认
Select-String -Path $pkg -Pattern '"main"'
Get-Content "$APP\app_launcher\LiteLoader.js"
```

> `String.raw` 后必须用**反引号**。路径里不能包含反引号或 `${`。

### 4.4 验证

| 检查 | 期望 |
|---|---|
| QQ 能启动、能登录 | 不再报「文件已损坏」 |
| 设置里出现 **LiteLoader** 页面 | 加载成功 |
| `<LLQQNT>\plugins\` 被自动创建 | 加载器已运行 |

```powershell
@("$env:USERPROFILE\Documents\LiteLoaderQQNT",
  "$env:APPDATA\LiteLoaderQQNT",
  "$env:LOCALAPPDATA\LiteLoaderQQNT",
  '<仓库路径>\LLQQNT\plugins') |
  Where-Object { Test-Path $_ } | ForEach-Object { "存在: $_" }
```

> 本机实测：LiteLoader 把 `plugins` 建在**它自己的安装目录**下（`<LLQQNT>\plugins`），
> 而不是用户目录。以实际探测结果为准。

---

## 5. 阶段 D：安装 LLBot 插件（待执行）

| # | 步骤 |
|---|---|
| 1 | 从 `LLOneBot/LuckyLilliaBot` 的 Releases 下载插件包 |
| 2 | 解压到 `<LLQQNT>\plugins\`，**保持压缩包里的目录名**（不要多套一层） |
| 3 | 完全退出 QQ 再重启（或按 LiteLoader 文档热重载） |
| 4 | 浏览器打开 `http://localhost:3080` |

**判读**：

| 现象 | 含义 |
|---|---|
| 3080 能打开 | ✅ 插件加载成功 |
| 打不开 + 日志有 `Cannot find module` | 解压层级不对 / 文件不全 |
| 打不开 + 日志有 `unsupported` / 版本相关 | **QQ 版本不匹配**，需换 LLBot 版本 |
| QQ 启动即崩 | 插件与 QT 版本冲突，移除插件并记录版本 |

---

## 6. 阶段 E：配置 OneBot 11（待执行）

在 `http://localhost:3080` 里：

| 配置项 | 值 |
|---|---|
| OneBot 11 | 启用 |
| 正向 WebSocket | 开启，端口 `3001` |
| HTTP 服务 | 开启，端口 `3000`（便于 curl 探测） |
| Access Token | 随机串，记下来 |
| **消息格式** | **`array`**（CQ 字符串会导致结构化解析失败） |
| 反向 WebSocket | 先不开，等 NoneBot2 接入时再配 |

配置文件位于 NTQQ 数据目录下的 `data` 文件夹，**改后自动重载**，无需重启。

---

## 7. 阶段 F：冒烟测试（待执行）

```powershell
cd <仓库路径>
pip install websockets

# Gate 3：只探测版本 / 登录 / 状态
python tools\smoke_onebot.py --ws ws://127.0.0.1:3001 --probe

# Gate 4：交互模式，群里发 「/echo 你好」
python tools\smoke_onebot.py --ws ws://127.0.0.1:3001 --token <你设的Token>
```

7 项验收见 [PLAN.md §4.2](./PLAN.md#42-冒烟验收-7-项任何协议端通用)。

---

## 8. 回滚

```powershell
# 管理员 PowerShell
$QQNT = 'C:\Program Files\Tencent\QQNT'
$VER  = "$QQNT\versions\9.9.27-45758"
$APP  = "$VER\resources\app"
$bk   = '<仓库路径>\vendor\qqnt-orig'

Copy-Item "$bk\QQNT.dll"       "$VER\QQNT.dll"     -Force
Copy-Item "$bk\wrapper.node"   "$APP\wrapper.node" -Force
Copy-Item "$bk\package.json"   "$APP\package.json" -Force
Remove-Item "$APP\app_launcher" -Recurse -Force -ErrorAction SilentlyContinue

# 确认版本未变
(Get-Item "$QQNT\QQ.exe").VersionInfo.FileVersion
```

**兜底**：用 `vendor\QQNT-9.9.27-45758.zip` 覆盖整个安装目录。

---

## 9. 日常禁忌

| 禁止 | 原因 |
|---|---|
| 点击 QQ 的「修复」 | 会覆盖已被打补丁的 `QQNT.dll` / `wrapper.node`，校验恢复 |
| 重装 / 升级 QQ | 同上，补丁全部丢失 |
| 让 QQ 自动更新 | 会把版本换掉，补丁与 LiteLoader 全部失效（已用 hosts 封锁） |
| 只升级 QQ 不升级协议端 | 版本错配，见 PLAN 风险 R10 |
| 在公开平台粘贴 WebUI Token / 配置里的账号信息 | 泄露 |

---

## 10. 本次改动清单

> 对应 [protocol-stack.md §6.2](./protocol-stack.md) 的登记项。

| 项 | 值 |
|---|---|
| 安装完成时间 | 2026-12-12 15:10 |
| LiteLoaderQQNT | 1.4.1（MIT） |
| 安装目录 | `<仓库路径>\LLQQNT` |
| 插件目录 | `<仓库路径>\LLQQNT\plugins\`（由 LiteLoader 自动创建） |
| 补丁工具 | `QQNTPatcher.exe`，自报签名 `QQNT Patcher · By sysR@M` |
| 打补丁的文件 | `QQNT.dll` @ `0x004D1BC7`、`wrapper.node` @ `0x0344E845` |
| 不打补丁的文件 | `QQ.exe`（`Sig not Found`） |
| QQ 侧新增 | `<APP>\app_launcher\LiteLoader.js`（一行 `require`） |
| QQ 侧修改 | `<APP>\package.json` 的 `main` → `./app_launcher/LiteLoader.js` |
| 备份位置 | `vendor\qqnt-orig\`（三个原始文件）+ `vendor\QQNT-9.9.27-45758.zip` |
