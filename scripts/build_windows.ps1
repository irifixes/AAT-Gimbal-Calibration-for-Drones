# Builds the Windows .exe. Used by CI, and works on any PC with Python 3.10+:
#   powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program $Arguments failed with code $LASTEXITCODE" }
}

$Python = "python"
if (-not $env:CI) {
    Invoke-Checked "python" @("-m", "venv", ".venv")
    $Python = ".venv\Scripts\python.exe"
    Invoke-Checked $Python @("-m", "pip", "install", "--quiet", "-r", "requirements-dev.txt")
}

Invoke-Checked $Python @("-m", "pytest", "-q")
Invoke-Checked $Python @("-m", "PyInstaller", "--noconfirm", "--clean", "packaging\windows.spec")

# The app has no console, so the self-test writes its result to a file
$Report = Join-Path (Get-Location) "build\self-test.json"
$Test = Start-Process "dist\AAT-Gimbal-Calibration-Windows.exe" -ArgumentList "--self-test", "`"$Report`"" -Wait -PassThru
if (Test-Path $Report) { Get-Content $Report }
if ($Test.ExitCode -ne 0) { throw "The built app failed its self-test (code $($Test.ExitCode))" }
Write-Host "Built dist\AAT-Gimbal-Calibration-Windows.exe"
