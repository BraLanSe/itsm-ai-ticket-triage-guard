---
id: KB-POS-001
title: POS Terminal & Kitchen Display System (KDS) Outage Diagnostics
category: Retail POS & Store Systems
priority: P1
escalation_group: Retail Field Support L2 / Store Network Ops
script_reference: scripts/diagnostics/Test-PosKdsConnectivity.ps1
tags: [pos, kds, caisse, checkout, payment, tpe, store, tcp, 9100, 8080, outage]
---

# KB-POS-001: POS Terminal & KDS Connectivity Outage

## Scope & Business Impact
Covers Point-of-Sale (POS) checkout terminals losing connectivity to Kitchen Display System (KDS) controllers, receipt printers, or payment gateway endpoints during live store operations. Multi-lane checkout outages qualify as **P1 Critical**.

## L1 / On-Field Diagnostic Checklist
1. **Confirm Store Scope & Power/Link LEDs**: Verify whether the outage impacts a single lane or all store POS terminals, and confirm Ethernet link lights on the store switch port. Expected: Isolated lane vs. store-wide VLAN fault clearly identified.
2. **Verify POS VLAN IP Lease & Gateway**: Check active IPv4 lease on the POS subnet and verify default gateway reachability without modifying NIC settings. Expected: Valid DHCP/static lease on POS VLAN and sub-5ms gateway ping.
3. **Test KDS & Payment Gateway TCP Ports**: Validate TCP reachability from the POS host toward the KDS controller (port 8080/9100) and payment gateway (port 443). Expected: `TcpTestSucceeded : True` for both KDS and payment gateway.
4. **Inspect Local POS Middleware Services & Logs**: Check that POS middleware and local print/order routing services are in `Running` state and review recent Application error events. Expected: Services running with zero socket timeout errors.
5. **Escalate Store-Wide Outage to Field L2**: If multiple terminals fail gateway or KDS TCP probes simultaneously, escalate immediately with diagnostic transcript to Retail Field Support L2. Expected: L2 takes bridge ownership within 15-minute P1 SLA.

## Verified Read-Only PowerShell Checks
```powershell
# Check POS NIC IPv4 Configuration and Default Gateway
Get-NetIPConfiguration | Select-Object InterfaceAlias,IPv4Address,IPv4DefaultGateway,DNSServer
# Test TCP Connectivity to KDS Controller (Port 8080)
Test-NetConnection -ComputerName 10.42.18.30 -Port 8080
# Inspect POS Application Event Logs (Last 10)
Get-WinEvent -LogName Application -MaxEvents 10 | Select-Object TimeCreated,Id,ProviderName,LevelDisplayName,Message
```
