#Requires -Version 7.0
<#
.SYNOPSIS
    Read-only Active Directory account lockout, password age, and RBAC group membership audit.

.DESCRIPTION
    Corresponds to ITSM Runbooks KB-AD-004 and KB-SEC-009. Safely audits an Active Directory
    user account's enabled/locked state, bad password counter, and current group memberships
    without executing any account unlock, password reset, or group modification.

.PARAMETER SamAccountName
    Target Active Directory SamAccountName to audit in read-only mode.

.PARAMETER DomainFqdn
    Optional Active Directory domain FQDN for domain controller discovery check.

.EXAMPLE
    .\Get-AdUserLockoutStatus.ps1 -SamAccountName 'j.doe' -DomainFqdn 'corp.example'

.NOTES
    Classification : Read-Only IAM / SOC Verification Diagnostic
    Signing Policy : Ready for corporate Authenticode signing
    Safety         : Strictly non-destructive (Get-ADUser, Get-ADPrincipalGroupMembership, nltest /dsgetdc)
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[A-Za-z0-9._-]{2,64}$')]
    [string]$SamAccountName,

    [Parameter(Mandatory = $false)]
    [ValidateNotNullOrEmpty()]
    [string]$DomainFqdn = 'corp.example'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$audit = [ordered]@{
    ScriptName        = 'Get-AdUserLockoutStatus'
    ReadOnlyVerified  = $true
    TimestampUtc      = (Get-Date).ToUniversalTime().ToString('o')
    UserStatus        = $null
    GroupMemberships  = @()
    DomainController  = @()
    Errors            = @()
}

try {
    $user = Get-ADUser -Identity $SamAccountName -Properties Enabled, LockedOut, BadPwdCount, PasswordLastSet, PasswordExpired, AccountLockoutTime, LastBadPasswordAttempt
    $audit.UserStatus = [PSCustomObject]@{
        SamAccountName         = $user.SamAccountName
        Enabled                = $user.Enabled
        LockedOut              = $user.LockedOut
        BadPwdCount            = $user.BadPwdCount
        PasswordLastSet        = $user.PasswordLastSet
        PasswordExpired        = $user.PasswordExpired
        AccountLockoutTime     = $user.AccountLockoutTime
        LastBadPasswordAttempt = $user.LastBadPasswordAttempt
    }
}
catch {
    $audit.Errors += "Active Directory user read failed (ensure RSAT AD module is installed): $($_.Exception.Message)"
}

try {
    $groups = Get-ADPrincipalGroupMembership -Identity $SamAccountName |
        Select-Object Name, GroupScope, GroupCategory |
        Sort-Object Name
    $audit.GroupMemberships = @($groups)
}
catch {
    $audit.Errors += "Active Directory group membership read failed: $($_.Exception.Message)"
}

try {
    $dcCheck = & nltest "/dsgetdc:$DomainFqdn" 2>&1
    $audit.DomainController = @($dcCheck | ForEach-Object { $_.ToString().Trim() } | Where-Object { $_ })
}
catch {
    $audit.Errors += "Domain controller discovery failed: $($_.Exception.Message)"
}

[PSCustomObject]$audit
