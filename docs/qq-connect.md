# 把 QQ 接上：完整流程

> 本文把「QQ 客户端锁定 → 绕过完整性校验 → 协议端接入」串成一条线。
> 环境：Windows 10 x64 · QQ **9.9.27-45758** · **NeroNet 2.2.2**
> 状态：**已在本机实测通过**（2026-12-12）

---

## 0. 全景

```text
① 锁定 QQ 版本          备份 + 拦截强制升级 + 封锁热更新
        ↓
② 绕过完整性校验        QQNTPatchar 打 QQNT.dll + wrapper.node
        ↓                   （不改文件就没法注入，QQ 会报「文件已损坏」）
③ 协议端接入            NeroNet 2.2.2 挂接已登录的 QQ
        ↓
④ 验证                  OneBot v11 正向 WS 127.0.0.1:3001
        ↓
⑤ 交给大脑层            NoneBot2 连 3001 → DeepSeek
```

**分层的原因**：每一层失败的现象都是「QQ 用不了」，但处置方式完全不同。
按顺序做，每层都有明确的成功标志。

---

## 1. 前置条件

| 项 | 要求 |
|---|---|
| 系统 | Windows 10 / 11 x64 |
| QQ | 官方 NTQQ 桌面版（本机为 9.9.27-45758） |
| 账号 | **专用小号**（不要用主号，有封号风险） |
| 权限 | 部分步骤需要**管理员 PowerShell**（写 `Program Files`） |

**路径约定**

| 变量 | 含义 |
|---|---|
| `<QQNT_DIR>` | QQ 安装根目录，默认 `C:\Program Files\Tencent\QQNT` |
| `<VER>` | 版本目录，如 `<QQNT_DIR>\versions\9.9.27-45758` |
| `<APP>` | `<VER>\resources\app` |
| `<REPO>` | 本仓库根目录 |

---

## 2. ① 锁定 QQ 版本

### 2.1 确认版本与目录结构

NTQQ 是**多版本布局**，真正的资源在 `versions\<版本号>\` 下，**不是**根目录的 `resources\app`：

```powershell
$QQNT = 'C:\Program Files\Tencent\QQNT'
(Get-Item "$QQNT\QQ.exe").VersionInfo | Select-Object FileVersion, ProductVersion
Get-ChildItem "$QQNT\versions" -Force | Format-Table LastWriteTime, Length, Name
```

需要看到 `versions\9.9.27-45758\` 这样的目录，且 `resources\app\package.json` 里的 `version` 一致。

### 2.2 备份（不可省）

```powershell
# 先完全退出 QQ
Get-Process QQ,QQEX -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2

New-Item -ItemType Directory -Force -Path '<REPO>\vendor' | Out-Null
Compress-Archive -Path $QQNT -DestinationPath '<REPO>\vendor\QQNT-9.9.27-45758.zip' -Force

# 记录将被改动的原始文件
$bk = '<REPO>\vendor\qqnt-orig'
New-Item -ItemType Directory -Force -Path $bk | Out-Null
Copy-Item "<VER>\QQNT.dll"     "$bk\QQNT.dll"     -Force
Copy-Item "<APP>\wrapper.node" "$bk\wrapper.node" -Force
Copy-Item "<APP>\package.json" "$bk\package.json" -Force
```

### 2.3 拦截强制升级

腾讯会向旧版客户端推「直接跳到最新版」的升级包，落地后**下次启动自动应用，无确认弹窗**。

```powershell
# 看有没有已下载待应用的升级包
Get-ChildItem "$QQNT\versions" -Filter *.zip -Force | Select-Object Name, Length, LastWriteTime

