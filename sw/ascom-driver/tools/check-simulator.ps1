# SPDX-License-Identifier: GPL-3.0-or-later
#
# Uses the registered driver through COM, as NINA does, against the UpBox simulator (fw/sim). No box is needed or used.
#   powershell -ExecutionPolicy Bypass -File check-simulator.ps1 -Simulator <path of the simulator program>
param([Parameter(Mandatory)] [string] $Simulator)
$ErrorActionPreference = 'Stop'

$progId = 'ASCOM.UpBox.Switch'
$notImplemented = 0x80040400; $invalidValue = 0x80040401; $notConnected = 0x80040407
$script:failed = 0

function Check([string] $what, [bool] $ok) {
    Write-Output "$(if ($ok) { 'PASS' } else { 'FAIL' })  $what"
    if (-not $ok) { $script:failed++ }
}

function Get-ErrorCode([scriptblock] $call) {
    try { $null = & $call; return 0 }
    catch {
        $e = $_.Exception
        while ($e.InnerException) { $e = $e.InnerException }
        return $e.HResult
    }
}

function Wait-Until([scriptblock] $condition, [int] $seconds = 10) {
    $end = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $end) { if (& $condition) { return $true }; Start-Sleep -Milliseconds 50 }
    return $false
}

function Get-Server { Get-Process UpBox.Ascom.Server -ErrorAction SilentlyContinue }

$start = [Diagnostics.ProcessStartInfo]::new((Resolve-Path $Simulator).Path, '--port 0')
$start.UseShellExecute = $false
$start.RedirectStandardOutput = $true
$sim = [Diagnostics.Process]::Start($start)
$profileStore = New-Object -ComObject ASCOM.Utilities.Profile
$profileStore.DeviceType = 'Switch'
$device = $null
try {
    if (-not $profileStore.IsRegistered($progId)) { throw "$progId is not registered" }
    if (Get-Server) { throw 'The driver is in use. Disconnect the other programs first.' }
    if ($sim.StandardOutput.ReadLine() -notmatch 'socket://127\.0\.0\.1:(\d+)') { throw 'The simulator does not start' }
    $port = [int] $Matches[1]

    # Give output 2 a name, as the Control App would.
    $tcp = [Net.Sockets.TcpClient]::new('127.0.0.1', $port)
    $bytes = [Text.Encoding]::ASCII.GetBytes(':32#:52,po.2.name,Camera#')
    $tcp.GetStream().Write($bytes, 0, $bytes.Length)
    Start-Sleep -Milliseconds 300
    $tcp.Close()

    $profileStore.WriteValue($progId, 'SimulatorAddress', "tcp://127.0.0.1:$port", '')

    $device = New-Object -ComObject $progId
    Check "$(8 * [IntPtr]::Size)-bit client: InterfaceVersion is 3" ($device.InterfaceVersion -eq 3)
    # PowerShell itself turns an error of a COM property into $null
    $maxSwitch = { [__ComObject].InvokeMember('MaxSwitch', 'GetProperty', $null, $device, $null) }
    Check 'not connected: MaxSwitch throws NotConnected' ((Get-ErrorCode $maxSwitch) -eq $notConnected)

    $device.Connect()
    Check 'Connect() ends with Connecting = false and Connected = true' ((Wait-Until { -not $device.Connecting }) -and $device.Connected)
    Check 'three switches' ($device.MaxSwitch -eq 3)
    $names = 0..2 | ForEach-Object { $device.GetSwitchName($_) }
    Check "names: $($names -join ', ')" (($names -join ',') -eq 'Host Output,Camera,Power Output 3')
    $states = 0..2 | ForEach-Object { $device.GetSwitch($_) }
    Check "states: $($states -join ', ')" (($states -join ',') -eq 'True,False,False')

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

    Check 'the protected switch 0 cannot be written' (-not $device.CanWrite(0))
    Check 'SetSwitch(0, false) throws NotImplemented' ((Get-ErrorCode { $device.SetSwitch(0, $false) }) -eq $notImplemented)
    Check 'SetSwitchValue(0, 0) throws NotImplemented' ((Get-ErrorCode { $device.SetSwitchValue(0, 0) }) -eq $notImplemented)
    Check 'CommandString throws NotImplemented' ((Get-ErrorCode { $device.CommandString(':61,1,0,F#', $true) }) -eq $notImplemented)
    Check 'the protected switch 0 is still on' $device.GetSwitch(0)
    Check 'GetSwitch(3) throws InvalidValue' ((Get-ErrorCode { $device.GetSwitch(3) }) -eq $invalidValue)
    $state = @($device.DeviceState | ForEach-Object { $_.Name })
    Check "DeviceState has $($state.Count) values" ($state.Count -eq 10 -and $state -contains 'GetSwitch2' -and $state -contains 'TimeStamp')

    $device.Disconnect()
    Check 'Disconnect() ends with Connected = false' ((Wait-Until { -not $device.Connecting }) -and -not $device.Connected)

    $device.Connected = $true
    Check 'Connected = true connects again' $device.Connected
    $device.Connected = $false
    Check 'Connected = false disconnects' (-not $device.Connected)
}
finally {
    if ($device) { $null = [Runtime.InteropServices.Marshal]::FinalReleaseComObject($device) }
    if ($profileStore.IsRegistered($progId)) { $profileStore.DeleteValue($progId, 'SimulatorAddress', '') }
    if (-not $sim.HasExited) { $sim.Kill() }
}

Check 'the driver process ends by itself' (Wait-Until { -not (Get-Server) } 15)
if ($script:failed) { Write-Output "$script:failed failed"; exit 1 }
Write-Output 'All passed'
