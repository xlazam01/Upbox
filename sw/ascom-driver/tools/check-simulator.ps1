# SPDX-License-Identifier: GPL-3.0-or-later
#
# Uses the registered driver through COM, as NINA does, against the UpBox simulator (fw/sim). No box is needed or used.
#   powershell -ExecutionPolicy Bypass -File check-simulator.ps1 -Simulator <path of the simulator program>
param([Parameter(Mandatory)] [string] $Simulator)
. "$PSScriptRoot\common.ps1"

$progId = $switchId

# A device that cannot be used must refuse both ways of connecting, with the reason.
function Test-Refusal([string] $id, [string] $case, [string] $reason) {
    $d = New-Object -ComObject $id
    try {
        $e = Get-Failure { Set-Property $d 'Connected' $true }
        Check "$id, ${case}: $($e.Message)" ($e -and $e.Message.Contains($reason))
        Check "$id, ${case}: Connected is false" (-not (Get-Property $d 'Connected'))
        $d.Connect()
        $script:late = $null
        $null = Wait-Until { $script:late = Get-Failure { Get-Property $d 'Connecting' }; $script:late }
        Check "$id, ${case}: Connect() ends with the same reason" ($script:late -and $script:late.Message -eq $e.Message)
    }
    finally { Remove-Device $d }
}

