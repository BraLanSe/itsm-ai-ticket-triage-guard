---
id: KB-VPN-006
title: Corporate Remote Access VPN TLS & Split-Tunnel DNS Failures
category: Network & Remote Access
priority: P2
escalation_group: Network Security & Remote Access L2
script_reference: scripts/diagnostics/Get-WorkstationNetworkAudit.ps1
tags: [vpn, remote, tls, dns, split-tunnel, gateway, connectivity, firewall, network]
---

# KB-VPN-006: Corporate VPN Connectivity & DNS Resolution

## Scope & Business Impact
Covers remote employees unable to establish corporate VPN tunnels (TLS handshake timeout) or connected to VPN yet unable to resolve internal `.corp.example` hostnames.

## L1 / On-Field Diagnostic Checklist
1. **Inspect Configured VPN Profiles & Connection Status**: Verify corporate VPN adapter profile state and split-tunnel configuration in read-only mode. Expected: Corporate VPN profile listed and adapter state captured.
2. **Test VPN Gateway Reachability on Port 443**: Run `Test-NetConnection` against the corporate VPN concentrator to verify ISP/local firewall is not blocking TLS 443. Expected: `TcpTestSucceeded : True` toward VPN gateway.
3. **Audit DNS Server Assignment & Internal Resolution**: Inspect assigned DNS servers per interface and resolve an internal FQDN to verify tunnel DNS suffix routing. Expected: Corporate internal DNS servers prioritized over home router DNS.
4. **Review Windows Firewall Profile State**: Confirm Windows Defender Firewall profiles (`Domain`, `Private`, `Public`) are intact and compliant. Expected: Standard corporate firewall policy active.

## Verified Read-Only PowerShell Checks
```powershell
# Inspect Configured Windows VPN Connections
Get-VpnConnection | Select-Object Name,ServerAddress,TunnelType,ConnectionStatus,SplitTunneling
# Check DNS Servers Across Active Network Adapters
Get-DnsClientServerAddress -AddressFamily IPv4 | Select-Object InterfaceAlias,ServerAddresses
# Verify Active Network Routing Table Summary
Get-NetRoute -AddressFamily IPv4 | Select-Object -First 15 DestinationPrefix,NextHop,InterfaceAlias,RouteMetric
```
