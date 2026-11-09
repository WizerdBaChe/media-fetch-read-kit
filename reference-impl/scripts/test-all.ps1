# Run both test suites and report each one's result on its own line.
#
# Runs BOTH even when the first fails, then exits non-zero if either did. A
# script that stops at the first failure hides how much else is broken, which
# turns one fix-and-rerun cycle into several.

[CmdletBinding()]
param(
    [switch]$NoCoverage
)

. "$PSScriptRoot\_common.ps1"

$root        = Get-ProjectRoot
$python      = Get-PythonExe
$guiDir      = Get-GuiDir
$electronDir = Get-ElectronDir

$results = [ordered]@{}

Write-Step 'Python (pytest)'
if (Test-Path -LiteralPath $python) {
    Push-Location $root
    try {
        if ($NoCoverage) {
            & $python -m pytest -q --no-header
        } else {
            & $python -m pytest -q --no-header --cov=src/mfp --cov-report=term-missing:skip-covered
        }
        $results['python'] = $LASTEXITCODE
    } finally {
        Pop-Location
    }
} else {
    Write-Skip 'no .venv -- skipped'
    $results['python'] = 'skipped'
}

Write-Step 'GUI (eslint + tsc + vitest)'
if (Test-Path -LiteralPath (Join-Path $guiDir 'node_modules')) {
    Push-Location $guiDir
    try {
        & npm.cmd run check
        $results['gui'] = $LASTEXITCODE
    } finally {
        Pop-Location
    }
} else {
    Write-Skip 'no gui/node_modules -- skipped'
    $results['gui'] = 'skipped'
}

Write-Step 'Electron (tsc + vitest)'
# The shell's containment check (G6 §6.1) is the one place in this project
# where getting a path comparison wrong hands an arbitrary executable to
# `shell.openPath`. It gets run by the same command everything else does.
if (Test-Path -LiteralPath (Join-Path $electronDir 'node_modules')) {
    Push-Location $electronDir
    try {
        & npm.cmd run check
        $results['electron'] = $LASTEXITCODE
    } finally {
        Pop-Location
    }
} elseif (Test-Path -LiteralPath (Join-Path $electronDir 'package.json')) {
    Write-Skip 'no electron/node_modules -- run: npm --prefix electron install'
    $results['electron'] = 'skipped'
} else {
    Write-Skip 'no electron/ -- skipped'
    $results['electron'] = 'skipped'
}

Write-Step 'Summary'
$failed = $false
foreach ($entry in $results.GetEnumerator()) {
    if ($entry.Value -eq 'skipped') {
        Write-Skip "$($entry.Key): skipped"
    } elseif ($entry.Value -eq 0) {
        Write-Ok "$($entry.Key): passed"
    } else {
        Write-Fail "$($entry.Key): FAILED (exit $($entry.Value))"
        $failed = $true
    }
}

if ($failed) { exit 1 }
