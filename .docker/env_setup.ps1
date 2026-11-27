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

Write-Host "VIP setup. Leave the key empty to run in offline mode (stub replies, no OpenAI calls)."
$secure = Read-Host "OPENAI_API_KEY (input hidden)" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $Key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }

Write-Host "Optional model overrides, Enter keeps the app default:"
$Rt  = Read-Host "  VIP_REALTIME_MODEL [gpt-realtime]"
$Txt = Read-Host "  VIP_TEXT_MODEL [gpt-4.1-mini]"
$Tts = Read-Host "  VIP_TTS_MODEL [gpt-4o-mini-tts]"

# Docker Desktop runs Linux containers in a VM and maps bind-mount ownership itself,
# so the Dockerfile's default UID/GID are right on Windows.
$lines = @("OPENAI_API_KEY=$Key")
# Only write overrides that were given: an empty VIP_TEXT_MODEL= would override the default with "".
if ($Rt)  { $lines += "VIP_REALTIME_MODEL=$Rt" }
if ($Txt) { $lines += "VIP_TEXT_MODEL=$Txt" }
if ($Tts) { $lines += "VIP_TTS_MODEL=$Tts" }
$lines += 'UID=1000', 'GID=1000'

# LF endings and no BOM, so docker compose reads the values exactly.
[IO.File]::WriteAllText($EnvFile, (($lines -join "`n") + "`n"), (New-Object Text.UTF8Encoding $false))

$state = if ($Key) { 'key set' } else { 'no key: offline mode' }
Write-Host "Wrote $EnvFile ($state)"
