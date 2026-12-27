# SPDX-License-Identifier: GPL-3.0-or-later
#
# The parts of run-conformu.ps1 that need no COM, so that UpBox.Ascom.Tests can test them. It does nothing by itself.

# Runs ConformU for one device, stores its report and returns Passed and Summary. ConformU has a settings file of its
# own here, so nothing that somebody has chosen in its window counts. $settings are those that differ from its defaults.
# The limit is twice the longest run, Switch with a box. On 2026-12-25 that took 114 s, 48 s for each of two outputs, and
# each of the 5 values that ConformU tries on one took up to 3.9 s: it waits 3 s after writing and 0.5 s after reading. On
# a level from 0 to 100 it tries 41 values. If each write waits 3 s for the heating: 41 x 6.5 + 54 for the rest = 320 s for
# a level, 48 + 18 = 66 s for an automatic mode, and 114 + 2 x 320 + 2 x 66 = 886 s together. Usually it is 590 s.
function Invoke-ConformU([string] $exe, [string] $progId, [string] $against, [string] $report, [hashtable] $settings, [int] $limitSeconds = 1800) {
    $folder = Join-Path ([IO.Path]::GetTempPath()) "upbox-conformu-$([guid]::NewGuid())"
    $null = New-Item -ItemType Directory $folder
    try {
        $all = @{ SettingsCompatibilityVersion = 1; UpdateCheck = $false } + $settings
        [IO.File]::WriteAllText("$folder\settings.json", ($all | ConvertTo-Json))
        $arguments = "conformance $progId --logfilename `"$folder\log.txt`" --resultsfile `"$folder\results.json`" --settingsfile `"$folder\settings.json`""
        $process = Start-Process $exe $arguments -NoNewWindow -PassThru -RedirectStandardOutput "$folder\output.txt" -RedirectStandardError "$folder\errors.txt"
        $null = $process.Handle # without it ExitCode stays empty
        $ended = $process.WaitForExit($limitSeconds * 1000)
        if (-not $ended) { $process.Kill(); $process.WaitForExit() }

        $log = if (Test-Path "$folder\log.txt") { [IO.File]::ReadAllText("$folder\log.txt") } else { '' }
        $results = if (Test-Path "$folder\results.json") { [IO.File]::ReadAllText("$folder\results.json") | ConvertFrom-Json }
        $found = "$($results.ErrorCount) errors, $($results.IssueCount) issues, $($results.ConfigurationAlertCount) configuration alerts, $($results.TimingIssuesCount) slow members"
        $problem =
            if (-not $ended) { "ConformU did not end within $limitSeconds s" }
            elseif (-not $log.Contains('Conformance test has finished')) { "ConformU did not finish the test, exit code $($process.ExitCode)" }
            elseif (-not $results) { "ConformU left no results, exit code $($process.ExitCode)" }
            elseif ($results.ErrorCount -ne 0 -or $results.IssueCount -ne 0 -or $results.ConfigurationAlertCount -ne 0) { $found }
            elseif ($process.ExitCode -ne 0) { "$found, but exit code $($process.ExitCode)" }
        $summary = if ($problem) { "FAILED, $problem" } else { $found }

        $head = "$progId against $against, $(Get-Date -Format yyyy-MM-dd)`r`nResult: $summary`r`n`r`n"
        [IO.File]::WriteAllText($report, $head + $log)
        return [pscustomobject]@{ Passed = -not $problem; Summary = $summary }
    }
    finally { Remove-Item $folder -Recurse -Force -ErrorAction SilentlyContinue }
}

# Switches Dew Channels off by their levels, and returns one line for each that may still heat, with its last error. An
# error on one channel does not keep the others on.
function Stop-DewChannel($switch, [int[]] $levels, [int] $attempts = 5, [int] $pauseMs = 2000) {
    foreach ($level in $levels) {
        for ($attempt = 1; ; $attempt++) {
            $problem = try {
                $switch.SetSwitchValue($level, 0)
                if ($switch.GetSwitchValue($level) -ne 0 -or $switch.GetSwitchValue($level + 2) -ne 0) { 'it is still on' } # + 2: automatic mode
            }
            catch { $_.Exception.Message }
            if (-not $problem -or $attempt -ge $attempts) { break }
            Start-Sleep -Milliseconds $pauseMs # a lost connection can come back
        }
        if ($problem) { "Dew Channel $($level - 2): $problem" }
    }
}

# The devices of the list that -Devices names, separated by commas.
function Select-Device([object[]] $all, [string] $names) {
    $wanted = @($names -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    if (-not $wanted) { throw "-Devices names no device. There are: $($all.Name -join ', ')" }
    $unknown = @($wanted | Where-Object { $_ -notin $all.Name })
    if ($unknown) { throw "Unknown device: $($unknown -join ', '). There are: $($all.Name -join ', ')" }
    return $all | Where-Object { $_.Name -in $wanted }
}

# Sends the simulator a line of fw/sim/README.md. The simulator reports only what it does not understand, and takes the
# lines in their order. So a second line that it never understands tells when the first one was taken.
function Send-Fault($simulator, [string] $line) {
    $end = 'end-of-fault'
    $simulator.StandardInput.WriteLine($line)
    $simulator.StandardInput.WriteLine($end)
    $answer = $simulator.StandardError.ReadLineAsync()
    if (-not $answer.Wait(10000) -or $null -eq $answer.Result) { throw "The simulator did not answer to the fault '$line'" }
    if ($answer.Result -ne "not understood: $end") {
        $null = $simulator.StandardError.ReadLineAsync().Wait(10000) # the answer to $end
        throw "The simulator does not understand the fault '$line'"
    }
}

# Windows asks for administrator rights, unless this window has them.
function Register-Driver([string] $exe) {
    $process = Start-Process $exe '/regserver', '/silent' -Wait -PassThru -WindowStyle Hidden
    if ($process.ExitCode -ne 0) { throw "The driver was not registered, exit code $($process.ExitCode)" }
}

# The program that Windows starts for a device, or $null.
function Get-RegisteredDriver([string] $progId) {
    $classes = 'Registry::HKEY_LOCAL_MACHINE\SOFTWARE\Classes'
    $clsid = Get-ItemProperty "$classes\$progId\CLSID" -ErrorAction SilentlyContinue
    if (-not $clsid) { return $null }
    $server = Get-ItemProperty "$classes\CLSID\$($clsid.'(default)')\LocalServer32" -ErrorAction SilentlyContinue
    if (-not $server) { return $null }
    return $server.'(default)'.Trim('"')
}
