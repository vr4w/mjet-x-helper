# Runs exclusively in a disposable GitHub-hosted Windows job.
param([Parameter(Mandatory)][string]$Version)
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') {
    throw 'Dieser Installationstest benötigt einen temporären GitHub-Runner.'
}
$target = Join-Path $env:RUNNER_TEMP 'MPRINT upgrade test'
New-Item $target -ItemType Directory | Out-Null
$exe = Join-Path $target 'MJETXHelper.exe'
$config = Join-Path $target 'helper_config.json'
$registration = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{7D17B773-CA8D-4C6C-9C52-A34BE5856512}_is1'
if (Test-Path -LiteralPath $registration) { throw 'Runner enthält bereits eine Helper-Installation.' }

function Install-Helper($setup, $arguments) {
    $proc = Start-Process $setup -ArgumentList $arguments -PassThru
    if (!$proc.WaitForExit(120000) -or $proc.ExitCode -ne 0) { throw "Setup fehlgeschlagen ($($proc.ExitCode))." }
}

function Confirm-Version($expected) {
    $entry = Get-ItemProperty -LiteralPath $registration
    if ($entry.DisplayVersion -ne $expected -or $entry.InstallLocation.TrimEnd('\') -ne $target -or !(Test-Path $exe)) {
        throw "Installation $expected fehlt im ursprünglichen Ziel."
    }
}

function Confirm-AndCloseTestApp {
    $procs = @()
    for ($i = 0; $i -lt 30; $i++) {
        $procs = @(Get-Process -Name MJETXHelper -ErrorAction SilentlyContinue | Where-Object Path -eq $exe)
        if ($procs.Count -gt 0) { break }
        Start-Sleep -Seconds 1
    }
    if ($procs.Count -eq 0) { throw 'Automatischer Start des Helpers nach der Installation fehlt.' }
    for ($i = 0; $i -lt 10; $i++) {
        $procs | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 500
        $procs = @(Get-Process -Name MJETXHelper -ErrorAction SilentlyContinue | Where-Object Path -eq $exe)
        if ($procs.Count -eq 0) { return }
    }
    throw 'Die Testinstallation ist noch geöffnet.'
}

$baseline = Join-Path $env:RUNNER_TEMP 'MJETXHelper_Setup_v1.12.exe'
Invoke-WebRequest 'https://github.com/vr4w/mjet-x-helper/releases/download/v1.12/MJETXHelper_Setup_v1.12.exe' -OutFile $baseline
if ((Get-FileHash $baseline).Hash -ne '6d481feb3852488545f6bf05fb8d43dc67030d89e66242db03f98fb86cd4029d') {
    throw 'Der veröffentlichte 1.12-Installer stimmt nicht mit dem Referenzdigest überein.'
}
$fixture = Join-Path $target 'fixture'
New-Item $fixture -ItemType Directory | Out-Null
python -c "from test_release.customer_trial import fixture; from pathlib import Path; import sys,json; config,_=fixture(Path(sys.argv[1])); Path(sys.argv[2]).write_text(json.dumps(config),encoding='utf-8')" $fixture $config
if ($LASTEXITCODE -ne 0) { throw 'Testkonfiguration fehlt.' }
Install-Helper $baseline "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=`"$target`""
Confirm-Version '1.12'
Confirm-AndCloseTestApp
$before = @{}
foreach ($file in @((Get-Item $config)) + @(Get-ChildItem $fixture -File -Recurse)) {
    $before[$file.FullName] = (Get-FileHash $file.FullName).Hash
}
$setup = Get-Item "installer_dist/MJETXHelper_Setup_v$Version.exe"
# The arguments match the updater shipped in version 1.12 exactly.
Install-Helper $setup.FullName '/SILENT /NORESTART /SP-'
Confirm-Version $Version
Confirm-AndCloseTestApp
foreach ($path in $before.Keys) {
    if ((Get-FileHash -LiteralPath $path).Hash -ne $before[$path]) { throw "Testdaten nach Upgrade verändert: $path" }
}
$report = Join-Path $env:RUNNER_TEMP 'MPRINT-picker-result.txt'
$app = Start-Process $exe -ArgumentList "--color-picker-self-test `"$report`"" -PassThru
if (!$app.WaitForExit(90000)) { throw 'Zeitlimit beim installierten Color-Picker-Selbsttest.' }
if (!(Test-Path $report)) { throw "Selbsttest lieferte keinen Bericht (Exit $($app.ExitCode))." }
$result = Get-Content $report -Raw
if ($app.ExitCode -ne 0 -or $result -ne "OK $Version") { throw "Selbsttest fehlgeschlagen: $result" }
Write-Host "Upgrade 1.12 -> $Version, Installationspfad, Testdaten und installierter Color Picker bestätigt."
Write-Host "Installer SHA256 $((Get-FileHash $setup.FullName).Hash)"
