# SPDX-License-Identifier: GPL-3.0-or-later
#
# A 32-bit and a 64-bit program use the registered driver at the same time through COM, against the UpBox simulator
# (fw/sim). No box is needed or used. A USB loss is a simulator that is killed and started again on the same port.
#   powershell -ExecutionPolicy Bypass -File check-sharing.ps1 -Simulator <path of the simulator program>
# With -Box it uses a real UpBox, asks you to unplug it and to plug it in again, and switches nothing.
param([string] $Simulator, [switch] $Box, [switch] $Client)
. "$PSScriptRoot\common.ps1"

# ---------------------------------------------------------------- one of the two programs: runs each line it is sent

if ($Client) {
    $device = New-Object -ComObject $switchId
    [Console]::Out.WriteLine("OK $(8 * [IntPtr]::Size)")
    while ($null -ne ($line = [Console]::In.ReadLine())) {
        $script:value = $null
        $code = [scriptblock]::Create($line -replace '^[^ -~]+') # a byte order mark, if the console is set to UTF-8
        $e = Get-Failure { $script:value = & $code }
        [Console]::Out.WriteLine($(if ($e) { "ERR $($e.HResult) $($e.Message -replace '\s+', ' ')" } else { "OK $script:value" }))
    }
    Remove-Device $device
    exit
}

# ---------------------------------------------------------------- the check, which starts both

if (-not $Simulator -and -not $Box) { throw 'Give the path of the simulator program, -Simulator <path>, or -Box' }
Add-Type -Namespace UpBoxCheck -Name Native -MemberDefinition '[DllImport("ntdll.dll")] public static extern int NtSuspendProcess(IntPtr process);'

function Start-Hidden([string] $file, [string] $arguments) {
    $start = [Diagnostics.ProcessStartInfo]::new($file, $arguments)
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardInput = $true
    $start.RedirectStandardOutput = $true
    return [Diagnostics.Process]::Start($start)
}

function Start-Simulator([int] $port) {
    $script:sim = Start-Hidden (Resolve-Path $Simulator).Path "--port $port"
    if ((Read-Answer $script:sim) -notmatch 'socket://127\.0\.0\.1:(\d+)') { throw 'The simulator does not start' }
    return [int] $Matches[1]
}

function Read-Answer($process) {
    $line = $process.StandardOutput.ReadLineAsync()
    if (-not $line.Wait(30000)) { throw 'No answer within 30 s' }
    return $line.Result
}

function Start-Program([string] $folder) {
    $file = "$env:windir\$folder\WindowsPowerShell\v1.0\powershell.exe"
    return Start-Hidden $file "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Client"
}

function Send-Program($program, [string] $line) {
    $program.StandardInput.WriteLine($line)
    $program.StandardInput.Flush()
}

function Invoke-Program($program, [string] $line) {
    Send-Program $program $line
    return Read-Answer $program
}

function Test-Connected($program) { (Invoke-Program $program "Get-Property `$device 'Connected'") -eq 'OK True' }
function Test-Both([bool] $connected) { ((Test-Connected $p32) -eq $connected) -and ((Test-Connected $p64) -eq $connected) }
function Test-Switch($program, [int] $id, [bool] $on) { (Invoke-Program $program "`$device.GetSwitch($id)") -eq "OK $on" }

# Another program gets an answer from the simulator only while the driver does not hold it.
function Test-PortFree {
    $tcp = [Net.Sockets.TcpClient]::new()
    try {
        $tcp.Connect('127.0.0.1', $port)
        $stream = $tcp.GetStream()
        $stream.ReadTimeout = 300
        $stream.Write([Text.Encoding]::ASCII.GetBytes(':32#'), 0, 4)
        return $stream.ReadByte() -eq [int][char]'U'
    }
    catch { return $false }
    finally { $tcp.Close() }
}

function Measure-PortFree([int] $seconds) {
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $free = Wait-Until { Test-PortFree } $seconds
    $script:freeAfter = '{0:0.0} s' -f $watch.Elapsed.TotalSeconds
    return $free
}

function Stop-Program($program) {
    if (-not $program -or $program.HasExited) { return }
    $program.StandardInput.Close()
    if (-not $program.WaitForExit(5000)) { $program.Kill() }
}

function Test-Unplugging {
    $states = 0..2 | ForEach-Object { Invoke-Program $p32 "`$device.GetSwitch($_)" }
    Write-Output '>>>   Unplug the USB cable of the box now (within 15 minutes)'
    Check 'unplugged: both programs report it' (Wait-Until { Test-Both $false } 900)
    $answer = Invoke-Program $p64 '$device.GetSwitch(1)'
    Check "reading fails: $answer" ($answer.StartsWith("ERR $([int] $notConnected) "))
    Write-Output '>>>   Plug it in again now (within 15 minutes)'
    Check 'plugged in: both programs are connected again' (Wait-Until { Test-Both $true } 900)
    $after = 0..2 | ForEach-Object { Invoke-Program $p64 "`$device.GetSwitch($_)" }
    Check "the outputs are as before: $($after -join ', ')" (($after -join ',') -eq ($states -join ','))
}

