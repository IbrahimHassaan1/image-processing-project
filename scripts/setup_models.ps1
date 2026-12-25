# =============================================================================
# Provision the AI super-resolution engines (Real-ESRGAN) for the puzzle app.
#
# What it does:
#   1. Installs CUDA-enabled PyTorch + Real-ESRGAN + basicsr (unless -SkipPip).
#   2. Downloads the official pretrained weights into ./models with the exact
#      filenames the backend's engine loader expects.
#   3. Verifies the install by importing the packages and reporting which
#      quality modes (Fast / Balanced / Illustration / Best) are now live.
#
# Run it in a PowerShell window on the machine that will do the upscaling:
#     powershell -ExecutionPolicy Bypass -File scripts\setup_models.ps1
#
# Flags:
#   -Cuda <ver>   CUDA major for the torch wheel (118 or 121, default 121).
#   -SkipPip      Only download weights (packages already installed).
#   -OnlyX4plus   Skip the compact/anime downloads.
#
# Weights are downloaded from the official Xin Tao Real-ESRGAN GitHub releases.
# They are released for use under the Apache-2.0 license; keep models/LICENSES.md
# up to date if you redistribute (research R3, task T0.3 licence gate).
# =============================================================================

[CmdletBinding()]
param(
    [ValidateSet("118", "121")] [string]$Cuda = "121",
    [switch]$SkipPip,
    [switch]$OnlyX4plus
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$ModelsDir = Join-Path $RepoRoot "models"
New-Item -ItemType Directory -Force -Path $ModelsDir | Out-Null

function Get-Weight([string]$url, [string]$destName) {
    $dest = Join-Path $ModelsDir $destName
    if (Test-Path $dest) {
        Write-Host "  [skip] $destName already present." -ForegroundColor DarkGray
        return
    }
    Write-Host "  [get ] $destName" -ForegroundColor Cyan
    $ProgressPreference = "SilentlyContinue"
    Invoke-WebRequest -Uri $url -OutFile $dest -UseBasicParsing
    $mb = [math]::Round((Get-Item $dest).Length / 1MB, 1)
    Write-Host "        -> $mb MB" -ForegroundColor DarkGray
}

# ---- 1. Python packages (GPU) ----------------------------------------------
if (-not $SkipPip) {
    $index = "https://download.pytorch.org/whl/cu$Cuda"
    Write-Host "`n[1/3] Installing CUDA PyTorch + Real-ESRGAN ($index)" -ForegroundColor Yellow
    python -m pip install --upgrade pip
    python -m pip install torch torchvision --index-url $index
    # realesrgan/basicsr pull the network definitions (RRDBNet, SRVGGNetCompact)
    # and RealESRGANer used by backend/upscale/realesrgan_engine.py.
    python -m pip install "basicsr==1.4.2" "realesrgan==0.3.0"
}

# ---- 2. Official weights ----------------------------------------------------
Write-Host "`n[2/3] Downloading official Real-ESRGAN weights into models\" -ForegroundColor Yellow
$base = "https://github.com/xinntao/Real-ESRGAN/releases/download"
Get-Weight "$base/v0.1.0/RealESRGAN_x4plus.pth" "RealESRGAN_x4plus.pth"          # balanced + best
if (-not $OnlyX4plus) {
    # tiny general model -> saved under the name the compact engine looks for (SRVGGNetCompact)
    Get-Weight "$base/v0.2.5/realesr-general-x4v3.pth" "RealESRGAN_x4plus_compact.pth"
    Get-Weight "$base/v0.2.2/RealESRGAN_x4plus_anime_6B.pth" "RealESRGAN_x4plus_anime_6B.pth"
}

# ---- 3. Verify --------------------------------------------------------------
Write-Host "`n[3/3] Verifying engine availability" -ForegroundColor Yellow
Push-Location $RepoRoot
try {
    python "scripts/check_upscale.py"
}
finally {
    Pop-Location
}

Write-Host "`nDone. If Fast/Balanced/Best show available=True above, restart the backend and" -ForegroundColor Green
Write-Host "the app will use real AI upscaling instead of the Lanczos fallback." -ForegroundColor Green
