# SSH 등에서 실행해도 테스트는 로그인된 데스크톱 세션(관리자)에서 돌도록 예약 작업으로 실행
param([string]$Script = "win_smoke.py")
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = "C:\Program Files\Python312\python.exe"
if (-not (Test-Path $py)) { $py = (Get-Command python).Source }
Remove-Item "$dir\out\result.txt" -ErrorAction SilentlyContinue
$a = New-ScheduledTaskAction -Execute $py -Argument "`"$dir\$Script`"" -WorkingDirectory $dir
$p = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest
Register-ScheduledTask -TaskName AutoSightTest -Action $a -Principal $p -Force | Out-Null
Start-ScheduledTask -TaskName AutoSightTest
$end = (Get-Date).AddMinutes(3)
while ((Get-Date) -lt $end) {
    if ((Test-Path "$dir\out\result.txt") -and (Select-String -Path "$dir\out\result.txt" -Pattern "^DONE" -Quiet)) { break }
    Start-Sleep 1
}
Unregister-ScheduledTask -TaskName AutoSightTest -Confirm:$false
Get-Content "$dir\out\result.txt" -Encoding UTF8
