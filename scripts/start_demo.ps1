# Start the server for the Reel: file tools on, fenced to the demo folder (16 tools).
param([int]$Port = 8000)

if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "Port $Port is already in use. Press Ctrl+C in the window running the old server, then run this again." -ForegroundColor Red
    exit 1
}

$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$env:MCP_FS_ROOT = "$root\demo"
Write-Host "Allowed folder: $env:MCP_FS_ROOT" -ForegroundColor Green
& "$root\.venv\Scripts\python.exe" -m uvicorn app.main:app --port $Port
