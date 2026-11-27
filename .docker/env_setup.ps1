# Writes .docker\.env (OPENAI_API_KEY + optional model overrides). Asks only once.
# Windows equivalent of env_setup.sh, run automatically by container.ps1. Use --reconfigure to ask again.
# .docker\.env is git-ignored and docker-ignored: the key is never committed or baked into the image.
$ErrorActionPreference = 'Stop'

$DockerDir = $PSScriptRoot
$EnvFile   = Join-Path $DockerDir '.env'
$Reconfigure = $args -contains '--reconfigure'

if ((Test-Path $EnvFile) -and -not $Reconfigure) {
    Write-Host "Using existing $EnvFile (run with --reconfigure / -r to change it)"
    exit 0
}

function Read-Secret($prompt) {
    $secure = Read-Host $prompt -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

Write-Host "VIP setup. Every answer is optional; Enter skips."
$Key = Read-Secret "OPENAI_API_KEY (input hidden; empty = no OpenAI)"
$Provider = ''; $TextKey = ''; $BaseUrl = ''
if (-not $Key) {
    Write-Host "No OpenAI key: patient replies can come from another provider, and voice then runs in"
    Write-Host "the browser (Chrome speech recognition + speech synthesis)."
    Write-Host "  ollama     = open-source models on this machine, no key (install https://ollama.com first)"
    Write-Host "  groq | gemini | openrouter = free API key from that provider"
    Write-Host "  custom     = any other OpenAI-compatible API (base URL + key + model from its docs)"
    $Provider = (Read-Host "Text provider [ollama/groq/gemini/openrouter/custom, empty = offline stubs]").Trim().ToLower()
    if ($Provider -in 'groq', 'gemini', 'openrouter') { $TextKey = Read-Secret "API key for $Provider (input hidden)" }
    elseif ($Provider -eq 'custom') {
        $BaseUrl = (Read-Host "Base URL (ends in /v1, e.g. https://api.example.com/v1)").Trim()
        $TextKey = Read-Secret "API key (input hidden)"
    }
    elseif ($Provider -and $Provider -ne 'ollama') { Write-Host "Unknown provider '$Provider', using offline stubs"; $Provider = '' }
}

Write-Host "Optional model overrides, Enter keeps the default:"
if ($Provider -eq 'custom') {
    $Txt = ''
    while (-not $Txt) { $Txt = Read-Host "  VIP_TEXT_MODEL (required for custom, model id from the provider)" }
} else {
    $Txt = Read-Host "  VIP_TEXT_MODEL [provider default]"
}
$Rt = ''; $Tts = ''
if ($Key) {
    # Live voice is the main cost: default to the cheaper realtime model while developing.
    $Rt  = Read-Host "  VIP_REALTIME_MODEL [gpt-realtime-mini; type gpt-realtime for best quality]"
    if (-not $Rt) { $Rt = 'gpt-realtime-mini' }
    $Tts = Read-Host "  VIP_TTS_MODEL [gpt-4o-mini-tts]"
}

# Docker Desktop runs Linux containers in a VM and maps bind-mount ownership itself,
# so the Dockerfile's default UID/GID are right on Windows.
$lines = @("OPENAI_API_KEY=$Key")
if ($Provider) { $lines += "VIP_TEXT_PROVIDER=$Provider" }
if ($TextKey)  { $lines += "VIP_TEXT_API_KEY=$TextKey" }
if ($BaseUrl)  { $lines += "VIP_TEXT_BASE_URL=$BaseUrl" }
# Only write overrides that were given: an empty VIP_TEXT_MODEL= would override the default with "".
if ($Rt)  { $lines += "VIP_REALTIME_MODEL=$Rt" }
if ($Txt) { $lines += "VIP_TEXT_MODEL=$Txt" }
if ($Tts) { $lines += "VIP_TTS_MODEL=$Tts" }
$lines += 'UID=1000', 'GID=1000'

# LF endings and no BOM, so docker compose reads the values exactly.
[IO.File]::WriteAllText($EnvFile, (($lines -join "`n") + "`n"), (New-Object Text.UTF8Encoding $false))

$state = if ($Key) { 'OpenAI key set' } elseif ($Provider) { "text via $Provider, voice in the browser" } else { 'no key: offline stubs' }
Write-Host "Wrote $EnvFile ($state)"
