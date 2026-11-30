#Requires -Version 7.0
<#
.SYNOPSIS
    Read-only diagnostic verification for Retail POS terminals and Kitchen Display System (KDS) endpoints.

.DESCRIPTION
    Corresponds to ITSM Runbook KB-POS-001. Inspects active IPv4 NIC leases, default gateway,
    TCP connectivity toward KDS and payment gateway ports, and recent Application error events.
    Strictly non-destructive: performs zero configuration changes or service restarts.

.PARAMETER KdsHost
    IPv4 address or synthetic FQDN of the store KDS controller.

.PARAMETER KdsPort
    TCP port used by the KDS controller (default: 8080).

.PARAMETER PaymentGatewayHost
    Payment gateway endpoint hostname or IPv4 address for HTTPS verification.

.EXAMPLE
    .\Test-PosKdsConnectivity.ps1 -KdsHost 10.42.18.30 -KdsPort 8080

.NOTES
    Classification : Read-Only Operational Diagnostic (L1 / On-Field)
    Signing Policy : Ready for corporate Authenticode signing (Set-AuthenticodeSignature)
    Safety         : Strictly non-destructive (Get-*, Test-NetConnection only)
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)]
    [ValidateNotNullOrEmpty()]
    [string]$KdsHost = '10.42.18.30',

    [Parameter(Mandatory = $false)]
    [ValidateRange(1, 65535)]
    [int]$KdsPort = 8080,

    [Parameter(Mandatory = $false)]
    [ValidateNotNullOrEmpty()]
    [string]$PaymentGatewayHost = 'payments.store-gateway.example'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$report = [ordered]@{
    ScriptName        = 'Test-PosKdsConnectivity'
    ReadOnlyVerified  = $true
    TimestampUtc      = (Get-Date).ToUniversalTime().ToString('o')
    NetworkInterfaces = @()
    KdsProbe          = $null
    PaymentProbe      = $null
    RecentAppErrors   = @()
    Errors            = @()
}

try {
    $ipConfigs = Get-NetIPConfiguration | Select-Object InterfaceAlias,
        @{ Name = 'IPv4Address'; Expression = { $_.IPv4Address.IPAddress -join ', ' } },
        @{ Name = 'DefaultGateway'; Expression = { $_.IPv4DefaultGateway.NextHop -join ', ' } },
        @{ Name = 'DnsServers'; Expression = { $_.DNSServer.ServerAddresses -join ', ' } }
    $report.NetworkInterfaces = @($ipConfigs)
}
catch {
    $report.Errors += "Network interface audit failed: $($_.Exception.Message)"
}

try {
    $kdsTest = Test-NetConnection -ComputerName $KdsHost -Port $KdsPort -WarningAction SilentlyContinue
    $report.KdsProbe = [PSCustomObject]@{
        Target           = $KdsHost
        Port             = $KdsPort
        TcpTestSucceeded = $kdsTest.TcpTestSucceeded
        RemoteAddress    = [string]$kdsTest.RemoteAddress
        InterfaceAlias   = $kdsTest.InterfaceAlias
    }
}
catch {
    $report.Errors += "KDS TCP probe failed: $($_.Exception.Message)"
}

try {
    $payTest = Test-NetConnection -ComputerName $PaymentGatewayHost -Port 443 -WarningAction SilentlyContinue
    $report.PaymentProbe = [PSCustomObject]@{
        Target           = $PaymentGatewayHost
        Port             = 443
        TcpTestSucceeded = $payTest.TcpTestSucceeded
        NameResolution   = [bool]$payTest.RemoteAddress
    }
}
catch {
    $report.Errors += "Payment gateway probe failed: $($_.Exception.Message)"
}

try {
    $events = Get-WinEvent -FilterHashtable @{ LogName = 'Application'; Level = 2 } -MaxEvents 10 -ErrorAction SilentlyContinue |
        Select-Object TimeCreated, Id, ProviderName, @{ Name = 'Summary'; Expression = { ($_.Message -split "`n")[0] } }
    $report.RecentAppErrors = @($events)
}
catch {
    $report.Errors += "Application event log check failed: $($_.Exception.Message)"
}

[PSCustomObject]$report
