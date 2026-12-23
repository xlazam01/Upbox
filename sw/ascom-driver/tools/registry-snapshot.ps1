# SPDX-License-Identifier: GPL-3.0-or-later
#
# Writes everything that registering a COM server or an ASCOM driver can change to one text file. Take one before
# /regserver and one after /unregserver, and compare them:
#   git diff --no-index before.txt after.txt
param([Parameter(Mandatory)] [string] $Out)
$ErrorActionPreference = 'Stop'

$part = [IO.Path]::GetTempFileName()
$writer = [IO.StreamWriter]::new([IO.Path]::GetFullPath([IO.Path]::Combine($PWD, $Out)))
try {
    foreach ($view in '32', '64') {
        foreach ($key in 'HKLM\SOFTWARE\Classes', 'HKLM\SOFTWARE\ASCOM', 'HKCU\Software\Classes', 'HKCU\Software\ASCOM') {
            $writer.WriteLine("==== $key, $view-bit view")
            & reg.exe query $key "/reg:$view" *> $null
            if ($LASTEXITCODE) { $writer.WriteLine('does not exist'); continue }
            & reg.exe export $key $part /y "/reg:$view" *> $null
            if ($LASTEXITCODE) { throw "reg export $key failed" }
            $writer.Write([IO.File]::ReadAllText($part))
        }
    }
}
finally {
    $writer.Dispose()
    Remove-Item $part
}
