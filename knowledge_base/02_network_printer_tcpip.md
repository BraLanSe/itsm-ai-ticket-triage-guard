---
id: KB-PRN-002
title: Network Printer TCP/IP Port 9100 & Print Spooler Diagnostics
category: Workplace & Peripherals
priority: P2
escalation_group: Workplace Infrastructure L2 / Network Ops
script_reference: scripts/diagnostics/Get-NetworkPrinterHealth.ps1
tags: [printer, imprimante, tcp, ip, 9100, spooler, queue, vlan, print, lpd]
---

# KB-PRN-002: Network Printer TCP/IP & Spooler Troubleshooting

## Scope & Business Impact
Resolves corporate network printers appearing offline, print jobs stuck in `Printing` or `Error` states, and TCP/IP RAW port 9100 connectivity issues across print VLANs.

## L1 / On-Field Diagnostic Checklist
1. **Verify Printer Status & Local Queue**: Inspect the Windows printer object status and list queued print jobs to identify stalled or oversized jobs. Expected: Printer status reported as `Normal` and stuck job IDs identified.
2. **Check Print Spooler Windows Service**: Confirm the `Spooler` service is running and set to `Automatic` startup without restarting it prematurely during diagnosis. Expected: `Spooler` service status is `Running`.
3. **Validate TCP Port 9100 Reachability**: Execute a read-only TCP handshake test to the target printer IP on RAW port 9100 (and 631/IPP if applicable). Expected: `TcpTestSucceeded : True` confirming VLAN routing and firewall allowlist.
4. **Verify Standard TCP/IP Port Configuration**: Inspect the configured printer port IP address and SNMP status setting to detect DHCP IP drift or misconfigured WSD ports. Expected: Printer mapped to static Standard TCP/IP port matching print server reservation.

## Verified Read-Only PowerShell Checks
```powershell
# Check Windows Print Spooler Service Status
Get-Service -Name Spooler | Select-Object Name,Status,StartType
# List Installed Network Printers and Configured Ports
Get-Printer | Select-Object Name,PrinterStatus,PortName,DriverName
# Test Printer RAW TCP Port 9100 Connectivity
Test-NetConnection -ComputerName 192.168.50.45 -Port 9100
```
