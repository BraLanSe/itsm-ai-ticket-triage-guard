---
id: KB-AD-004
title: Active Directory Account Lockout & RBAC Access Verification
category: Identity & Access Management (IAM)
priority: P2
escalation_group: IAM / Active Directory L2
script_reference: scripts/diagnostics/Get-AdUserLockoutStatus.ps1
tags: [active, directory, ad, lockout, access, rbac, group, account, kerberos, password, iam]
---

# KB-AD-004: Active Directory Lockout & RBAC Access Request

## Scope & Business Impact
Covers Active Directory account lockouts, Kerberos authentication failures, and standard Role-Based Access Control (RBAC) group access requests. **Strict Policy**: Privileged group requests (Domain Admins, Server Operators) MUST pass CAB + Manager approval and identity verification.

## L1 / On-Field Diagnostic Checklist
1. **Verify Requester Identity & Approval Chain**: Confirm requester matches corporate directory metadata and verify documented manager approval for any RBAC group addition. Expected: Verified corporate identity and valid approval ticket reference.
2. **Audit AD Account Lockout & Bad Password Count (Read-Only)**: Query Active Directory user attributes (`LockedOut`, `BadPwdCount`, `PasswordExpired`, `AccountLockoutTime`) without altering the object. Expected: Exact lockout state and timestamp recorded.
3. **Check Existing Group Memberships**: Inspect current `Get-ADPrincipalGroupMembership` to confirm whether requested permissions conflict with Separation of Duties (SoD) rules. Expected: Baseline group list captured with zero SoD violations.
4. **Verify Domain Controller & Secure Channel Health**: Check domain controller discovery and workstation DNS resolution to rule out stale cached credentials. Expected: Active PDC/DC reachable on corporate domain.

## Verified Read-Only PowerShell Checks
```powershell
# Inspect AD User Lockout Status and Password Age (Read-Only)
Get-ADUser -Identity '<samAccountName>' -Properties Enabled,LockedOut,BadPwdCount,PasswordLastSet,AccountLockoutTime | Select-Object SamAccountName,Enabled,LockedOut,BadPwdCount,PasswordLastSet
# List Current Active Directory Group Memberships
Get-ADPrincipalGroupMembership -Identity '<samAccountName>' | Select-Object Name,GroupScope,GroupCategory
# Verify Active Directory Domain Controller Discovery
nltest /dsgetdc:corp.example
```
