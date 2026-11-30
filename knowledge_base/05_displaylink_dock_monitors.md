---
id: KB-DL-005
title: DisplayLink USB-C Docking Station Dual Monitor Black Screen
category: Hardware & Endpoint Peripherals
priority: P3
escalation_group: Endpoint Engineering L2 / Deskside Support
script_reference: scripts/diagnostics/Get-DisplayLinkDiagnostics.ps1
tags: [displaylink, dock, docking, monitor, ecran, usb-c, display, driver, black, screen, hardware]
---

# KB-DL-005: DisplayLink USB-C Docking Station Monitor Issues

## Scope & Business Impact
Resolves black screens, undetected dual external monitors, or flickering displays on corporate laptops connected to DisplayLink USB-C docking stations—commonly triggered after Windows feature/cumulative updates.

## L1 / On-Field Diagnostic Checklist
1. **Check DisplayLink Core Service Status**: Verify that the `DisplayLinkManager` Windows service is installed and currently `Running`. Expected: `DisplayLinkManager` service active without crash loops.
2. **Inspect Plug-and-Play Display & USB Device Health**: Enumerate `Display` and `USB` PnP devices to check for yellow bang (`Error` / `Degraded`) status codes after Windows updates. Expected: DisplayLink Graphics Adapter present with status `OK`.
3. **Audit Installed DisplayLink Driver Version**: Query WMI/CIM signed video controller drivers to confirm the installed DisplayLink graphics version meets the corporate minimum baseline. Expected: Signed DisplayLink driver version recorded for L2 packaging check.
4. **Verify Recent Windows Hotfixes**: List recently applied Windows updates (last 7 days) to correlate monitor regression with a cumulative OS patch. Expected: Recent KB numbers captured for driver compatibility check.

## Verified Read-Only PowerShell Checks
```powershell
# Verify DisplayLink Manager Service State
Get-Service -Name '*DisplayLink*' -ErrorAction SilentlyContinue | Select-Object Name,Status,StartType
# Enumerate Display PnP Devices and Error Status
Get-PnPDevice -Class Display | Select-Object Status,FriendlyName,InstanceId
# Inspect Installed Video Controller Driver Versions
Get-CimInstance -ClassName Win32_VideoController | Select-Object Name,DriverVersion,DriverDate,Status
```
