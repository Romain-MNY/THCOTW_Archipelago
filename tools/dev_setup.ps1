# Dev setup: clone Archipelago, make venv, link our world into it.
param([string]$Tag = "0.6.8")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path "Archipelago")) {
    git clone --depth 1 --branch $Tag https://github.com/ArchipelagoMW/Archipelago.git Archipelago
}
if (-not (Test-Path ".venv")) { python -m venv .venv }
& .\.venv\Scripts\python -m pip install -q -r Archipelago\requirements.txt pytest
$link = "Archipelago\worlds\thehunter_cotw"
if (-not (Test-Path $link)) {
    New-Item -ItemType Junction -Path $link -Target (Join-Path $root "worlds\thehunter_cotw") | Out-Null
}
Write-Host "dev setup done (Archipelago $Tag)"
