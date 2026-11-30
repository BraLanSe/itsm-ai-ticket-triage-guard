#Requires -Version 7.0
<#
.SYNOPSIS
    Read-only diagnostic script for DisplayLink USB-C docking station monitor issues.

.DESCRIPTION
    Corresponds to ITSM Runbook KB-DL-005. Inspects DisplayLink Windows services,
    Plug-and-Play Display/USB device health, installed video controller driver versions,
    and recent Windows hotfixes without modifying drivers or restarting services.

.PARAMETER HotfixLookbackDays
    Number of days to check for recent Windows OS patches (default: 14).

.EXAMPLE
    .\Get-DisplayLinkDiagnostics.ps1 -HotfixLookbackDays 14

.NOTES
    Classification : Read-Only Hardware & Endpoint Diagnostic (L1 / Deskside)
    Signing Policy : Ready for corporate Authenticode signing
    Safety         : Strictly non-destructive (Get-Service, Get-PnPDevice, Get-CimInstance, Get-HotFix)
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)]
    [ValidateRange(1, 90)]
    [int]$HotfixLookbackDays = 14
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$report = [ordered]@{
    ScriptName         = 'Get-DisplayLinkDiagnostics'
    ReadOnlyVerified   = $true
    TimestampUtc       = (Get-Date).ToUniversalTime().ToString('o')
    DisplayLinkService = @()
    DisplayDevices     = @()
    VideoControllers   = @()
    RecentHotfixes     = @()
    Errors             = @()
}

try {
    $services = Get-Service -Name '*DisplayLink*' -ErrorAction SilentlyContinue |
        Select-Object Name, Status, StartType
    $report.DisplayLinkService = @($services)
}
catch {
    $report.Errors += "DisplayLink service inspection failed: $($_.Exception.Message)"
}

try {
    $pnp = Get-PnPDevice -Class Display -ErrorAction SilentlyContinue |
        Select-Object Status, FriendlyName, InstanceId, Problem
    $report.DisplayDevices = @($pnp)
}
catch {
    $report.Errors += "PnP display device query failed: $($_.Exception.Message)"
}

try {
    $gpu = Get-CimInstance -ClassName Win32_VideoController |
        Select-Object Name, DriverVersion, DriverDate, Status, CurrentHorizontalResolution, CurrentVerticalResolution
    $report.VideoControllers = @($gpu)
}
catch {
    $report.Errors += "Video controller CIM query failed: $($_.Exception.Message)"
}

try {
    $cutoff = (Get-Date).AddDays(-$HotfixLookbackDays)
    $patches = Get-HotFix | Where-Object { $_.InstalledOn -ge $cutoff } |
        Select-Object HotFixID, Description, InstalledOn |
        Sort-Object InstalledOn -Descending
    $report.RecentHotfixes = @($patches)
}
catch {
    $report.Errors += "Hotfix history check failed: $($_.Exception.Message)"
}

[PSCustomObject]$report
