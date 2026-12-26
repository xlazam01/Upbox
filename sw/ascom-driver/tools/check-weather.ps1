# SPDX-License-Identifier: GPL-3.0-or-later
#
# Checks the weather device of the registered driver with a real UpBox and its Ambient Sensor. It asks you to unplug the
# sensor and to plug it in again, and switches nothing. NINA can be connected at the same time.
#   powershell -ExecutionPolicy Bypass -File check-weather.ps1
. "$PSScriptRoot\common.ps1"

function Get-Air { 'Temperature', 'Humidity', 'DewPoint' | ForEach-Object { Get-Property $weather $_ } }
function Test-NoAir { -not ('Temperature', 'Humidity', 'DewPoint' | Where-Object { (Get-ErrorCode { Get-Property $weather $_ }) -ne $valueNotSet }) }
function Test-Air { -not ('Temperature', 'Humidity', 'DewPoint' | Where-Object { Get-Failure { Get-Property $weather $_ } }) }
function Show-Air([string] $when) { Write-Output ('      {0}: {1} C, {2} %, dew point {3} C' -f @(@($when) + @(Get-Air))) }

$profileStore = New-Object -ComObject ASCOM.Utilities.Profile
$profileStore.DeviceType = 'Switch'
if ($profileStore.GetValue($switchId, 'SimulatorAddress', '', '')) { throw 'SimulatorAddress is set, so the driver would not use a box' }
$wasRunning = [bool] (Get-Server)
$weather = New-Object -ComObject $weatherId
try {
    Set-Property $weather 'Connected' $true
    Check 'the sensor is plugged in and all three values are there' (Wait-Until { Test-Air } 15)
    if (-not (Test-Air)) { throw 'Plug in the Ambient Sensor and start again' }
    Show-Air 'now'

    Write-Output '>>>   Unplug the Ambient Sensor now (within 15 minutes)'
    Check 'unplugged: none of the three has a value' (Wait-Until { Test-NoAir } 900)
    Check "the device stays connected, last value $($weather.TimeSinceLastUpdate('')) s ago" $weather.Connected
    Write-Output '>>>   Plug it in again now (within 15 minutes)'
    Check 'plugged in: all three are back' (Wait-Until { Test-Air } 900)
    Check 'without connecting again' $weather.Connected
    Show-Air 'now'
}
finally { Remove-Device $weather }

if ($wasRunning) { # another program still has the driver process
    if ($script:failed) { Write-Output "$script:failed failed"; exit 1 }
    Write-Output 'All passed'
}
else { Complete-Check }
