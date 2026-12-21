# Zip worlds/thehunter_cotw into thehunter_cotw.apworld (no tests, no caches).
$root = Split-Path -Parent $PSScriptRoot
$src = Join-Path $root "worlds\thehunter_cotw"
$out = Join-Path $root "thehunter_cotw.apworld"
$tmp = Join-Path $env:TEMP ("cotw_apworld_" + [guid]::NewGuid())
New-Item -ItemType Directory -Force (Join-Path $tmp "thehunter_cotw") | Out-Null
robocopy $src (Join-Path $tmp "thehunter_cotw") /E /XD test __pycache__ /NFL /NDL /NJH /NJS | Out-Null
if (Test-Path $out) { Remove-Item $out }
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory($tmp, $out)
Remove-Item -Recurse -Force $tmp
Write-Output "built $out"