function Test-WithSimulator {
    Check 'which holds the port' (-not (Test-PortFree))

    $null = Invoke-Program $p32 '$device.SetSwitch(1, $true)'
    Check 'the 64-bit program sees what the 32-bit one switched on' (Wait-Until { Test-Switch $p64 1 $true } 3)
    $null = Invoke-Program $p64 '$device.SetSwitch(1, $false)'
    Check 'the 32-bit program sees what the 64-bit one switched off' (Wait-Until { Test-Switch $p32 1 $false } 3)

    foreach ($pair in @($p32, $p64, '32'), @($p64, $p32, '64')) {
        $leaving, $staying, $name = $pair
        $null = Invoke-Program $leaving '$device.Disconnect()'
        Check "the $name-bit program disconnects, the other one stays connected" (-not (Test-Connected $leaving) -and (Test-Connected $staying))
        $null = Invoke-Program $staying '$device.SetSwitch(2, $true)'
        $on = Test-Switch $staying 2 $true
        $null = Invoke-Program $staying '$device.SetSwitch(2, $false)'
        Check 'and still switches' ($on -and (Test-Switch $staying 2 $false))
        $null = Invoke-Program $leaving "Set-Property `$device 'Connected' `$true"
    }

    # The box takes the command and is gone before it answers.
    $null = [UpBoxCheck.Native]::NtSuspendProcess($sim.Handle)
    $null = Invoke-Program $p32 '$device.SetAsync(1, $true)'
    Start-Sleep -Milliseconds 200
    $sim.Kill(); $sim.WaitForExit()
    Check 'a loss: both programs report it' (Wait-Until { Test-Both $false })
    $answer = Invoke-Program $p64 '$device.GetSwitch(1)'
    Check "reading fails: $answer" ($answer.StartsWith("ERR $([int] $notConnected) "))
    $null = Start-Simulator $port
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $restored = Wait-Until { Test-Both $true } 20
    Check ('the box is back: both are connected again after {0:0.0} s' -f $watch.Elapsed.TotalSeconds) $restored
    $answer = Invoke-Program $p32 '$device.StateChangeComplete(1)'
    Check "the interrupted command is an error: $answer" ($answer.StartsWith("ERR $([int] $notConnected) "))
    Start-Sleep -Seconds 2
    Check 'and was not repeated' ((Test-Switch $p32 1 $false) -and (Test-Switch $p64 1 $false))
    $null = Invoke-Program $p64 '$device.SetSwitch(1, $true)'
    Check 'switching works again' (Test-Switch $p64 1 $true)

    $null = Invoke-Program $p32 '$device.Disconnect()'
    Check 'one disconnected: the port is still held' (-not (Test-PortFree))
    $null = Invoke-Program $p64 '$device.Disconnect()'
    Check 'both disconnected: the port is free (limit 5 s)' (Measure-PortFree 5)
    Write-Output "      after $script:freeAfter"

    # A program that crashes, as the last one that is connected.
    $null = Invoke-Program $p64 "Set-Property `$device 'Connected' `$true"
    Check 'the 64-bit program is connected again' (Test-Connected $p64)
    $p64.Kill(); $p64.WaitForExit()
    Check 'it crashes: the port is free (limit 5 s)' (Measure-PortFree 5)
    Write-Output "      after $script:freeAfter"
    Check 'the driver process stays for the other program' (@(Get-Server).Count -eq 1 -and -not (Test-Connected $p32))
}

$profileStore = Open-Profile
$sim = $p32 = $p64 = $null
try {
    if ($Box) {
        if ($profileStore.GetValue($switchId, 'SimulatorAddress', '', '')) { throw 'SimulatorAddress is set, so the driver would not use a box' }
    }
    else {
        $port = Start-Simulator 0
        $profileStore.WriteValue($switchId, 'SimulatorAddress', "tcp://127.0.0.1:$port", '')
    }

    # Both at once, so that they also race for the start of the driver process.
    $p32 = Start-Program 'SysWOW64'
    $p64 = Start-Program $(if ([Environment]::Is64BitProcess) { 'System32' } else { 'Sysnative' })
    $bits = (Read-Answer $p32), (Read-Answer $p64)
    Check "two programs: $($bits -join ', ') bit" (($bits -join ',') -eq 'OK 32,OK 64')
    foreach ($p in $p32, $p64) { Send-Program $p '$device.Connect()' }
    $answers = (Read-Answer $p32), (Read-Answer $p64)
    Check "Connect() in both at the same time: $($answers -join ', ')" (($answers -join ',') -eq 'OK ,OK ')
    Check 'both are connected' (Wait-Until { Test-Both $true })
    Check 'by one driver process' (@(Get-Server).Count -eq 1)
    if ($Box) { Test-Unplugging } else { Test-WithSimulator }
}
finally {
    Stop-Program $p32
    Stop-Program $p64
    if (-not $Box) { $profileStore.DeleteValue($switchId, 'SimulatorAddress', '') }
    if ($sim -and -not $sim.HasExited) { $sim.Kill() }
}

Complete-Check
