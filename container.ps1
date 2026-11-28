# container.ps1 - one command to run VIP in Docker on Windows 11 (Docker Desktop).
# PowerShell port of container.bash - same flags, same modes.
#
# Lifecycle:
#   (no args)         Build if needed, start the app, open http://localhost:8000
#   -t, --terminal    Start + open a bash shell in the container
#   -b, --build       Force rebuild of the image
#   -b -c, --build --clean  Full clean rebuild (--no-cache)
#   -d, --delete      Stop and remove the container
#   -s, --stop        Stop the container without removing it
#   -r, --reconfigure Re-enter OPENAI_API_KEY / model overrides (.docker\.env)
#
# App:
#   --test            Run pytest inside the container (offline, VIP_FAKE=1)
#   --bench           Latency benchmark: python -m vip.bench_latency --runs 3 (needs the key)
#
# The microphone and WebRTC run in your browser on the host, not in the container. Use Chrome:
# localhost is a secure context, so mic permission works over plain http.
# Set $env:VIP_NO_BROWSER = '1' to skip opening the browser on start.
#
# If scripts are blocked: powershell -ExecutionPolicy Bypass -File .\container.ps1

try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

$ErrorActionPreference = 'Stop'

$RepoRoot     = $PSScriptRoot
$DockerDir    = Join-Path $RepoRoot '.docker'
$ComposeFile  = Join-Path $DockerDir 'docker-compose.yaml'
$EnvFile      = Join-Path $DockerDir '.env'
$ChecksumFile = Join-Path $RepoRoot '.docker_checksum'
$Service      = 'vip'
$Url          = 'http://localhost:8000'

function Info($msg) { Write-Host "-> $msg" -ForegroundColor Cyan }
function Ok($msg)   { Write-Host "OK $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "!! $msg" -ForegroundColor Yellow }
function Err($msg)  { Write-Host "XX $msg" -ForegroundColor Red; exit 1 }

# Docker writes progress to stderr; in Windows PowerShell 5.1 that must not count as an error,
# so native calls run with 'Continue' and are judged by their exit code.
function Invoke-Native {
    $ErrorActionPreference = 'Continue'
    $exe  = $args[0]
    $rest = @($args | Select-Object -Skip 1)   # always an array, even with one argument
    & $exe @rest
}

function Check-Docker {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Err "docker not found - install Docker Desktop" }
    Invoke-Native docker compose version *>$null
    if ($LASTEXITCODE -ne 0) { Err "docker compose v2 not found - update Docker Desktop" }
    Invoke-Native docker info *>$null
    if ($LASTEXITCODE -ne 0) { Err "Docker is not running - start Docker Desktop and retry" }
}

function Invoke-Compose {
    Invoke-Native docker compose --env-file $EnvFile -f $ComposeFile @args
}

function Invoke-ComposeChecked {
    Invoke-Compose @args
    if ($LASTEXITCODE -ne 0) { Err "docker compose $($args -join ' ') failed (exit $LASTEXITCODE)" }
}

function Ensure-Env {
    if (-not (Test-Path $EnvFile)) { & (Join-Path $DockerDir 'env_setup.ps1') }
}

function Test-HasKey {
    [bool](Get-Content $EnvFile | Where-Object { $_ -match '^OPENAI_API_KEY=.+' })
}

function Get-BuildChecksum {
    $dockerfileContent = Get-Content (Join-Path $DockerDir 'Dockerfile') -Raw -ErrorAction SilentlyContinue
    $reqContent = Get-Content (Join-Path $RepoRoot 'requirements.txt') -Raw -ErrorAction SilentlyContinue
    [System.BitConverter]::ToString(
        [System.Security.Cryptography.MD5]::Create().ComputeHash(
            [System.Text.Encoding]::UTF8.GetBytes("$dockerfileContent$reqContent")
        )
    ) -replace '-', ''
}

function Test-RunningCurrent {
    if ($env:FORCE_BUILD -eq '1') { return $false }
    if (-not (Test-Path $ChecksumFile)) { return $false }
    if ((Get-BuildChecksum) -ne (Get-Content $ChecksumFile -Raw).Trim()) { return $false }
    $running = (Invoke-Native docker inspect -f '{{.State.Running}}' $Service 2>$null | Out-String).Trim()
    return ($LASTEXITCODE -eq 0 -and $running -eq 'true')
}

function Build-IfNeeded {
    $current = Get-BuildChecksum
    $cached = if (Test-Path $ChecksumFile) { (Get-Content $ChecksumFile -Raw).Trim() } else { '' }
    if (($current -ne $cached) -or $env:FORCE_BUILD -eq '1') {
        Info "Building image (Dockerfile or requirements.txt changed)..."
        if ($env:CLEAN_BUILD -eq '1') { Invoke-ComposeChecked build --no-cache } else { Invoke-ComposeChecked build }
        Set-Content -Path $ChecksumFile -Value $current -NoNewline
        Ok "Image built"
    }
}

