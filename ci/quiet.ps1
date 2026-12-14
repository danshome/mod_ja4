# For a disposable CI machine only. Some minutes after it starts, Windows
# installs updates and Defender signatures. That takes a whole core or more
# and slows httpd, with or without the module. Hold updates during the
# measurements. Defender itself stays on.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') {
    Write-Host 'Leaving Windows update settings unchanged outside GitHub-hosted runners.'
    return
}
$key = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU'
New-Item -Path $key -Force | Out-Null
Set-ItemProperty -Path $key -Name NoAutoUpdate -Value 1 -Type DWord
foreach ($name in 'UsoSvc', 'wuauserv', 'BITS', 'DoSvc') {
    try {
        Set-Service -Name $name -StartupType Disabled
        Stop-Service -Name $name -Force
    }
    catch { Write-Warning "$name`: $_" }
}
Get-Service UsoSvc, wuauserv, BITS, DoSvc | Format-Table Name, Status, StartType
