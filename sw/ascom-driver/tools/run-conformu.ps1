# SPDX-License-Identifier: GPL-3.0-or-later
#
# Runs ConformU for every device of the registered driver and stores one report per device in conformance/. It ends with
# exit code 1 if ConformU finds anything.
#   powershell -ExecutionPolicy Bypass -File run-conformu.ps1 -Simulator <path of the simulator program>
#   powershell -ExecutionPolicy Bypass -File run-conformu.ps1 -Box
# -Box uses a real UpBox and SWITCHES its Power Outputs, except the protected ones, and HEATS its Dew Channels with up to
# 100 %. Disconnect what must not be switched or heated.
# -Register registers the driver of this checkout first, if another one or none is registered. Windows asks for
# administrator rights.
# -Devices Switch,... runs only these. -Fault 'short 2' sends the simulator a line of fw/sim/README.md, to see a run fail.
param(
    [string] $Simulator, [switch] $Box, [switch] $Register, [string] $Devices, [string] $Fault,
    [string] $Reports = "$PSScriptRoot\..\conformance",
    [string] $Driver = "$PSScriptRoot\..\UpBox.Ascom\bin\Debug\net48\UpBox.Ascom.Server.exe",
    [string] $ConformU = "$env:ProgramFiles\ASCOM\ConformU\conformu.exe")
. "$PSScriptRoot\common.ps1"
. "$PSScriptRoot\conformu.ps1"

# Every device that works. Add one here with the issue that makes it work. Fit is what the simulator is sent first, so
# that the device can be used, for example ':52,mot.1.fitted,1#'. Line is a line of fw/sim/README.md for the same, and Ready
# a question with the answer that shows it. A real box must have the function already.
$all = @(
    @{ Name = 'Switch'; Fit = '' }
    @{ Name = 'ObservingConditions'; Fit = ''; Line = 'ambient 8 93'; Ready = ':90#', 'W,*' }
)

if ([bool] $Simulator -eq [bool] $Box) { throw 'Give the path of the simulator program, -Simulator <path>, or -Box' }
$hasFault = $PSBoundParameters.ContainsKey('Fault')
if ($hasFault -and $Box) { throw '-Fault is for the simulator' }
if (-not (Test-Path $ConformU)) { throw "ConformU is not in $ConformU. Install it, or give its path with -ConformU" }
# An empty value is a mistake, not the same as leaving the option out.
$chosen = if ($PSBoundParameters.ContainsKey('Devices')) { @(Select-Device $all $Devices) } else { $all }

if ($Register) {
    $Driver = (Resolve-Path $Driver).Path
    if (@($chosen | Where-Object { (Get-RegisteredDriver "ASCOM.UpBox.$($_.Name)") -ne $Driver })) { Register-Driver $Driver }
}
foreach ($device in $chosen) {
    $registered = Get-RegisteredDriver "ASCOM.UpBox.$($device.Name)"
    if (-not $registered) { throw "ASCOM.UpBox.$($device.Name) is not registered. Run this with -Register" }
    if (-not (Test-Path $registered)) { throw "The registered driver is gone: $registered. Run this with -Register" }
    Write-Output "ASCOM.UpBox.$($device.Name) is $registered"
}

$profileStore = Open-Profile
if ($profileStore.GetValue($switchId, 'SimulatorAddress', '', '')) { throw 'SimulatorAddress is set: another check is running, or one was stopped before its end' }
$null = New-Item -ItemType Directory -Force $Reports
$version = (Get-Item $ConformU).VersionInfo.ProductVersion -replace '\+.*'
$sim = $null
$dewLevels = 3, 4
$heats = $false
try {
    if ($Simulator) {
        $against = 'the UpBox simulator'
        # The driver returns when an output has switched, so ConformU need not wait long before it reads it back.
        $settings = @{ SwitchReadDelay = 100; SwitchWriteDelay = 500 }
        $sim, $port = Open-Simulator $Simulator -ReadErrors
        foreach ($device in $chosen | Where-Object { $_.Line }) {
            Send-Fault $sim $device.Line
            if (-not (Wait-Box $port $device.Ready[0] $device.Ready[1])) { throw "The simulator does not get ready for $($device.Name)" }
        }
        if ($hasFault) { Send-Fault $sim $Fault }
    }
    else {
        $against = 'an UpBox'
        $settings = @{} # an overload can trip later than the switching on ends: ConformU waits 3 s
        if ('Switch' -in $chosen.Name) {
            $switch = New-Object -ComObject $switchId
            try {
                Set-Property $switch 'Connected' $true
                if ($switch.CanWrite(0)) { throw 'Power Output 1 is not protected, and it can be the supply of this PC. Set po.1.protect to 1 first' }
                $switched = 0..($switch.MaxSwitch - 1) | Where-Object { $switch.CanWrite($_) } | ForEach-Object { $switch.GetSwitchName($_) }
                # ConformU ends with the values from before, and a level from automatic mode would then stay on for ever.
                if (3..6 | Where-Object { $switch.GetSwitchValue($_) -ne 0 }) { throw 'A Dew Channel is on. Switch both off first' }
                $heats = $switch.CanWrite($dewLevels[0])
                Write-Output "ConformU switches these on and off, and heats Dew Channels with up to 100 %: $($switched -join ', ')"
            }
            finally { Remove-Device $switch }
        }
        if ('ObservingConditions' -in $chosen.Name) {
            $weather = New-Object -ComObject $weatherId
            try {
                Set-Property $weather 'Connected' $true
                $e = Get-Failure { Get-Property $weather 'Temperature' }
                if ($e) { throw "ObservingConditions needs a sensor: $($e.Message)" }
            }
            finally { Remove-Device $weather }
        }
    }

    foreach ($device in $chosen) {
        # one program at a time can use the simulator, and each device gets a new driver process
        if (-not (Wait-Until { -not (Get-Server) } 15)) { throw 'The driver is in use by another program' }
        if ($sim) {
            Send-Box $port $device.Fit
            $profileStore.WriteValue($switchId, 'SimulatorAddress', "tcp://127.0.0.1:$port", '')
        }
        $where = if ($Box) { 'box' } else { 'simulator' }
        $report = Join-Path (Resolve-Path $Reports).Path "ConformU-$(Get-Date -Format yyyy-MM-dd)-$($device.Name)-$where.txt"
        $result = Invoke-ConformU $ConformU "ASCOM.UpBox.$($device.Name)" "$against with ConformU $version" $report $settings
        Check "$($device.Name): $($result.Summary)" $result.Passed
        Write-Output "      $report"
    }
}
finally {
    if ($heats) {
        # ConformU may have been stopped at 100 %
        $switch = $null
        $on = try {
            $switch = New-Object -ComObject $switchId
            Set-Property $switch 'Connected' $true
            Stop-DewChannel $switch $dewLevels
        }
        catch { "Dew Channel 1 and 2: $($_.Exception.Message)" }
        finally { if ($switch) { Remove-Device $switch } }
        if ($on) { Check "THESE MAY STILL HEAT, switch them off: $($on -join ' ')" $false }
        else { Check 'both Dew Channels are off' $true }
    }
    if ($sim) {
        $profileStore.DeleteValue($switchId, 'SimulatorAddress', '')
        if (-not $sim.HasExited) { $sim.Kill() }
    }
}

Complete-Check