function Ensure-Running {
    if (Test-RunningCurrent) { return }
    Invoke-ComposeChecked up -d $Service
}

function Wait-Healthy {
    # No proxy for this local check: WinHTTP proxy auto-detection can stall the first request
    # in a fresh PowerShell 5.1 process for several seconds.
    [System.Net.WebRequest]::DefaultWebProxy = New-Object System.Net.WebProxy
    for ($i = 0; $i -lt 120; $i++) {
        try {
            $r = Invoke-WebRequest -Uri "$Url/api/config" -UseBasicParsing -TimeoutSec 5
            if ($r.StatusCode -eq 200) { return }
        } catch {}
        Start-Sleep -Milliseconds 250
    }
    Invoke-Compose logs --tail 40 $Service
    Err "App did not answer on $Url within 30 s (logs above)"
}

function Open-Browser {
    if ($env:VIP_NO_BROWSER -eq '1') { return }
    try { Start-Process chrome $Url } catch { Start-Process $Url }
}

# -- Parse args ----------------------------------------------------------------
$Mode = 'start'
$env:FORCE_BUILD = '0'
$env:CLEAN_BUILD = '0'

foreach ($a in $args) {
    switch -Regex ($a) {
        '^(-t|--terminal)$'    { $Mode = 'terminal' }
        '^(-b|--build)$'       { if ($Mode -eq 'start') { $Mode = 'build' }; $env:FORCE_BUILD = '1' }
        '^(-c|--clean)$'       { $env:CLEAN_BUILD = '1' }
        '^(-d|--delete)$'      { $Mode = 'delete' }
        '^(-s|--stop)$'        { $Mode = 'stop' }
        '^(-r|--reconfigure)$' { $Mode = 'reconfigure' }
        '^--test$'             { $Mode = 'test' }
        '^--bench$'            { $Mode = 'bench' }
        '^(-h|--help)$'        {
            Get-Content $PSCommandPath | Select-String '^#' | ForEach-Object { $_.Line -replace '^# ?', '' }
            exit 0
        }
        default { Err "Unknown option: $a (see --help)" }
    }
}

Ensure-Env
# Fast path: if the container is already running and up-to-date, skip slow `docker info` / `compose version`.
if ($Mode -in @('start', 'terminal', 'test', 'bench')) {
    if (-not (Test-RunningCurrent)) { Check-Docker }
} else {
    Check-Docker
}

switch ($Mode) {
    'stop' {
        Info "Stopping VIP container..."
        Invoke-ComposeChecked stop $Service
    }
    'delete' {
        Info "Removing VIP container..."
        Invoke-ComposeChecked down
        Remove-Item -Force -ErrorAction SilentlyContinue $ChecksumFile
    }
    'reconfigure' {
        & (Join-Path $DockerDir 'env_setup.ps1') --reconfigure
        # Recreate so the new key/models take effect if it was running.
        $id = (Invoke-Compose ps -q $Service | Out-String).Trim()
        if ($id) { Invoke-ComposeChecked up -d --force-recreate $Service }
    }
    'build' {
        $env:FORCE_BUILD = '1'
        Build-IfNeeded
    }
    'terminal' {
        if (-not (Test-RunningCurrent)) { Build-IfNeeded; Ensure-Running }
        Info "Opening a shell in the VIP container..."
        Invoke-Native docker exec -it $Service bash
    }
    'test' {
        if (-not (Test-RunningCurrent)) { Build-IfNeeded; Ensure-Running }
        Info "Running tests in the container..."
        Invoke-Native docker exec -e VIP_FAKE=1 $Service python -m pytest -q
        exit $LASTEXITCODE
    }
    'bench' {
        if (-not (Test-RunningCurrent)) { Build-IfNeeded; Ensure-Running }
        if (-not (Test-HasKey)) { Err "No OPENAI_API_KEY in $EnvFile - run .\container.ps1 -r" }
        Info "Running latency benchmark (3 runs)..."
        Invoke-Native docker exec $Service python -m vip.bench_latency --runs 3
        exit $LASTEXITCODE
    }
    'start' {
        if (-not (Test-RunningCurrent)) { Build-IfNeeded; Ensure-Running }
        Wait-Healthy
        $prov = Get-Content $EnvFile | Where-Object { $_ -match '^VIP_TEXT_PROVIDER=.+' } | Select-Object -First 1
        if (Test-HasKey) { }
        elseif ($prov) { Info "No OpenAI key: replies via $(($prov -split '=', 2)[1]), voice via the browser's built-in speech" }
        else { Warn "No model key: offline mode (stub replies). Add one with .\container.ps1 -r" }
        Ok "VIP is running at $Url (open it in Chrome; code edits in vip\ reload automatically)"
        Write-Host "   Logs: docker logs -f vip    Stop: .\container.ps1 -s    Shell: .\container.ps1 -t"
        Open-Browser
    }
}