# 有就移出（保留证据，不删除）
Move-Item "$QQNT\versions\<升级包名>.zip" '<REPO>\quarantine\'
```

**检查是否已「装填」**：

```powershell
Get-Content "$QQNT\versions\config.json" -Raw | ConvertFrom-Json | Select-Object readyVersion, readyInstaller
# readyVersion 为空 = 没有待应用的更新
```

**封锁热更新**（管理员记事本编辑 `C:\Windows\System32\drivers\etc\hosts`）：

```
0.0.0.0 qqpatch.gtimg.cn
0.0.0.0 qqpatch.qq.com
```

```powershell
ipconfig /flushdns
ping -n 1 qqpatch.gtimg.cn      # 期望：找不到主机
```

### 2.4 关闭自动更新

QQ 设置 → 通用 → 关闭「自动更新」。

---

## 3. ② 绕过完整性校验

### 3.1 为什么必须做

**实测**：只修改 `resources\app\package.json`（LiteLoader / 注入类工具的标准做法）后启动 QQ，
**报「文件已损坏」并拒绝启动**；还原后恢复正常。

结论：**QQ 9.9.27 已经具备启动时的完整性校验**。任何「改 QQ 文件」的方案都必须先绕过它。

校验点有两处（实测）：

| 文件 | 特征偏移 | 说明 |
|---|---|---|
| `<VER>\QQNT.dll` | `0x004D1BC7` | Electron/QQ 核心 |
| `<APP>\wrapper.node` | `0x0344E845` | Node 桥接层 |
| `<QQNT_DIR>\QQ.exe` | — | **无校验**（`Sig not Found`），不用打 |

### 3.2 工具与做法

工具：`QQNTPatcher.exe`（自报签名 `QQNT Patcher · By sysR@M`，随 LiteLoaderQQNT 方案分发）。
它会让**你选一个文件**，找到特征就输出 `[+] Found at 0x...` + `[+] Patched!`，并在同目录生成 `.bak`。

**先在副本上试，确认工具认识这个版本，再动真文件**：

```powershell
$tmp = '<REPO>\docs\local\patchtest'
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
Copy-Item "<VER>\QQNT.dll"     "$tmp\QQNT.dll"     -Force
Copy-Item "<APP>\wrapper.node" "$tmp\wrapper.node" -Force
Copy-Item "$QQNT\QQ.exe"       "$tmp\QQ.exe"       -Force

# 记录原始哈希
Get-ChildItem $tmp -File | ForEach-Object {
    "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash, $_.Name
} | Tee-Object "$tmp\before.txt"
```

对三个副本各运行一次 `QQNTPatcher.exe`（弹框时选对应文件）。

**期望输出**：

```text
QQ.exe        → [-] Sig not Found!        （正常，它没有校验）
QQNT.dll      → [+] Found at 0x004D1BC7 → [+] Patched!
wrapper.node  → [+] Found at 0x0344E845 → [+] Patched!
```

> 如果某个文件输出 `[-] Sig not Found!`，说明这个 QQ 版本的校验点不同，
> **停下**，不要继续拿别的文件乱试。

**覆盖回真实安装目录**：

```powershell
Get-Process QQ,QQEX -ErrorAction SilentlyContinue | Stop-Process -Force
Copy-Item "$tmp\QQNT.dll"     "<VER>\QQNT.dll"     -Force
Copy-Item "$tmp\wrapper.node" "<APP>\wrapper.node" -Force
```

### 3.3 恢复原样

```powershell
$bk = '<REPO>\vendor\qqnt-orig'
Copy-Item "$bk\QQNT.dll"     "<VER>\QQNT.dll"     -Force
Copy-Item "$bk\wrapper.node" "<APP>\wrapper.node" -Force
Copy-Item "$bk\package.json" "<APP>\package.json" -Force
```

> 打补丁后**永远不要**用 QQ 的「修复」功能，也不要点「立即重启更新」——两者都会把补丁冲掉。

---

## 4. ③ 协议端接入（NeroNet）

### 4.1 下载与校验

```powershell
# 官方 SHA256（win-x64-with-node）
# d39d0bdaa49e089837406ec2a0a8e3c5be64caaeb4a96b1ff48c7914198eebf7
Get-FileHash .\NeroNet.zip -Algorithm SHA256
```

GitHub 直连慢时可用镜像（如 `https://ghfast.top/https://github.com/...`），
**但一定要用上面的官方 SHA256 校验**。

### 4.2 解压与启动

```powershell
Expand-Archive NeroNet.zip -DestinationPath '<REPO>\NeroNet\app'
& '<REPO>\NeroNet\app\NeroNet-2.2.2-win-x64-with-node\start.bat'
```

首次启动会打印：

```text
正在识别当前 QQ。第一次遇到一个 QQ 版本时需要一些时间 ...
NeroNet 已启动。状态：已就绪
  机器人 QQ 进程：<pid>（电脑上唯一运行的 QQ）
  管理界面：http://127.0.0.1:5099
  初始密码：<数据目录>\data\webui-initial-password.txt
```

- **「已就绪」= QQ 版本被识别并接入成功**
- 可以先启动 NeroNet 再登录 QQ，它会自动接入
- 停止用同目录 `stop.bat`（QQ 继续运行）

### 4.3 自动生成的服务

| 类型 | 地址 |
|---|---|
| **正向 WebSocket**（本项目用） | `ws://127.0.0.1:3001` |
| HTTP | `http://127.0.0.1:3000` |
| 管理界面 | `http://127.0.0.1:5099` |
| 状态页 | `http://127.0.0.1:5100/status` |

消息格式默认就是 `array`。

