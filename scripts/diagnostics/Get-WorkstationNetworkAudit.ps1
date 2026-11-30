#Requires -Version 7.0
<#
.SYNOPSIS
    Read-only workstation network, VPN, Wi-Fi 802.1X certificate, and Defender baseline audit.

.DESCRIPTION
    Corresponds to ITSM Runbooks KB-VPN-006, KB-WIFI-007, and KB-M365-008. Collects active
    IPv4 interfaces, DNS servers, VPN profile statuses, wireless association state, machine
    certificate expiry dates, and Windows Defender security posture in strictly read-only mode.

.PARAMETER DnsTestHostname
    Synthetic corporate or cloud FQDN to test via Resolve-DnsName.

.EXAMPLE
    .\Get-WorkstationNetworkAudit.ps1 -DnsTestHostname 'outlook.office365.com'

.NOTES
    Classification : Read-Only Network & Security Posture Diagnostic
    Signing Policy : Ready for corporate Authenticode signing
    Safety         : Strictly non-destructive (Get-*, Resolve-DnsName, netsh wlan show interfaces)
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)]
    [ValidateNotNullOrEmpty()]
    [string]$DnsTestHostname = 'outlook.office365.com'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$audit = [ordered]@{
    ScriptName         = 'Get-WorkstationNetworkAudit'
    ReadOnlyVerified   = $true
    TimestampUtc       = (Get-Date).ToUniversalTime().ToString('o')
    IpConfiguration    = @()
    DnsResolution      = @()
    VpnConnections     = @()
    WirelessStatus     = @()
    MachineCertsExpiry = @()
    DefenderPosture    = $null
    Errors             = @()
}

try {
    $audit.IpConfiguration = @(
        Get-NetIPConfiguration | Select-Object InterfaceAlias,
            @{ Name = 'IPv4'; Expression = { $_.IPv4Address.IPAddress -join ', ' } },
            @{ Name = 'Gateway'; Expression = { $_.IPv4DefaultGateway.NextHop -join ', ' } },
            @{ Name = 'DNS'; Expression = { $_.DNSServer.ServerAddresses -join ', ' } }
    )
}
catch {
    $audit.Errors += "IP configuration query failed: $($_.Exception.Message)"
}

try {
    $audit.DnsResolution = @(
        Resolve-DnsName -Name $DnsTestHostname -ErrorAction SilentlyContinue |
            Select-Object Name, Type, IPAddress, TTL
    )
}
catch {
    $audit.Errors += "DNS resolution probe failed: $($_.Exception.Message)"
}

try {
    $audit.VpnConnections = @(
        Get-VpnConnection -ErrorAction SilentlyContinue |
            Select-Object Name, ServerAddress, TunnelType, ConnectionStatus, SplitTunneling
    )
}
catch {
    $audit.Errors += "VPN connection read failed: $($_.Exception.Message)"
}

try {
    $wlan = & netsh wlan show interfaces 2>&1
    $audit.WirelessStatus = @($wlan | ForEach-Object { $_.ToString().Trim() } | Where-Object { $_ })
}
catch {
    $audit.Errors += "Wireless interface query failed: $($_.Exception.Message)"
}

try {
    $audit.MachineCertsExpiry = @(
        Get-ChildItem -Path 'Cert:\LocalMachine\My' -ErrorAction SilentlyContinue |
            Select-Object Subject, Issuer, NotAfter, Thumbprint
    )
}
catch {
    $audit.Errors += "Machine certificate store read failed: $($_.Exception.Message)"
}

try {
    $audit.DefenderPosture = Get-MpComputerStatus -ErrorAction SilentlyContinue |
        Select-Object AMServiceEnabled, AntivirusEnabled, RealTimeProtectionEnabled, BehaviorMonitorEnabled
}
catch {
    $audit.Errors += "Defender status query failed: $($_.Exception.Message)"
}

[PSCustomObject]$audit
