# 编辑历史: 2026-11-02 小欧 - 新增前端常驻启动器: 隐藏窗口独立控制台 + 端口就绪轮询 + 健康校验 + pid 落盘,
#   根治"关掉控制台窗口/终端会话结束 → 控制台进程组整树被杀 → 前端无声消失"。用法: 双击 start_frontend.bat
# 链路: 前端 :5173 --proxy /api--> 后端 :8100 (env BACKEND_PORT 可覆盖, 见 vite.config.ts server.proxy)
# Edit history: 2026-12-03 09:10 XiaoOu - step1 self-heal: old "port listening then exit 0" skipped health check.
#   Stale process with half-applied HMR reports "running" but is unusable (2026-12-03 task list not refreshed).
#   Now: listening -> health check (page + proxy), healthy -> skip, unhealthy -> kill tree and restart, no window.
# 2026-12-03 opencode - 三堂会审修正: 前端存活只以页面 200 为判据; 后端代理 /api/v1/health 5xx(后端未起/
#   重启中)不再触发 taskkill, 否则误杀正常前端并丢失会话; 代理异常降级为只读告警。启动后校验同理。
# 2026-12-03 opencode - 三堂会审核实整改: (1) 修正失实注释——页面探测只判进程存活, 半 HMR 僵尸页面仍返回
#   200, 不属本启动器处置范围; (2) 启动后页面探测包 try/catch, 异常时输出日志尾部并 exit 1, 不在 Stop 偏好下静默终止。
param(
    [int]$Port = 5173,
    [int]$TimeoutSeconds = 90
)

$ErrorActionPreference = 'Stop'
$root    = Split-Path -Parent $MyInvocation.MyCommand.Path
$logDir  = Join-Path $root 'logs'
$outLog  = Join-Path $logDir 'frontend-dev.log'
$pidFile = Join-Path $logDir 'frontend-dev.pid'

# 1) 先探测页面: 200 说明前端进程活着, 直接跳过; 页面不可达才判定前端已死, 杀旧进程树重启。
#    后端代理健康只作只读告警, 不参与存活判定 —— 后端未起/重启时代理 5xx 与前端无关,
#    若据此 taskkill 会误杀正常前端并丢失会话; 页面探测只判进程存活, 半 HMR 僵尸不属本启动器处置范围。
#    注意: 不用 Get-NetTCPConnection 判活 —— -File 脚本内该 cmdlet 对 Listen 查询偶发返回空(实测),
#    页面探测本身就是最可靠的"前端在不在"判据; 仅在需要杀进程时才按端口查 PID。
$pageOk = $false
try {
    $pg = Invoke-WebRequest -Uri "http://localhost:$Port/" -TimeoutSec 10 -UseBasicParsing
    $pageOk = ($pg.StatusCode -eq 200)
} catch { $pageOk = $false }
if ($pageOk) {
    "前端已在运行: http://localhost:$Port"
    # 代理链路只读告警: 后端未起/重启中不影响前端存活, 绝不触发杀进程
    try {
        $px = Invoke-WebRequest -Uri "http://localhost:$Port/api/v1/health" -TimeoutSec 10 -UseBasicParsing
        if ($px.StatusCode -ne 200) { "提示: 后端代理 /api/v1/health 返回 $($px.StatusCode), 前端不受影响" }
    } catch { "提示: 后端代理暂不可用(后端可能未启动或重启中), 前端不受影响" }
    exit 0
}
# 页面探测失败: 前端确实不在或半死, 杀掉旧进程树(优先 pid 文件里的 launcher, 其次按端口查 PID), 等端口释放后走下方重启
"前端 :$Port 页面探测失败, 杀掉旧进程树后重启"
$killPid = 0
if (Test-Path $pidFile) {
    $oldLauncher = Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($oldLauncher -and [int]$oldLauncher -gt 0) { $killPid = [int]$oldLauncher }
}
if ($killPid -eq 0) {
    $conn = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($conn) { $killPid = $conn.OwningProcess }
}
try { if ($killPid -gt 0) { & taskkill /F /T /PID $killPid 2>&1 | Out-Null } } catch { }
$still = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
try { if ($still) { & taskkill /F /T /PID $still.OwningProcess 2>&1 | Out-Null } } catch { }
# 等端口真正释放, 防 vite 因端口未放而漂到 5174 (最多 10s)
for ($w = 0; $w -lt 50; $w++) {
    $busy = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $busy) { break }
    Start-Sleep -Milliseconds 200
}

New-Item -ItemType Directory -Force -Path $logDir | Out-Null

# 2) 隐藏窗口启动: Start-Process 新建独立控制台, 不挂在本终端进程组上, 关闭终端的 CTRL_CLOSE_EVENT 传不下来
$launcher = Start-Process -FilePath 'cmd.exe' `
    -ArgumentList '/c', "npm run dev > `"$outLog`" 2>&1" `
    -WorkingDirectory $root -WindowStyle Hidden -PassThru
Set-Content -Path $pidFile -Value $launcher.Id -Encoding ASCII

# 3) 轮询等端口就绪 (冷启动首次预构建 antd/react 可能 20~40s)
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 800
    $conn = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($conn) { break }
    if ($launcher.HasExited) { break }
}

if (-not $conn) {
    "启动失败: :$Port 未监听 (launcher PID $($launcher.Id), HasExited=$($launcher.HasExited))"
    if (Test-Path $outLog) { '--- 日志尾部 ---'; Get-Content $outLog -Tail 30 }
    exit 1
}

# 4) 启动后校验: 页面 200 即启动成功; 代理仅只读告警, 后端未起不判启动失败(前端页面本身已可用)
try {
    $page = Invoke-WebRequest -Uri "http://localhost:$Port/" -TimeoutSec 20 -UseBasicParsing
} catch {
    "启动失败: :$Port 页面探测异常 (launcher PID $($launcher.Id))"
    if (Test-Path $outLog) { '--- 日志尾部 ---'; Get-Content $outLog -Tail 30 }
    exit 1
}
'启动成功'
"  页面  http://localhost:$Port  HTTP $($page.StatusCode)"
try {
    $proxy = Invoke-WebRequest -Uri "http://localhost:$Port/api/v1/health" -TimeoutSec 20 -UseBasicParsing
    "  代理  /api/v1/health -> 后端 :$(if ($env:BACKEND_PORT) { $env:BACKEND_PORT } else { 8100 })  HTTP $($proxy.StatusCode)"
} catch {
    "  代理  后端暂不可用(未启动或重启中), 前端页面不受影响"
}
"  进程  vite PID $($conn.OwningProcess) / launcher PID $($launcher.Id)"
"  日志  $outLog"
