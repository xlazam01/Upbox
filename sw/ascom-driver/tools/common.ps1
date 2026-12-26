# SPDX-License-Identifier: GPL-3.0-or-later
#
# What the check scripts share. They load it, it does nothing by itself.
$ErrorActionPreference = 'Stop'

$switchId = 'ASCOM.UpBox.Switch'
$weatherId = 'ASCOM.UpBox.ObservingConditions'
$notImplemented = 0x80040400; $invalidValue = 0x80040401; $valueNotSet = 0x80040402; $notConnected = 0x80040407; $invalidOperation = 0x8004040B
$script:failed = 0

function Check([string] $what, [bool] $ok) {
    Write-Output "$(if ($ok) { 'PASS' } else { 'FAIL' })  $what"
    if (-not $ok) { $script:failed++ }
}

function Get-Failure([scriptblock] $call) {
    try { $null = & $call; return $null }
    catch {
        $e = $_.Exception
        while ($e.InnerException) { $e = $e.InnerException }
        return $e
    }
}

function Get-ErrorCode([scriptblock] $call) {
    $e = Get-Failure $call
    if ($e) { return $e.HResult } else { return 0 }
}

# PowerShell itself turns an error of a COM property into $null
function Get-Property($device, [string] $name) { [__ComObject].InvokeMember($name, 'GetProperty', $null, $device, $null) }
function Set-Property($device, [string] $name, $value) { $null = [__ComObject].InvokeMember($name, 'SetProperty', $null, $device, @($value)) }

function Wait-Until([scriptblock] $condition, [int] $seconds = 10) {
    $end = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $end) { if (& $condition) { return $true }; Start-Sleep -Milliseconds 50 }
    return $false
}

function Get-Server { Get-Process UpBox.Ascom.Server -ErrorAction SilentlyContinue }

function Remove-Device($device) { if ($device) { $null = [Runtime.InteropServices.Marshal]::FinalReleaseComObject($device) } }

function Open-Profile {
    $store = New-Object -ComObject ASCOM.Utilities.Profile
    $store.DeviceType = 'Switch'
    if (-not $store.IsRegistered($switchId)) { throw "$switchId is not registered" }
    if (Get-Server) { throw 'The driver is in use. Disconnect the other programs first, and close its messages.' }
    return $store
}

# Starts a simulator of its own on a free port, and returns the process and the port. With -ReadErrors its error output
# goes to the caller, for Send-Fault, and not to the console.
function Open-Simulator([string] $path, [switch] $ReadErrors) {
    $start = [Diagnostics.ProcessStartInfo]::new((Resolve-Path $path).Path, '--port 0')
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardInput = $true
    $start.RedirectStandardError = [bool] $ReadErrors
    $process = [Diagnostics.Process]::Start($start)
    if ($process.StandardOutput.ReadLine() -notmatch 'socket://127\.0\.0\.1:(\d+)') {
        if (-not $process.HasExited) { $process.Kill() }
        throw 'The simulator does not start'
    }
    return $process, [int] $Matches[1]
}

# Sends commands as the Control App would. The simulator takes one program at a time, so only while the driver is not connected.
function Send-Box([int] $port, [string] $commands) {
    $tcp = [Net.Sockets.TcpClient]::new('127.0.0.1', $port)
    $bytes = [Text.Encoding]::ASCII.GetBytes(":32#$commands")
    $tcp.GetStream().Write($bytes, 0, $bytes.Length)
    Start-Sleep -Milliseconds 300
    $tcp.Close()
}

# Asks the simulator until the answer is like $pattern, for example for a sensor that needs some seconds. While another
# program has the simulator, for example the driver, there is no answer.
function Wait-Box([int] $port, [string] $question, [string] $pattern, [int] $seconds = 15) {
    return Wait-Until {
        $tcp = [Net.Sockets.TcpClient]::new()
        try {
            $tcp.Connect('127.0.0.1', $port)
            $tcp.ReceiveTimeout = 1000
            $bytes = [Text.Encoding]::ASCII.GetBytes(":32#$question")
            $tcp.GetStream().Write($bytes, 0, $bytes.Length)
            $answers = ''
            while (($answers -split '#').Count -lt 3) {
                $byte = $tcp.GetStream().ReadByte()
                if ($byte -lt 0) { return $false }
                $answers += [char] $byte
            }
            return ($answers -split '#')[1] -like $pattern
        }
        catch { return $false }
        finally { $tcp.Close() }
    } $seconds
}

function Complete-Check {
    Check 'the driver process ends by itself' (Wait-Until { -not (Get-Server) } 15)
    if ($script:failed) { Write-Output "$script:failed failed"; exit 1 }
    Write-Output 'All passed'
}
