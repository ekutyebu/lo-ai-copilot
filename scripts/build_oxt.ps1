$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$extDir = Join-Path $root "extension"
$distDir = Join-Path $root "dist"
$outOxt = Join-Path $distDir "lo-ai-copilot-1.0.0.oxt"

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

$tmpZip = Join-Path $distDir "lo-ai-copilot-1.0.0.zip"
if (Test-Path $tmpZip) { Remove-Item $tmpZip -Force }

Compress-Archive -Path "$extDir\*" -DestinationPath $tmpZip -Force
Move-Item -Path $tmpZip -Destination $outOxt -Force
Write-Host "Built LibreOffice extension package: $outOxt"
