# Creates the resume_analyzer database and the resume_app user (asks for YOUR MySQL root password).
# Uses database/mysql/01_create_database.local.sql if present (generated password), else the template.
# The root password is read with a masked PowerShell prompt, handed to mysql.exe through the
# MYSQL_PWD variable of this process only, and cleared immediately afterwards.
$ErrorActionPreference = 'Stop'
$mysql = Get-ChildItem 'C:\Program Files\MySQL\*\bin\mysql.exe' -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
if (-not $mysql) { $mysql = (Get-Command mysql -ErrorAction Stop).Source }
$local = Join-Path $PSScriptRoot '01_create_database.local.sql'
$sql = if (Test-Path $local) { $local } else { Join-Path $PSScriptRoot '01_create_database.sql' }
$sql = $sql -replace '\\', '/'
Write-Host "Using $mysql"
$secure = Read-Host -Prompt 'Enter your MySQL ROOT password' -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $env:MYSQL_PWD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
    & $mysql -u root -h 127.0.0.1 -e "source $sql"
    $code = $LASTEXITCODE
} finally {
    Remove-Item Env:MYSQL_PWD -ErrorAction SilentlyContinue
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
}
if ($code -eq 0) { Write-Host 'Done: database resume_analyzer and user resume_app created. You can close this tab.' -ForegroundColor Green }
else { Write-Host "mysql exited with code $code (wrong password?). Run this script again to retry." -ForegroundColor Red }
