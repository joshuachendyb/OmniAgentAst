# 编辑历史: 2026-11-02 小欧 - 新增前端常驻启动器: 隐藏窗口独立控制台 + 端口就绪轮询 + 健康校验 + pid 落盘,
#   根治"关掉控制台窗口/终端会话结束 → 控制台进程组整树被杀 → 前端无声消失"。用法: 双击 start_frontend.bat
# 链路: 前端 :5173 --proxy /api--> 后端 :8100 (env BACKEND_PORT 可覆盖, 见 vite.config.ts server.proxy)
# Edit history: 2026-12-03 09:10 XiaoOu - step1 self-heal: old "port listening then exit 0" skipped health check.
#   Stale process with half-applied HMR reports "running" but is unusable (2026-12-03 task list not refreshed).
#   Now: listening -> health check (page + proxy), healthy -> skip, unhealthy -> kill tree and restart, no window.
param(
    [int]$Port = 5173,
    [int]$TimeoutSeconds = 90
)

$ErrorActionPreference = 'Stop'
$root    = Split-Path -Parent $MyInvocation.MyCommand.Path
$logDir  = Join-Path $root 'logs'
$outLog  = Join-Path $logDir 'frontend-dev.log'
$pidFile = Join-Path $logDir 'frontend-dev.pid'

# 1) 先健康探测页面+代理: 200/200 说明服务在且健康, 直接跳过; 否则杀掉旧进程树再重启, 保持无窗口
#    注意: 不用 Get-NetTCPConnection 判活 —— -File 脚本内该 cmdlet 对 Listen 查询偶发返回空(实测),
#    健康探测本身就是最可靠的"服务在不在"判据; 仅在需要杀进程时才按端口查 PID。
$healthy = $false
try {
    $pg = Invoke-WebRequest -Uri "http://localhost:$Port/" -TimeoutSec 10 -UseBasicParsing
    $px = Invoke-WebRequest -Uri "http://localhost:$Port/api/v1/health" -TimeoutSec 10 -UseBasicParsing
    $healthy = ($pg.StatusCode -eq 200 -and $px.StatusCode -eq 200)
} catch { $healthy = $false }
if ($healthy) {
    "前端已在运行且健康: http://localhost:$Port"
    exit 0
}
# 不健康: 杀掉旧进程树(优先 pid 文件里的 launcher, 其次按端口查 PID), 等端口释放后走下方重启
"前端 :$Port 健康校验失败, 杀掉旧进程树后重启"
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

# 4) 健康校验: 页面链路 + 后端代理链路, 两条都通才算真的起来了
$page  = Invoke-WebRequest -Uri "http://localhost:$Port/" -TimeoutSec 20 -UseBasicParsing
$proxy = Invoke-WebRequest -Uri "http://localhost:$Port/api/v1/health" -TimeoutSec 20 -UseBasicParsing
'启动成功'
"  页面  http://localhost:$Port  HTTP $($page.StatusCode)"
"  代理  /api/v1/health -> 后端 :$(if ($env:BACKEND_PORT) { $env:BACKEND_PORT } else { 8100 })  HTTP $($proxy.StatusCode)"
"  进程  vite PID $($conn.OwningProcess) / launcher PID $($launcher.Id)"
"  日志  $outLog"