$profileStore = Open-Profile
$sim, $port = Open-Simulator $Simulator
$device = $null
try {
    Send-Box $port ':52,po.2.name,Camera#'
    $chosen = $profileStore.GetValue($progId, 'BoxSerial', '', '')
    $profileStore.WriteValue($progId, 'SimulatorAddress', "tcp://127.0.0.1:$port", '')

    $device = New-Object -ComObject $progId
    Check "$(8 * [IntPtr]::Size)-bit client: InterfaceVersion is 3" ($device.InterfaceVersion -eq 3)
    Check 'not connected: MaxSwitch throws NotConnected' ((Get-ErrorCode { Get-Property $device 'MaxSwitch' }) -eq $notConnected)

    $device.Connect()
    Check 'Connect() ends with Connecting = false and Connected = true' ((Wait-Until { -not $device.Connecting }) -and $device.Connected)
    Check 'twenty-three switches' ($device.MaxSwitch -eq 23)
    $names = 0..2 | ForEach-Object { $device.GetSwitchName($_) }
    Check "names: $($names -join ', ')" (($names -join ',') -eq 'Host Output,Camera,Power Output 3')
    $states = 0..2 | ForEach-Object { $device.GetSwitch($_) }
    Check "states: $($states -join ', ')" (($states -join ',') -eq 'True,False,False')
    $currents = 10..12 | ForEach-Object { $device.GetSwitchValue($_) }
    Check "currents: $($currents -join ', ') A" ($currents[0] -gt 1.4 -and $currents[0] -lt 1.6 -and $currents[1] -eq 0 -and $currents[2] -eq 0)
    Check "a current is read-only: $($device.GetSwitchName(11))" (-not $device.CanWrite(11) -and $device.GetSwitchName(11) -eq 'Camera current')

    foreach ($id in 1, 2) {
        Check "switch $id can be written" $device.CanWrite($id)
        $device.SetSwitch($id, $true)
        Check "switch $id is on" ($device.GetSwitch($id) -and $device.GetSwitchValue($id) -eq 1)
        $device.SetSwitch($id, $false)
        Check "switch $id is off" (-not $device.GetSwitch($id) -and $device.GetSwitchValue($id) -eq 0)
        $device.SetAsync($id, $true)
        Check "switch $id is on, asynchronously" ((Wait-Until { $device.StateChangeComplete($id) }) -and $device.GetSwitch($id))
        $device.SetAsyncValue($id, 0)
        Check "switch $id is off, asynchronously" ((Wait-Until { $device.StateChangeComplete($id) }) -and -not $device.GetSwitch($id))
    }

    $device.SetSwitch(1, $true)
    Check 'the current of switch 1 shows while it is on' (Wait-Until { $device.GetSwitchValue(11) -gt 0.75 -and $device.GetSwitchValue(11) -lt 0.85 })
    Check 'the input is read' ($device.GetSwitchValue(7) -eq 12 -and $device.GetSwitchValue(8) -gt 1 -and $device.GetSwitchValue(9) -gt 12)
    Check 'without sensors the readings are at their minimum' ($device.GetSwitchValue(15) -eq -100 -and $device.GetSwitchValue(20) -eq -100 -and $device.GetSwitchValue(21) -eq -1)
    $sim.StandardInput.WriteLine('probe 1 5.2')
    $sim.StandardInput.WriteLine('ambient 8 93')
    Check 'and they follow when the sensors are plugged in' (Wait-Until { $device.GetSwitchValue(15) -eq 5.2 -and $device.GetSwitchValue(20) -eq 8 -and $device.GetSwitchValue(21) -eq 93 } 15)
    $sim.StandardInput.WriteLine('short 2')
    Check 'a short: switch 1 reads off' (Wait-Until { -not $device.GetSwitch(1) })
    Check "a short: $($device.GetSwitchDescription(1))" ($device.GetSwitchDescription(1) -like '*short circuit*')
    $e = Get-Failure { $device.SetSwitch(1, $true) }
    Check "while it is there, switching on fails: $($e.Message)" ($e -and $e.Message -like '*short circuit*')
    $sim.StandardInput.WriteLine('load 2 800')
    Start-Sleep -Milliseconds 100
    Check 'without the short, switch 1 still reads off' (-not $device.GetSwitch(1))
    $device.SetSwitch(1, $true)
    Check 'and switching it on is enough' $device.GetSwitch(1)
    $sim.StandardInput.WriteLine('short 2')
    Check 'a second short: switch 1 reads off' (Wait-Until { -not $device.GetSwitch(1) })
    $sim.StandardInput.WriteLine('load 2 800')
    Start-Sleep -Milliseconds 100
    $device.SetSwitch(1, $false)
    Check 'switching it off clears it too, and it stays off' (-not $device.GetSwitch(1) -and $device.GetSwitchDescription(1) -notlike '*switched off*')

    $dewNames = 3..6 | ForEach-Object { $device.GetSwitchName($_) }
    Check "dew: $($dewNames -join ', ')" (($dewNames -join ',') -eq 'Dew 1,Dew 2,Dew 1 automatic,Dew 2 automatic')
    $places = 0..($device.MaxSwitch - 1) | Where-Object { $device.CanWrite($_) }
    Check "the places in the list of NINA are the switches $($places -join ', ')" (($places -join ',') -eq '1,2,3,4,5,6')
    $device.SetSwitchValue(3, 40)
    Check 'dew: 40 % reads back and is manual' ($device.GetSwitchValue(3) -eq 40 -and $device.GetSwitchValue(5) -eq 0)
    $device.SetSwitchValue(5, 1)
    Check 'dew: automatic reads back' ($device.GetSwitchValue(5) -eq 1 -and $device.CommandString(':65#', $true) -like 'D,2,1,2,*')
    $device.SetSwitchValue(5, 0)
    Check 'dew: automatic off returns to 40 %' ($device.GetSwitchValue(3) -eq 40 -and $device.CommandString(':65#', $true) -like 'D,2,1,1,40,*')
    $null = $device.CommandString(':52,dew.1.max,60#', $true)
    $device.SetSwitchValue(3, 80)
    Check 'dew: a limited level reads as it was set' ($device.GetSwitchValue(3) -eq 80 -and $device.CommandString(':65#', $true) -like 'D,2,1,1,60,*')
    $sim.StandardInput.WriteLine('dewshort 1')
    Check 'dew: a short reads off' (Wait-Until { $device.GetSwitchValue(3) -eq 0 })
    $e = Get-Failure { $device.SetSwitchValue(3, 40) }
    Check "dew: while it is there, 40 % fails: $($e.Message)" ($e -and $e.Message -like '*short circuit*')
    $sim.StandardInput.WriteLine('dewload 1 1200')
    Start-Sleep -Milliseconds 100
    $device.SetSwitchValue(3, 40)
    Check 'dew: without the short, 40 % is enough' ($device.GetSwitchValue(3) -eq 40)
    $device.SetSwitchValue(3, 0)
    Check 'dew: 0 switches it off' ($device.GetSwitchValue(3) -eq 0 -and $device.CommandString(':65#', $true) -like 'D,2,0,0,0,*')
    Check 'dew: 101 % throws InvalidValue' ((Get-ErrorCode { $device.SetSwitchValue(3, 101) }) -eq $invalidValue)

    Check 'the protected switch 0 cannot be written' (-not $device.CanWrite(0))
    Check 'SetSwitch(0, false) throws NotImplemented' ((Get-ErrorCode { $device.SetSwitch(0, $false) }) -eq $notImplemented)
    Check 'SetSwitchValue(0, 0) throws NotImplemented' ((Get-ErrorCode { $device.SetSwitchValue(0, 0) }) -eq $notImplemented)
    Check 'CommandString returns the answer of the box' ($device.CommandString(':32#', $true) -like 'UPBOX,*')
    $refusals = ':61,1,0,F#', ':31#', ':54,Test,1#'
    foreach ($refused in $refusals) {
        Check "CommandString($refused) throws InvalidOperation" ((Get-ErrorCode { $device.CommandString($refused, $true) }) -eq $invalidOperation)
        Check "UpBox:Raw $refused is not sent" (($device.Action('UpBox:Raw', $refused) | ConvertFrom-Json).outcome -eq 'NotSent')
    }
    $actions = @($device.SupportedActions)
    Check "SupportedActions: $($actions -join ', ')" ($actions.Count -eq 8 -and $actions -contains 'UpBox:Snapshot')
    $second = New-Object -ComObject $progId
    $second.Connected = $true
    $null = $second.CommandString(':52,po.2.name,Mount#', $true)
    Check 'a setting changed by one program shows up in the other' (Wait-Until { $device.GetSwitchName(1) -eq 'Mount' })
    $snapshot = $device.Action('UpBox:Snapshot', '') | ConvertFrom-Json
    Check "UpBox:Snapshot: $($snapshot.connection), $($snapshot.devices) devices" ($snapshot.connection -eq 'Connected' -and $snapshot.devices -eq 2)
    $log = $device.Action('UpBox:Log', '') | ConvertFrom-Json
    Check 'UpBox:Log has the command of the other program' ($log.command -contains ':52,po.2.name,Mount#')
    Check 'UpBox:Log has none of the refused commands' (-not ($log.command | Where-Object { $_ -in $refusals }))
    $second.Connected = $false
    Remove-Device $second
    Check 'the protected switch 0 is still on' $device.GetSwitch(0)
    Check 'GetSwitch(23) throws InvalidValue' ((Get-ErrorCode { $device.GetSwitch(23) }) -eq $invalidValue)
    $state = @($device.DeviceState | ForEach-Object { $_.Name })
    Check "DeviceState has $($state.Count) values" ($state.Count -eq 70 -and $state -contains 'GetSwitch22' -and $state -contains 'TimeStamp')

    $device.Disconnect()
    Check 'Disconnect() ends with Connected = false' ((Wait-Until { -not $device.Connecting }) -and -not $device.Connected)

    $device.Connected = $true
    Check 'Connected = true connects again' $device.Connected
    $device.Connected = $false
    Check 'Connected = false disconnects' (-not $device.Connected)

    # The weather device, together with the Switch device in the same driver process.
    $weather = New-Object -ComObject $weatherId
    Check "$weatherId is '$($weather.Name)', InterfaceVersion 2" ((Get-Property $weather 'InterfaceVersion') -eq 2)
    Check 'not connected: Temperature throws NotConnected' ((Get-ErrorCode { Get-Property $weather 'Temperature' }) -eq $notConnected)
    Check "not connected: SensorDescription is '$($weather.SensorDescription('temperature'))'" ($weather.SensorDescription('temperature') -like '*temperature*')
    $weather.Connect()
    Check 'Connect() ends with Connecting = false and Connected = true' ((Wait-Until { -not $weather.Connecting }) -and $weather.Connected)
    $device.Connected = $true
    Check 'both devices are connected, by one driver process' ($device.Connected -and $weather.Connected -and @(Get-Server).Count -eq 1)
    Check "weather: $($weather.Temperature) C, $($weather.Humidity) %, dew point $($weather.DewPoint) C" (
        $weather.Temperature -eq 8 -and $weather.Humidity -eq 93 -and $weather.DewPoint -gt 6 -and $weather.DewPoint -lt 8)
    Check 'the switches 20 to 22 show the same' (
        $device.GetSwitchValue(20) -eq $weather.Temperature -and $device.GetSwitchValue(21) -eq $weather.Humidity -and $device.GetSwitchValue(22) -eq $weather.DewPoint)
    $weather.Refresh()
    $age = $weather.TimeSinceLastUpdate('Temperature')
    Check "TimeSinceLastUpdate after Refresh: $age s" ($age -ge 0 -and $age -lt 5)
    Check 'AveragePeriod is 0 and nothing else' ($weather.AveragePeriod -eq 0 -and (Get-ErrorCode { Set-Property $weather 'AveragePeriod' 5.0 }) -eq $invalidValue)
    Check 'WindSpeed throws NotImplemented' ((Get-ErrorCode { Get-Property $weather 'WindSpeed' }) -eq $notImplemented)
    $state = @($weather.DeviceState | ForEach-Object { $_.Name })
    Check "DeviceState has $($state -join ', ')" (($state -join ',') -eq 'Temperature,Humidity,DewPoint,TimeStamp')

    foreach ($d in $device, $weather) {
        $time = ($d.DeviceState | Where-Object { $_.Name -eq 'TimeStamp' }).Value
        Check "$($d.Name): TimeStamp $time is local time" ([Math]::Abs(((Get-Date) - $time).TotalSeconds) -lt 60)
    }

    $sim.StandardInput.WriteLine('ambient none')
    Check 'unplugged: Temperature throws ValueNotSet' (Wait-Until { (Get-ErrorCode { Get-Property $weather 'Temperature' }) -eq $valueNotSet } 25)
    Check 'and the device stays connected' $weather.Connected
    Check 'DeviceState is empty then' (@($weather.DeviceState | ForEach-Object { $_.Name }).Count -eq 0)
    $sim.StandardInput.WriteLine('ambient -5 80')
    Check 'plugged in: the values are back' (Wait-Until { -not (Get-Failure { Get-Property $weather 'Temperature' }) -and $weather.Temperature -eq -5 } 15)

    $device.Disconnect()
    Check 'the Switch device disconnects, the weather device works on' (-not $device.Connected -and $weather.Connected -and $weather.Temperature -eq -5)
    Remove-Device $device
    Start-Sleep -Seconds 8 # longer than the driver process stays without devices
    Check 'without the Switch device the driver process stays' (@(Get-Server).Count -eq 1 -and $weather.Temperature -eq -5)
    $device = New-Object -ComObject $progId
    $device.Connected = $true
    Remove-Device $weather
    Check 'the weather device goes, the Switch device works on' ($device.Connected -and $device.GetSwitch(0))
    $device.Connected = $false
    # The weather device was released without disconnecting, so the driver lets go of the simulator only when it cleans up.
    # Until then the simulator would drop what Send-Box sends.
    Check 'the port is free after a release without disconnecting' (Wait-Box $port ':25#' 'OK')

    # The other devices: each says at once what is missing.
    $all = 'Focuser', 'Focuser2', 'Rotator', 'CoverCalibrator' | ForEach-Object { "ASCOM.UpBox.$_" }
    $version = @{ 'ASCOM.UpBox.Focuser' = 4; 'ASCOM.UpBox.Focuser2' = 4; 'ASCOM.UpBox.Rotator' = 4 }
    foreach ($id in $all) {
        $other = New-Object -ComObject $id
        $wanted = if ($version[$id]) { $version[$id] } else { 2 }
        Check "$id is '$($other.Name)', InterfaceVersion $wanted" ((Get-Property $other 'InterfaceVersion') -eq $wanted)
        Remove-Device $other
    }

    Test-Refusal $all[0] 'not fitted' 'mot.1.fitted = 0'
    Test-Refusal $all[1] 'not fitted' 'mot.2.fitted = 0'
    Test-Refusal $all[2] 'not fitted' 'mot.2.fitted = 0'
    Test-Refusal $all[3] 'not fitted' 'fp.fitted = 0'

    Send-Box $port ':52,fp.fitted,1#:52,mot.1.fitted,1#:52,mot.2.fitted,1#'
    Test-Refusal $all[0] 'fitted' 'cannot move a focuser yet'
    Test-Refusal $all[1] 'fitted' 'cannot move a focuser yet'
    Test-Refusal $all[2] 'role of a focuser' 'mot.2.role = 0'
    Test-Refusal $all[3] 'fitted' 'cannot use a Flat Panel Cover yet'

    Send-Box $port ':52,mot.2.role,1#'
    Test-Refusal $all[1] 'role of a rotator' 'mot.2.role = 1'
    Test-Refusal $all[2] 'fitted' 'cannot move a rotator yet'

    Send-Box $port ':52,mot.2.role,0#:52,mot.3.fitted,1#'
    Test-Refusal $all[2] 'on channel 3' 'no Extension Module'

    Check 'the simulator did not become the remembered box' ($profileStore.GetValue($progId, 'BoxSerial', '', '') -eq $chosen)
}
finally {
    Remove-Device $device
    $profileStore.DeleteValue($progId, 'SimulatorAddress', '')
    if (-not $sim.HasExited) { $sim.Kill() }
}

Complete-Check
