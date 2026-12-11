#!/usr/bin/env bash
# Builds dist/asw_autorig.zip (Blender add-on) and dist/ASW Character Importer.exe (Windows app).
# Optional: put Aerthas' "Arc System Works Blender Shader" .blend at
#   addon/asw_autorig/assets/asw_shader.blend
# to bundle it (personal builds only - it is not part of this repository).
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION=$(grep -oP 'AppVersion\s*=\s*"\K[^"]+' app/main.go)
mkdir -p dist app/web app/assets
rm -f dist/asw_autorig.zip
( cd addon && find asw_autorig -name '__pycache__' -prune -o -name 'asw_app_path.txt' -prune -o -type f -print \
    | sort | zip -q -X ../dist/asw_autorig.zip -@ )
cp dist/asw_autorig.zip app/assets/asw_autorig.zip
cp addon/asw_autorig/app/index.html app/web/index.html
( cd app && GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -trimpath \
    -ldflags "-s -w -H windowsgui" -o "../dist/ASW Character Importer.exe" . )
echo "Built version $VERSION:"; ls -la dist
