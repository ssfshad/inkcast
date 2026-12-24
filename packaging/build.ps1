# Builds InkCast.exe (no Python needed on the user's PC) and zips it for a GitHub release.
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1
# Output: dist\InkCast\InkCast.exe and dist\InkCast-windows-x64.zip

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

Write-Host '== Making a clean build environment'
# Only InkCast's own packages go in, so nothing else installed on this PC ends up in the .exe
$venv = Join-Path $root 'build\venv'
if (-not (Test-Path (Join-Path $venv 'Scripts\python.exe'))) {
    # Prefer the python.org Python via the py launcher: an Anaconda-based environment loads
    # Anaconda's own Qt DLLs and PySide6 fails to start.
    # 3.14 or older first: with 3.15, PyInstaller leaves out a file that the phone camera needs (python3t.dll).
    $made = $false
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in '3.14', '3.13', '3.12', '3') {
            cmd /c "py -$v -c pass >nul 2>&1"
            if ($LASTEXITCODE -eq 0) { py "-$v" -m venv $venv; $made = $true; break }
        }
    }
    if (-not $made) { python -m venv $venv }
    if ($LASTEXITCODE) { throw 'could not create the build environment' }
}
$py = Join-Path $venv 'Scripts\python.exe'
& $py -m pip install --quiet --disable-pip-version-check -r requirements.txt pyinstaller
if ($LASTEXITCODE) { throw 'pip install failed' }
& $py -c 'import PySide6.QtCore'
if ($LASTEXITCODE) {
    throw 'PySide6 does not load in the build environment. Install Python from python.org (not Anaconda), delete build\venv and run this again.'
}

Write-Host '== Drawing the icon'
$ico = Join-Path $root 'build\inkcast.ico'
& $py packaging\make_icon.py $ico
if ($LASTEXITCODE) { throw 'icon failed' }

Write-Host '== Building InkCast.exe'
# A folder build (not --onefile): it starts instantly instead of unpacking ~100 MB on every launch.
& $py -m PyInstaller --noconfirm --clean --windowed --name InkCast --icon $ico `
    --distpath dist --workpath build\pyinstaller --specpath build `
    --exclude-module tkinter `
    --add-data "$root\vendor\selfie_segmentation;vendor\selfie_segmentation" `
    inkcast.py
if ($LASTEXITCODE) { throw 'PyInstaller failed' }

Write-Host '== Adding the launchers and docs'
$app = Join-Path $root 'dist\InkCast'
Copy-Item 'InkCast USB.bat', 'README.md', 'LICENSE' $app
New-Item -ItemType Directory -Force (Join-Path $app 'camera') | Out-Null
Copy-Item 'camera\InkCast Camera.bat', 'camera\get-scrcpy.ps1' (Join-Path $app 'camera')

Write-Host '== Zipping'
$zip = Join-Path $root 'dist\InkCast-windows-x64.zip'
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path $app -DestinationPath $zip
$mb = [math]::Round((Get-Item $zip).Length / 1MB, 1)
Write-Host "== Done: $zip ($mb MB)"
