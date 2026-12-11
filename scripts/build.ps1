# Windows build: needs Go 1.24+ (https://go.dev/dl/). Run from the repository folder:
#   powershell -ExecutionPolicy Bypass -File scripts\build.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
New-Item -ItemType Directory -Force dist, app\web, app\assets | Out-Null
Remove-Item -Force -ErrorAction SilentlyContinue dist\asw_autorig.zip
$tmp = Join-Path $env:TEMP "asw_build"
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $tmp
New-Item -ItemType Directory $tmp | Out-Null
Copy-Item -Recurse addon\asw_autorig $tmp
Get-ChildItem -Recurse -Directory $tmp -Filter __pycache__ | Remove-Item -Recurse -Force
Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $tmp "asw_autorig\asw_app_path.txt")
Compress-Archive -Path (Join-Path $tmp "asw_autorig") -DestinationPath dist\asw_autorig.zip
Copy-Item dist\asw_autorig.zip app\assets\asw_autorig.zip -Force
Copy-Item addon\asw_autorig\app\index.html app\web\index.html -Force
Push-Location app
$env:CGO_ENABLED = "0"; $env:GOOS = "windows"; $env:GOARCH = "amd64"
go build -trimpath -ldflags "-s -w -H windowsgui" -o "..\dist\ASW Character Importer.exe" .
Pop-Location
Get-ChildItem dist
