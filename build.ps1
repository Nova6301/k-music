# Builds dist\K-Music-Setup.exe. Needs Python 3.13 with requirements-windows.txt, Deno and Inno Setup 6.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force bin | Out-Null
Copy-Item (Get-Command deno).Source bin\deno.exe -Force
python -m PyInstaller --noconfirm --log-level WARN --windowed --noupx --name 'K Music' --icon assets\icon.ico `
    --add-binary 'bin\deno.exe;bin' --add-data 'assets\icon.ico;assets' --add-data 'ui.html;.' `
    --collect-submodules yt_dlp --collect-all yt_dlp_ejs --collect-data ytmusicapi --collect-all shazamio --collect-all shazamio_core --collect-all soundcard --collect-all spotify_scraper --hidden-import clr `
    --exclude-module mutagen --exclude-module tkinter --exclude-module setuptools --exclude-module pip desktop.py
if ($LASTEXITCODE) { throw 'Build failed' }
$iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" | Where-Object { Test-Path $_ } | Select-Object -First 1
& $iscc /Qp setup.iss
if ($LASTEXITCODE) { throw 'Installer build failed' }
$sum = (Get-FileHash dist\K-Music-Setup.exe).Hash.ToLower()
[IO.File]::WriteAllText("$PSScriptRoot\dist\SHA256SUMS.txt", "$sum  K-Music-Setup.exe`n")
