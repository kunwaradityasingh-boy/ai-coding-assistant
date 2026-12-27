"""One-command Windows launcher for AI Coding Assistant (100% Docker-free)."""
param(
    [string]$BindHost = "127.0.0.1",
    [int]$ApiPort = 5000,
    [int]$DashboardPort = 5001
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    $Python = "python"
}

Write-Host "Starting AI Coding Assistant (Docker-free local mode)..." -ForegroundColor Cyan
Write-Host "  API:       http://$BindHost`:$ApiPort" -ForegroundColor Green
Write-Host "  Dashboard: http://$BindHost`:$DashboardPort" -ForegroundColor Green

$env:HOST = $BindHost
$env:PORT = "$ApiPort"
$apiProc = Start-Process -FilePath $Python -ArgumentList "apps/api/main.py" -WorkingDirectory $Root -PassThru

$env:PORT = "$DashboardPort"
$uiProc = Start-Process -FilePath $Python -ArgumentList "apps/dashboard/app.py" -WorkingDirectory $Root -PassThru

Write-Host "Running (API PID: $($apiProc.Id), Dashboard PID: $($uiProc.Id)). Press Ctrl+C to stop." -ForegroundColor Yellow
try {
    Wait-Process -Id $apiProc.Id, $uiProc.Id
} finally {
    foreach ($p in @($apiProc, $uiProc)) {
        if ($p -and -not $p.HasExited) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
    }
}
