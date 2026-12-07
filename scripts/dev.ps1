param([ValidateSet('api','web')][string]$Service = 'api')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
if ($Service -eq 'api') {
    Set-Location (Join-Path $projectRoot 'backend')
    $pythonExe = Join-Path $projectRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $pythonExe)) { throw '先按 README 创建 .venv 并安装依赖。' }
    & $pythonExe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
} else {
    Set-Location (Join-Path $projectRoot 'frontend')
    npm run dev
}
