# SPDX-License-Identifier: GPL-3.0-or-later
#
# Checks with a real UpBox that the registered driver remembers it, finds it again and takes no other one. It switches
# nothing. Run it, move the box to another USB port, and run it again with -Remembered.
#   powershell -ExecutionPolicy Bypass -File check-box.ps1 [-Remembered]
param([switch] $Remembered)
. "$PSScriptRoot\common.ps1"

$noBox = '000000000000'

# A new driver process each time, as after a restart of the PC.
function Connect-Once {
    $null = Wait-Until { -not (Get-Server) } 15
    $device = New-Object -ComObject $switchId
    try {
        $e = Get-Failure { Set-Property $device 'Connected' $true }
        if (-not $e) { $script:names = 0..($device.MaxSwitch - 1) | ForEach-Object { $device.GetSwitchName($_) } }
        return $e
    }
    finally { Remove-Device $device }
}

function Get-Chosen { $profileStore.GetValue($switchId, 'BoxSerial', '', '') }

$profileStore = Open-Profile
if ($profileStore.GetValue($switchId, 'SimulatorAddress', '', '')) { throw 'SimulatorAddress is set, so the driver would not use a box' }
Get-CimInstance Win32_PnPEntity -Filter "PNPDeviceID LIKE 'USB\\VID[_]1209&PID[_]0001\\%'" | ForEach-Object {
    $where = (Get-PnpDeviceProperty -InstanceId $_.PNPDeviceID -KeyName 'DEVPKEY_Device_LocationInfo').Data
    Write-Output "      on USB: $($_.PNPDeviceID), $where"
}

$before = Get-Chosen
if ($Remembered) { Check "a box is remembered: $before" ($before -ne '') }
else { $profileStore.WriteValue($switchId, 'BoxSerial', '', '') }

$e = Connect-Once
Check "connects $($e.Message)" (-not $e)
$serial = Get-Chosen
Check "remembers $serial" ($serial -match '^[0-9A-F]{12}$' -and (-not $Remembered -or $serial -eq $before))
Check "outputs: $($script:names -join ', ')" ($script:names.Count -ge 3)
$e = Connect-Once
Check "a new driver process connects to it again $($e.Message)" (-not $e -and (Get-Chosen) -eq $serial)

try {
    $profileStore.WriteValue($switchId, 'BoxSerial', $noBox, '')
    $e = Connect-Once
    Check "with another box remembered: $($e.Message)" ($e -and $e.Message.Contains($noBox) -and $e.Message.Contains($serial))
    Check 'and that one stays remembered' ((Get-Chosen) -eq $noBox)
}
finally { $profileStore.WriteValue($switchId, 'BoxSerial', $serial, '') }

Complete-Check
