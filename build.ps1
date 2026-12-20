# Run in an activated Python environment with requirements.txt and PyInstaller.
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (-not (Test-Path -LiteralPath '.\tectonic.exe')) {
        throw 'Place tectonic.exe in the project root before packaging.'
    }
    python -m PyInstaller --noconfirm --onefile --windowed --noupx --name LatexTableMiner --icon assets/ltminer.ico --add-data "ui:ui" --add-binary "tectonic.exe:." main.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller exited with $LASTEXITCODE" }
} finally {
    Pop-Location
}
