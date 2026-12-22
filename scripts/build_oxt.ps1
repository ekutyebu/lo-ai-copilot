$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$extDir = Join-Path $root "extension"
$distDir = Join-Path $root "dist"
$outOxt = Join-Path $distDir "lo-ai-copilot.oxt"

if (!(Test-Path $distDir)) {
    New-Item -ItemType Directory -Path $distDir | Out-Null
}

# Validate all XML files before packaging
Get-ChildItem -Path $extDir -Recurse -Include *.xml,*.xcu | ForEach-Object {
    [xml]$null = Get-Content $_.FullName -Raw
    Write-Host "Validated XML: $($_.Name)"
}

if (Test-Path $outOxt) {
    Remove-Item $outOxt -Force
}

# Use Python zipfile so ZIP entries always use forward slashes (required by LibreOffice unopkg)
$py = Join-Path $root ".venv\Scripts\python.exe"
if (!(Test-Path $py)) { $py = "python" }

& $py -c @"
import pathlib, zipfile
ext_dir = pathlib.Path(r'$extDir')
out_oxt = pathlib.Path(r'$outOxt')
with zipfile.ZipFile(out_oxt, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
    for p in sorted(ext_dir.rglob('*')):
        if p.is_file() and p.name != 'update.xml':
            zf.write(p, p.relative_to(ext_dir).as_posix())
"@

Write-Host "Built LibreOffice extension package: $outOxt"
