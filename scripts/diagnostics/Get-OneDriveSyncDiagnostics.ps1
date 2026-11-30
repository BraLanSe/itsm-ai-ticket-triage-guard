#Requires -Version 7.0
<#
.SYNOPSIS
    Read-only diagnostic check for OneDrive for Business sync errors and Entra ID token status.

.DESCRIPTION
    Corresponds to ITSM Runbook KB-OD-003. Verifies the active OneDrive.exe process,
    tests HTTPS port 443 connectivity to Microsoft 365 authentication endpoints, checks
    Entra ID Primary Refresh Token status via dsregcmd /status, and scans for overly long file paths.
    Strictly read-only: never resets or modifies OneDrive caches.

.PARAMETER SyncRootPath
    Optional local OneDrive folder path to inspect for path length violations.

.PARAMETER MaxPathLength
    Character threshold for flagging long sync paths (default: 260).

.EXAMPLE
    .\Get-OneDriveSyncDiagnostics.ps1 -MaxPathLength 260

.NOTES
    Classification : Read-Only Operational Diagnostic (L1 / Workplace)
    Signing Policy : Ready for corporate Authenticode signing
    Safety         : Strictly non-destructive (Get-*, Test-NetConnection, Test-Path, dsregcmd /status)
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)]
    [string]$SyncRootPath = $env:OneDriveCommercial,

    [Parameter(Mandatory = $false)]
    [ValidateRange(100, 1000)]
    [int]$MaxPathLength = 260
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$report = [ordered]@{
    ScriptName         = 'Get-OneDriveSyncDiagnostics'
    ReadOnlyVerified   = $true
    TimestampUtc       = (Get-Date).ToUniversalTime().ToString('o')
    OneDriveProcesses  = @()
    CloudEndpointProbe = $null
    EntraPrtIndicators = @()
    LongPathCount      = 0
    Errors             = @()
}

try {
    $procs = Get-Process -Name 'OneDrive' -ErrorAction SilentlyContinue |
        Select-Object ProcessName, Id, ProductVersion, StartTime
    $report.OneDriveProcesses = @($procs)
}
catch {
    $report.Errors += "Unable to inspect OneDrive process: $($_.Exception.Message)"
}

try {
    $httpsTest = Test-NetConnection -ComputerName 'login.microsoftonline.com' -Port 443 -WarningAction SilentlyContinue
    $report.CloudEndpointProbe = [PSCustomObject]@{
        Endpoint         = 'login.microsoftonline.com'
        Port             = 443
        TcpTestSucceeded = $httpsTest.TcpTestSucceeded
    }
}
catch {
    $report.Errors += "Cloud endpoint connectivity probe failed: $($_.Exception.Message)"
}

try {
    $dsregOutput = & dsregcmd /status 2>&1
    $report.EntraPrtIndicators = @(
        $dsregOutput | Select-String -Pattern 'AzureAdJoined|DomainJoined|AzureAdPrt|EnterpriseJoined' |
            ForEach-Object { $_.Line.Trim() }
    )
}
catch {
    $report.Errors += "Unable to read dsregcmd /status: $($_.Exception.Message)"
}

try {
    if ($SyncRootPath -and (Test-Path -LiteralPath $SyncRootPath)) {
        $longPaths = Get-ChildItem -LiteralPath $SyncRootPath -Recurse -File -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName.Length -gt $MaxPathLength } |
            Measure-Object
        $report.LongPathCount = $longPaths.Count
    }
}
catch {
    $report.Errors += "Read-only sync root path length scan failed: $($_.Exception.Message)"
}

[PSCustomObject]$report
