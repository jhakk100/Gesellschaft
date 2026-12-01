param([switch]$Stop, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$appUrl = 'http://127.0.0.1:8765'
function Get-GesellschaftHealth {
    try { return Invoke-RestMethod -Uri "$appUrl/api/health" -TimeoutSec 2 } catch { return $null }
}
$health = Get-GesellschaftHealth
if ($Stop) {
    if ($health -and $health.app -eq 'gesellschaft') {
        $bootstrap = Invoke-RestMethod -Uri "$appUrl/api/bootstrap"
        Invoke-RestMethod -Uri "$appUrl/api/shutdown" -Method Post -ContentType 'application/json' -Headers @{ Origin=$appUrl; 'X-Gesellschaft-Token'=$bootstrap.token } -Body '{}' | Out-Null
        for ($attempt = 0; $attempt -lt 10; $attempt++) {
            Start-Sleep -Milliseconds 100
            if (-not (Get-GesellschaftHealth)) { break }
        }
    }
    exit
}
if (-not $health) {
    $pythonCandidates = @()
    if ($env:GESELLSCHAFT_PYTHON) { $pythonCandidates += $env:GESELLSCHAFT_PYTHON }
    $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($pythonCommand -and $pythonCommand.Source -notlike '*\Microsoft\WindowsApps\python.exe') { $pythonCandidates += $pythonCommand.Source }
    foreach ($registryRoot in @('HKCU:\Software\Python\PythonCore','HKLM:\Software\Python\PythonCore')) {
        if (Test-Path $registryRoot) {
            foreach ($versionKey in Get-ChildItem $registryRoot -ErrorAction SilentlyContinue) {
                $installKey = Get-ItemProperty -LiteralPath (Join-Path $versionKey.PSPath 'InstallPath') -ErrorAction SilentlyContinue
                if ($installKey.ExecutablePath) { $pythonCandidates += $installKey.ExecutablePath }
            }
        }
    }
    $nodeCommand = Get-Command node.exe -ErrorAction SilentlyContinue
    if ($nodeCommand -and $nodeCommand.Source -like '*\dependencies\node\bin\node.exe') {
        $runtimeDependencies = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $nodeCommand.Source))
        $pythonCandidates += Join-Path $runtimeDependencies 'python\python.exe'
    }
    $bundles = Get-ChildItem -Path "$env:ProgramFiles\WindowsApps\OpenAI.CodexPrimaryRuntime.*" -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending
    foreach ($bundle in $bundles) { $pythonCandidates += Join-Path $bundle.FullName 'dependencies\python\python.exe' }
    $pythonBinary = $pythonCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $pythonBinary) { throw 'Python 3.12 or newer is required. Set GESELLSCHAFT_PYTHON to your python.exe path.' }
    $logFolder = Join-Path $projectRoot 'data\user'
    New-Item -Path $logFolder -ItemType Directory -Force | Out-Null
    $process = Start-Process -FilePath $pythonBinary -ArgumentList @('-m','app.server','--port','8765') -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logFolder 'server.stdout.log') -RedirectStandardError (Join-Path $logFolder 'server.stderr.log')
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        Start-Sleep -Milliseconds 350
        $health = Get-GesellschaftHealth
        if ($health) { break }
        if ($process.HasExited) { throw 'Gesellschaft could not start. Check data\user\server.stderr.log.' }
    }
}
if (-not $health -or $health.app -ne 'gesellschaft') { throw 'Port 8765 is unavailable or the application is not ready.' }
if (-not $NoBrowser) { Start-Process $appUrl -WindowStyle Hidden }
