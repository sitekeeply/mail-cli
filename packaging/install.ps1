# Offline, current-user installation from the Windows ZIP.
[CmdletBinding()]
param(
    [string] $Bin = $(if ($env:MAIL_CLI_BIN) { $env:MAIL_CLI_BIN } else { Join-Path $env:LOCALAPPDATA 'Programs\mail-cli' }),
    [switch] $NoPath
)
$ErrorActionPreference = 'Stop'
$names = 'mail-cli.exe', 'mail-cli-mcp.exe'
foreach ($name in $names) {
    if (!(Test-Path -LiteralPath (Join-Path $PSScriptRoot $name) -PathType Leaf)) {
        throw "Missing $name. Extract the complete Windows ZIP first."
    }
}
$null = New-Item -ItemType Directory -Path $Bin -Force
$Bin = (Resolve-Path -LiteralPath $Bin).Path
if ($Bin -ne $PSScriptRoot) {
    foreach ($name in $names) {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $Bin -Force
    }
}
if (!$NoPath) {
    $current = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (($current -split ';') -notcontains $Bin) {
        [Environment]::SetEnvironmentVariable('Path', ("$current;$Bin").TrimStart(';'), 'User')
    }
}
Write-Output "Installed mail-cli.exe and mail-cli-mcp.exe in $Bin"
