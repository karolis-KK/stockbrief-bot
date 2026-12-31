[CmdletBinding(SupportsShouldProcess)]
param()

$ErrorActionPreference = 'Stop'
$name = 'StockBrief Weekly'
$python = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe')).Path
if ((Get-TimeZone).Id -ne 'FLE Standard Time') {
    throw 'Set the Windows time zone to Vilnius before installing the task.'
}
if (Get-ScheduledTask -TaskName 'StockBrief*' | Where-Object TaskName -eq $name) {
    throw 'StockBrief Weekly already exists. Review it in Task Scheduler before making changes.'
}

$action = New-ScheduledTaskAction -Execute $python -Argument '-m app.send_weekly --scheduled' -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At '18:00'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) `
    -LogonType Interactive -RunLevel Limited
if ($PSCmdlet.ShouldProcess($name, 'Register weekly Gmail delivery on Sundays at 18:00 local time')) {
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings `
        -Principal $principal -Description 'Send the weekly StockBrief watchlist to the configured Gmail account.'
    Get-ScheduledTaskInfo -TaskName $name | Select-Object TaskName, NextRunTime
}
