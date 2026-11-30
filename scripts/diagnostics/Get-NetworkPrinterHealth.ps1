#Requires -Version 7.0
<#
.SYNOPSIS
    Read-only health check for corporate TCP/IP network printers and the Windows Print Spooler.

.DESCRIPTION
    Corresponds to ITSM Runbook KB-PRN-002. Checks the Windows Spooler service state,
    lists installed printers and port mappings, inspects queued print jobs, and tests
    TCP RAW port 9100 reachability. Strictly read-only.

.PARAMETER PrinterHost
    IPv4 address or hostname of the target network printer.

.PARAMETER Port
    TCP printing port to probe (default: 9100 RAW).

.PARAMETER PrinterName
    Optional wildcard filter for Windows printer names (default: '*').

.EXAMPLE
    .\Get-NetworkPrinterHealth.ps1 -PrinterHost 192.168.50.45 -Port 9100

.NOTES
    Classification : Read-Only Operational Diagnostic (L1 / On-Field)
    Signing Policy : Ready for corporate Authenticode signing
    Safety         : Strictly non-destructive (Get-*, Test-NetConnection only)
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)]
    [ValidateNotNullOrEmpty()]
    [string]$PrinterHost = '192.168.50.45',

    [Parameter(Mandatory = $false)]
    [ValidateRange(1, 65535)]
    [int]$Port = 9100,

    [Parameter(Mandatory = $false)]
    [string]$PrinterName = '*'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$result = [ordered]@{
    ScriptName       = 'Get-NetworkPrinterHealth'
    ReadOnlyVerified = $true
    TimestampUtc     = (Get-Date).ToUniversalTime().ToString('o')
    SpoolerService   = $null
    TcpPortProbe     = $null
    Printers         = @()
    QueuedJobs       = @()
    Errors           = @()
}

try {
    $result.SpoolerService = Get-Service -Name 'Spooler' |
        Select-Object Name, Status, StartType
}
catch {
    $result.Errors += "Failed to query Print Spooler service: $($_.Exception.Message)"
}

try {
    $probe = Test-NetConnection -ComputerName $PrinterHost -Port $Port -WarningAction SilentlyContinue
    $result.TcpPortProbe = [PSCustomObject]@{
        PrinterHost      = $PrinterHost
        Port             = $Port
        TcpTestSucceeded = $probe.TcpTestSucceeded
        RemoteAddress    = [string]$probe.RemoteAddress
    }
}
catch {
    $result.Errors += "Failed TCP port probe to ${PrinterHost}:${Port}: $($_.Exception.Message)"
}

try {
    $printers = Get-Printer -Name $PrinterName -ErrorAction SilentlyContinue |
        Select-Object Name, PrinterStatus, PortName, DriverName, Shared
    $result.Printers = @($printers)

    foreach ($printer in $result.Printers) {
        $jobs = Get-PrintJob -PrinterName $printer.Name -ErrorAction SilentlyContinue |
            Select-Object PrinterName, Id, JobStatus, SubmittedTime, Size
        if ($jobs) {
            $result.QueuedJobs += @($jobs)
        }
    }
}
catch {
    $result.Errors += "Failed to enumerate printers or print jobs: $($_.Exception.Message)"
}

[PSCustomObject]$result
