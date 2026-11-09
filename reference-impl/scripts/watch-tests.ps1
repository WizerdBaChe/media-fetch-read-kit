# Re-run the affected test suite whenever a source file changes.
#
# Only the suite whose tree changed is re-run: editing a React component should
# not cost a full pytest run, and a watcher slow enough to interrupt your
# thinking is a watcher you stop using.
#
# No new dependency -- this uses .NET's FileSystemWatcher, which is already
# present. (pytest has no built-in watch mode; pytest-watcher would be an extra
# install for something this loop already does.)

[CmdletBinding()]
param(
    [ValidateSet('all', 'python', 'gui')]
    [string]$Only = 'all'
)

. "$PSScriptRoot\_common.ps1"

$root   = Get-ProjectRoot
$python = Get-PythonExe
$guiDir = Get-GuiDir

$watchers = @()
$queue = [System.Collections.Concurrent.ConcurrentDictionary[string, bool]]::new()

function New-Watcher([string]$Path, [string]$Filter, [string]$Suite) {
    $watcher = New-Object System.IO.FileSystemWatcher
    $watcher.Path = $Path
    $watcher.Filter = $Filter
    $watcher.IncludeSubdirectories = $true
    $watcher.EnableRaisingEvents = $true

    $action = {
        $suite = $Event.MessageData
        $path = $Event.SourceEventArgs.FullPath
        # __pycache__ and editor swap files fire constantly and mean nothing.
        if ($path -match '__pycache__|\.pyc$|~$|\.tmp$|node_modules') { return }
        [void]$queue.TryAdd($suite, $true)
    }

    foreach ($eventName in 'Changed', 'Created', 'Deleted', 'Renamed') {
        Register-ObjectEvent -InputObject $watcher -EventName $eventName `
            -Action $action -MessageData $Suite | Out-Null
    }
    return $watcher
}

function Invoke-PythonTests {
    Write-Step "pytest  $(Get-Date -Format 'HH:mm:ss')"
    Push-Location $root
    try {
        & $python -m pytest -q --no-header
        if ($LASTEXITCODE -eq 0) { Write-Ok 'python green' } else { Write-Fail 'python red' }
    } finally { Pop-Location }
}

function Invoke-GuiTests {
    Write-Step "vitest  $(Get-Date -Format 'HH:mm:ss')"
    Push-Location $guiDir
    try {
        & npm.cmd run test
        if ($LASTEXITCODE -eq 0) { Write-Ok 'gui green' } else { Write-Fail 'gui red' }
    } finally { Pop-Location }
}

if ($Only -in 'all', 'python') {
    if (Test-Path -LiteralPath $python) {
        $watchers += New-Watcher -Path (Join-Path $root 'src')   -Filter '*.py' -Suite 'python'
        $watchers += New-Watcher -Path (Join-Path $root 'tests') -Filter '*.py' -Suite 'python'
        Write-Ok 'watching src\ and tests\ (*.py)'
    } else {
        Write-Skip 'no .venv -- python watch disabled'
    }
}

if ($Only -in 'all', 'gui') {
    if (Test-Path -LiteralPath (Join-Path $guiDir 'node_modules')) {
        $watchers += New-Watcher -Path (Join-Path $guiDir 'src') -Filter '*.*' -Suite 'gui'
        Write-Ok 'watching gui\src'
    } else {
        Write-Skip 'no gui/node_modules -- gui watch disabled'
    }
}

if ($watchers.Count -eq 0) {
    Write-Fail 'nothing to watch'
    exit 1
}

Write-Host ''
Write-Host '  Watching. Ctrl+C to stop.' -ForegroundColor Cyan
Write-Host ''

try {
    while ($true) {
        Start-Sleep -Milliseconds 400
        # Drain and coalesce: a single save often fires several events, and
        # running the suite once per event would queue runs faster than they
        # finish.
        $pending = @($queue.Keys)
        foreach ($suite in $pending) { [void]$queue.TryRemove($suite, [ref]$null) }

        if ($pending.Count -gt 0) {
            Start-Sleep -Milliseconds 250   # let a multi-file save settle
            foreach ($suite in $queue.Keys) { [void]$queue.TryRemove($suite, [ref]$null) }
            if ($pending -contains 'python') { Invoke-PythonTests }
            if ($pending -contains 'gui')    { Invoke-GuiTests }
            Write-Host "`n  Watching..." -ForegroundColor DarkGray
        }
    }
} finally {
    Get-EventSubscriber | Unregister-Event -ErrorAction SilentlyContinue
    foreach ($watcher in $watchers) {
        $watcher.EnableRaisingEvents = $false
        $watcher.Dispose()
    }
    Write-Host 'Watcher stopped.'
}
