# Installs what PotatoCut needs on Windows. Safe to run again.
# Run from the repository folder:  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$packages = @(
    @{ Command = "node";   Id = "OpenJS.NodeJS.LTS" },
    @{ Command = "ffmpeg"; Id = "Gyan.FFmpeg" },
    @{ Command = "uv";     Id = "astral-sh.uv" }
)
foreach ($p in $packages) {
    if (Get-Command $p.Command -ErrorAction SilentlyContinue) {
        Write-Host "ok      $($p.Command)"
    } else {
        Write-Host "install $($p.Command)"
        winget install --exact --id $p.Id --accept-source-agreements --accept-package-agreements
        if ($LASTEXITCODE -ne 0) { throw "winget could not install $($p.Id)" }
    }
}
# Pick up programs installed a moment ago
$env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")

$node = [version]((node --version).TrimStart("v"))
if ($node -lt [version]"22.19.0") { throw "Node $node is too old. Run: winget upgrade OpenJS.NodeJS.LTS" }

if (-not (Test-Path .venv)) { uv venv --python 3.13; if ($LASTEXITCODE -ne 0) { throw "Could not create the Python environment" } }
uv pip install --python .venv\Scripts\python.exe -e ".[voice]"
if ($LASTEXITCODE -ne 0) { throw "Could not install PotatoCut" }

.venv\Scripts\potatocut doctor
Write-Host ""
Write-Host "Ready. Open Claude Code in this folder and say: edit my video C:\path\to\video.mp4"