**访问令牌**在管理界面「OneBot 配置」里，也可从配置文件读：
`<数据目录>\data\config\onebot_<机器人QQ号>.json`

> ⚠️ 该文件名含 QQ 号，**绝不能提交进公开仓库**。本仓库已在 `.gitignore` 排除 `NeroNet/`。

---

## 5. ④ 验证

```powershell
cd <REPO>
pip install websockets

# 只探测：连上 → 版本 → 登录信息 → 状态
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

**收发测试**（需要第二个 QQ 号，或在 NeroNet 配置里临时开启 `reportSelfMessage`）：

```powershell
python tools\smoke_onebot.py --ws ws://127.0.0.1:3001 `
    --token-json "NeroNet/app/*/data/config/onebot_*.json"
```

然后在群里发 `@机器人 /echo 你好`，应看到：

```text
[消息] group 群=... 用户=... @=['<机器人QQ>'] | /echo 你好
       已发送 message_id=...
```

---

## 6. 换机器人小号

NeroNet **会记住机器人账号**，只接入记住的那个号。换号必须让它忘记旧账号。

> ⚠️ 换号前先退出 QQ 里的旧机器人账号。

### 方案 A：用全新的数据目录（推荐，最干净）

```powershell
$data = '<REPO>\NeroNet\app\NeroNet-2.2.2-win-x64-with-node\data'
Rename-Item $data "data-old-$(Get-Date -Format yyyyMMdd)"
```

重启 `start.bat` → 全新初始化。**注意会有三处变化**：

| 变化 | 影响 |
|---|---|
| 生成新的 WebUI 初始密码 | 去 `<数据目录>\data\webui-initial-password.txt` 取 |
| 生成新的 OneBot `accessToken` | **必须同步更新 `.env` 的 `ONEBOT_ACCESS_TOKEN`** |
| 生成新的 `onebot_<新QQ号>.json` | 文件名会变成新号的 QQ 号 |

### 方案 B：只清账号绑定

```powershell
$data = '<REPO>\NeroNet\app\NeroNet-2.2.2-win-x64-with-node\data'
Remove-Item "$data\account-binding.json" -Force
Remove-Item "$data\config\onebot_<旧QQ号>.json" -Force
```

保留 WebUI 密码与令牌，但状态文件可能不一致，**不如方案 A 稳**。

### 换号后

1. 启动 `start.bat`，看到「已就绪」
2. 重新跑一次第 5 节的 `--probe`，确认登录账号是新号
3. 更新 `.env` 里的 `ONEBOT_ACCESS_TOKEN`
4. 把新号拉进目标群

---

## 7. 故障对照表

| 现象 | 原因 | 处理 |
|---|---|---|
| QQ 启动即报「文件已损坏」 | 没打校验补丁，或补丁被覆盖 | 重做第 3 节 |
| NeroNet 一直「正在识别当前 QQ」 | 首次识别较慢（最长几分钟） | 等；不行就换 NeroNet 版本 |
| 「还没有 QQ 在运行」 | QQ 没开 | 登录 QQ，会自动接入 |
| 「有多个 QQ 在运行」 | 机器上有多个 QQ 进程 | 管理界面「QQ 账号与连接」里点「设为机器人」 |
| 「NeroNet 已经在运行」 | 后台已有实例 | 直接开管理界面；要重启先 `stop.bat` |
| 管理界面打不开 | 端口被占 / 未启动 | `Test-NetConnection 127.0.0.1 -Port 5099` |
| 探测返回 401 | token 不对 | 管理界面「OneBot 配置」重新取值 |
| 发了消息没反应 | 用**同一个号**发的（自身消息默认不上报） | 换第二个号；或临开 `reportSelfMessage` |
| 日志停在启动那一刻、无新行 | QQ 事件没进来 | 看 `status` 页与 `upperPushFieldsIgnored` 警告 |

---

## 8. 日常运维

| 操作 | 做法 |
|---|---|
| 启动顺序 | QQ → `start.bat` → `python bot.py` |
| 停止 | `stop.bat`（QQ 继续运行） |
| 数据与日志 | `<数据目录>\data`（日志在 `data\logs`） |
| 故障诊断 | `diagnostics.bat`（生成脱敏诊断包） |
| 每周复检 | `ping qqpatch.gtimg.cn` 应仍解析失败；`versions\config.json` 的 `readyVersion` 应为空 |

**禁行清单**

1. 不点 QQ「修复 / 检查更新」
2. 不重装 QQ（补丁丢失）
3. 不让 QQ 自动更新
4. 不在公开平台粘贴 token、QQ 号、截图
5. 不把 `NeroNet/`、`.env`、`secrets/` 提交进仓库
