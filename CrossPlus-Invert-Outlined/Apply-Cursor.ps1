<#
.SYNOPSIS
    Installs and immediately activates the "Cross+ Invert (Outlined)" cursor scheme (no Admin required).
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\Apply-Cursor.ps1
    powershell -ExecutionPolicy Bypass -File .\Apply-Cursor.ps1 -RestoreDefault
#>
param(
    [switch]$RestoreDefault
)

$ErrorActionPreference = "Stop"

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class CursorRefresh {
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SystemParametersInfo(uint uiAction, uint uiParam, IntPtr pvParam, uint fWinIni);
    public static void Reload() {
        SystemParametersInfo(0x0057, 0, IntPtr.Zero, 0x01 | 0x02);
    }
}
"@

$RegPath = "HKCU:\Control Panel\Cursors"

if ($RestoreDefault) {
    $roles = @("Arrow","Help","AppStarting","Wait","Crosshair","IBeam","NWPen","No","SizeNS","SizeWE","SizeNWSE","SizeNESW","SizeAll","UpArrow","Hand","Pin","Person")
    foreach ($r in $roles) {
        Set-ItemProperty -Path $RegPath -Name $r -Value "" -Type ExpandString
    }
    Set-ItemProperty -Path $RegPath -Name "(Default)" -Value "Windows Default"
    Set-ItemProperty -Path $RegPath -Name "Scheme Source" -Value 0
    [CursorRefresh]::Reload()
    Write-Host "Restored Windows Default cursor scheme." -ForegroundColor Green
    exit 0
}

$SrcDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$InstallDir = Join-Path $env:LOCALAPPDATA "Cursors\CrossPlus-Invert-Outlined"
New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null

$Files = @("normal.cur", "help.ani", "working.ani", "busy.ani", "precision.cur", "text.cur", "handwriting.cur", "unavailable.cur", "vertical.cur", "horizontal.cur", "diagonal1.cur", "diagonal2.cur", "move.cur", "alternate.cur", "link.ani", "pin.cur", "person.cur")
foreach ($f in $Files) {
    Copy-Item -Path (Join-Path $SrcDir $f) -Destination (Join-Path $InstallDir $f) -Force
}

$Map = @{
    "Arrow" = Join-Path $InstallDir "normal.cur"
    "Help" = Join-Path $InstallDir "help.ani"
    "AppStarting" = Join-Path $InstallDir "working.ani"
    "Wait" = Join-Path $InstallDir "busy.ani"
    "Crosshair" = Join-Path $InstallDir "precision.cur"
    "IBeam" = Join-Path $InstallDir "text.cur"
    "NWPen" = Join-Path $InstallDir "handwriting.cur"
    "No" = Join-Path $InstallDir "unavailable.cur"
    "SizeNS" = Join-Path $InstallDir "vertical.cur"
    "SizeWE" = Join-Path $InstallDir "horizontal.cur"
    "SizeNWSE" = Join-Path $InstallDir "diagonal1.cur"
    "SizeNESW" = Join-Path $InstallDir "diagonal2.cur"
    "SizeAll" = Join-Path $InstallDir "move.cur"
    "UpArrow" = Join-Path $InstallDir "alternate.cur"
    "Hand" = Join-Path $InstallDir "link.ani"
    "Pin" = Join-Path $InstallDir "pin.cur"
    "Person" = Join-Path $InstallDir "person.cur"
}

foreach ($kv in $Map.GetEnumerator()) {
    Set-ItemProperty -Path $RegPath -Name $kv.Key -Value $kv.Value -Type ExpandString
}

$SchemePath = "HKCU:\Control Panel\Cursors\Schemes"
if (-not (Test-Path $SchemePath)) {
    New-Item -Path $SchemePath -Force | Out-Null
}
$SchemeValue = ($Files | ForEach-Object { Join-Path $InstallDir $_ }) -join ","
Set-ItemProperty -Path $SchemePath -Name "Cross+ Invert (Outlined)" -Value $SchemeValue -Type ExpandString
Set-ItemProperty -Path $RegPath -Name "(Default)" -Value "Cross+ Invert (Outlined)"
Set-ItemProperty -Path $RegPath -Name "Scheme Source" -Value 1

[CursorRefresh]::Reload()
Write-Host "Applied 'Cross+ Invert (Outlined)' cursor scheme! Installed to: $InstallDir" -ForegroundColor Cyan
