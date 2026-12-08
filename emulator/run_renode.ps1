[CmdletBinding()]
param([switch]$Verify)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$renode = Get-Command renode.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (!$renode) {
    throw 'Renode.exe is unavailable on PATH.'
}
$image = Join-Path $root 'source_firmware/V5300.v1.0.16.hex'
$expected = '4922ba369b98fc968f2365a16921e4a7b51c011cb51fa1b0405d3a454c27cfb5'
if ((Get-FileHash -LiteralPath $image -Algorithm SHA256).Hash -ne $expected) {
    throw 'Unexpected V5300 image SHA-256.'
}

Push-Location -LiteralPath $root
try {
    if ($Verify) {
        & python -m emulator.verify_board
    } else {
        & $renode.Source --disable-gui --console --plain --execute 'include @emulator/configs/v5300_board.resc'
    }
    if ($LASTEXITCODE -ne 0) { throw "V5300 exited with code $LASTEXITCODE." }
    if ((Get-FileHash -LiteralPath $image -Algorithm SHA256).Hash -ne $expected) {
        throw 'V5300 image changed during verification.'
    }
}
finally {
    Pop-Location
}
