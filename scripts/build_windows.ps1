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

# Let a copy of the app update itself, then test what it installed
$Try = Join-Path ([IO.Path]::GetTempPath()) "aat update $PID"
New-Item -ItemType Directory $Try | Out-Null
$Copy = Join-Path $Try "App.exe"
Copy-Item "dist\AAT-Gimbal-Calibration-Windows.exe" $Copy
$Package = Join-Path (Get-Location) "dist\AAT-Gimbal-Calibration-Windows.exe"
$Report = Join-Path $Try "report.json"
Start-Process $Copy -ArgumentList "--self-test-update", "`"$Package`"", "`"$Report`"" -Wait
for ($i = 0; $i -lt 60 -and -not (Test-Path $Report); $i++) { Start-Sleep 2 }
Start-Sleep 1
$Result = Get-Content $Report -Raw
$Result
if ($Result -match "FAILED" -or -not (Test-Path "$Copy.old")) { throw "The app could not update itself" }
Write-Host "Built dist\AAT-Gimbal-Calibration-Windows.exe"
