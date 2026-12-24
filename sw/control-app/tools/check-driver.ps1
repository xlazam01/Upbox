# SPDX-License-Identifier: GPL-3.0-or-later
#
# The Control App through the UpBox ASCOM Driver that is registered on this PC, beside a second COM program, against the
# UpBox simulator (fw/sim). No box is needed or used, and no window appears. Build the tests of the app first.
#   powershell -ExecutionPolicy Bypass -File check-driver.ps1 -Simulator <path of the simulator program>
param([Parameter(Mandatory)] [string] $Simulator)
. "$PSScriptRoot\..\..\ascom-driver\tools\common.ps1"

$profileStore = Open-Profile
if ($profileStore.GetValue($switchId, 'SimulatorAddress', '', '')) { throw 'SimulatorAddress is set, so another check uses the driver' }
$chosen = $profileStore.GetValue($switchId, 'BoxSerial', '', '')
$free = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
$free.Start(); $address = "tcp://127.0.0.1:$($free.LocalEndpoint.Port)"; $free.Stop()
$env:UPBOX_SIM = (Resolve-Path $Simulator).Path
$env:UPBOX_DRIVER = $address
try {
    $profileStore.WriteValue($switchId, 'SimulatorAddress', $address, '')
    $output = dotnet test "$PSScriptRoot\..\UpBox.ControlApp.Tests" --no-build --nologo --filter RegisteredDriverTests --logger 'trx;LogFileName=check-driver.trx' --results-directory $env:TEMP
    $output | Write-Output
    Check 'the test passed' ($LASTEXITCODE -eq 0)
    [xml] $result = Get-Content (Join-Path $env:TEMP 'check-driver.trx') -Raw
    Check 'and was not skipped' ($result.TestRun.ResultSummary.Counters.passed -eq '1')
}
finally {
    $profileStore.DeleteValue($switchId, 'SimulatorAddress', '')
    Remove-Item (Join-Path $env:TEMP 'check-driver.trx') -ErrorAction SilentlyContinue
}

Check 'the simulator did not become the remembered box' ($profileStore.GetValue($switchId, 'BoxSerial', '', '') -eq $chosen)
Complete-Check
