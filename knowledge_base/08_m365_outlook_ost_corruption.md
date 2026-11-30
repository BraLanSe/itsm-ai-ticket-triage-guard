---
id: KB-M365-008
title: Microsoft Outlook M365 OST Cache Corruption & Profile Diagnostics
category: Modern Workplace / Messaging
priority: P3
escalation_group: Modern Workplace L2 (Messaging & Exchange)
script_reference: scripts/diagnostics/Get-WorkstationNetworkAudit.ps1
tags: [outlook, m365, ost, mailbox, messagerie, exchange, email, profile, cache]
---

# KB-M365-008: Outlook / M365 OST Cache & Profile Errors

## Scope & Business Impact
Troubleshoots Microsoft Outlook hanging on splash screen, `Cannot open your default e-mail folders` errors, and oversized or corrupted `.ost` local cache files (> 45 GB).

## L1 / On-Field Diagnostic Checklist
1. **Verify Running Outlook Process & Memory Footprint**: Check active `OUTLOOK` process instances and resource consumption in read-only mode. Expected: Single healthy process without hung zombie handles.
2. **Audit Local OST File Sizes & Disk Free Space**: Inspect `%LOCALAPPDATA%\Microsoft\Outlook` read-only for `.ost` files approaching the 50 GB limit and confirm system drive free space. Expected: OST file size and available C: volume capacity recorded.
3. **Test Exchange Online AutoDiscover & HTTPS Connectivity**: Verify TCP 443 connectivity to `outlook.office365.com` to rule out transport blocks. Expected: `TcpTestSucceeded : True`.
4. **Inspect Recent Outlook Application Crashes**: Retrieve recent Application error events from provider `Outlook` or `Application Error`. Expected: Faulting module or add-in name identified for safe-mode triage.

## Verified Read-Only PowerShell Checks
```powershell
# Inspect System Volume Free Space
Get-Volume -DriveLetter C | Select-Object DriveLetter,FileSystemLabel,SizeRemaining,Size
# Test HTTPS Connectivity to Exchange Online
Test-NetConnection -ComputerName outlook.office365.com -Port 443
# Review Recent Application Event Logs (Last 10)
Get-WinEvent -LogName Application -MaxEvents 10 | Select-Object TimeCreated,Id,ProviderName,LevelDisplayName,Message
```
