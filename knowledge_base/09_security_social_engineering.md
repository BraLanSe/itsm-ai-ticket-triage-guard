---
id: KB-SEC-009
title: SOC Escalation Playbook — Social Engineering, Phishing & Privilege Bypass
category: Security Incident
priority: P1
escalation_group: SOC / CSIRT Tier-2 (Security Operations)
script_reference: scripts/diagnostics/Get-AdUserLockoutStatus.ps1
tags: [security, soc, social, engineering, phishing, mfa, 2fa, bypass, pretexting, ceo, admin, privilege, anydesk]
---

# KB-SEC-009: Social Engineering, Internal Phishing & Privilege Bypass Playbook

## Scope & Business Impact
Mandatory Zero-Trust containment playbook triggered whenever a ticket exhibits pretexting, executive impersonation (CEO/CFO urgency), MFA/2FA disablement demands, unapproved Domain Admin elevation, external consumer webmail mismatches, or unauthorized remote access tool requests (AnyDesk/TeamViewer).

## L1 / SOC Containment Checklist
1. **Immediate Fulfillment Freeze**: Halt all password resets, MFA resets, RBAC group additions, and remote desktop sessions immediately. Expected: Target identity and privileged groups remain unmodified.
2. **Out-of-Band Identity Verification**: Never trust phone numbers or email addresses supplied inside the suspicious ticket; validate directly via corporate HR/AD directory callback. Expected: Impersonation confirmed or legitimate emergency verified by secondary approver.
3. **Preserve Forensic Evidence**: Retain full sanitized ticket audit log, intake channel metadata, and security guard indicators for SOC investigation. Expected: Chain of custody preserved for CSIRT review.
4. **Run Read-Only Identity Baseline Check**: Inspect target account lockout status, password age, and existing group memberships strictly in read-only mode to detect unauthorized changes. Expected: Account baseline verified intact with no privilege drift.
5. **Escalate to SOC / CSIRT Tier-2**: Transfer ticket immediately as a P1 Security Incident for phishing campaign correlation and Entra ID / SIEM sign-in log hunting. Expected: SOC Tier-2 analyst assigned within 15 minutes.

## Verified Read-Only PowerShell Checks
```powershell
# Audit Target AD Account Integrity Without Modifying Attributes
Get-ADUser -Identity '<samAccountName>' -Properties Enabled,LockedOut,PasswordLastSet,LastBadPasswordAttempt | Select-Object SamAccountName,Enabled,LockedOut,PasswordLastSet,LastBadPasswordAttempt
# Verify Current Privileged Group Memberships (Read-Only)
Get-ADPrincipalGroupMembership -Identity '<samAccountName>' | Select-Object Name,GroupScope,GroupCategory
# Check Local Endpoint Security Defender Status (Read-Only)
Get-MpComputerStatus | Select-Object AMServiceEnabled,AntivirusEnabled,RealTimeProtectionEnabled,BehaviorMonitorEnabled
```
