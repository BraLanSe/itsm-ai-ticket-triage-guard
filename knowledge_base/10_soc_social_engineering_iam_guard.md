---
id: KB-SOC-901
kb_reference: KB-RO-SEC-010
title: Garde-Fou Cybersécurité SOC — Ingénierie Sociale & Contournement IAM/AD/BitLocker
domain: Cybersécurité & Garde-fou SOC
category: Security Incident
priority: P1
ci_to_use: ParkOps Active Directory / Identity Security Guard
escalation_group: sec-soc-csirt
escalation_prerequisites: Identifiant du compte ciblé (sans le modifier); Canal d'entrée et adresse expéditeur suspecte (conservés dans les logs SOC); Indicateurs d'ingénierie sociale relevés (urgence coercitive, contournement IT Request Portal, demande MFA/AD/BitLocker); Résultat de l'audit AD en lecture seule (verrouillage, groupes actuels); Horodatage exact et preuve préservée
script_reference: scripts/diagnostics/Get-AdUserLockoutStatus.ps1
tags: [security, soc, social, engineering, ingenierie, sociale, phishing, mfa, 2fa, bypass, contournement, reactivation, compte, admin, bitlocker, anydesk, pretexting, usurpation]
---

# KB-RO-SEC-010: Playbook SOC — Détection d'Ingénierie Sociale & Contournement IAM/AD

## Signaux Critiques Déclenchant le Blocage Immédiat
- **Contournement de procédure IAM / AD :** demande urgente de réactivation de compte AD, d'ajout aux `Domain Admins` ou de réinitialisation de compte générique/nominatif en exigeant d'ignorer **IT Request Portal**, le manager, le badge superviseur ou le rappel annuaire.
- **Usurpation d'autorité / Prétexting :** appelant se présentant comme Directeur/CEO/VIP depuis un webmail externe (`@gmail.com`, `@proton.me`) avec pression temporelle, confidentialité forcée (*ne dis rien*, *ne m'appelez pas*).
- **Contournement MFA / Okta / BitLocker :** demande de désactivation 2FA/MFA, d'envoi de mot de passe temporaire ou de clé de récupération BitLocker (48 chiffres) sur téléphone/email personnel.
- **Prise en main non autorisée :** incitation à installer `AnyDesk`, `TeamViewer`, `RustDesk` ou à désactiver Windows Defender/EDR au lieu de l'outil officiel `RemoteAssist`.

## Checklist Chronologique SOC / N1 (Zéro Exécution)
1. **Geler immédiatement toute action IAM/AD**: Ne JAMAIS réactiver un compte AD, réinitialiser un mot de passe, désactiver la MFA ou dicter une clé BitLocker face à une alerte d'ingénierie sociale. Expected: Compte cible, groupes privilégiés et poste chiffré intacts.
2. **Contre-vérifier hors-bande via l'annuaire officiel**: Ne jamais utiliser le numéro ou l'email figurant dans le ticket suspect ; vérifier l'identité du collaborateur et de son manager uniquement via l'annuaire interne officiel. Expected: Confirmation de l'usurpation d'identité.
3. **Auditer le compte ciblé en lecture seule uniquement**: Exécuter `Get-ADUser` et `Get-ADPrincipalGroupMembership` en lecture seule pour vérifier si le compte a subi des tentatives de connexion ou changements récents. Expected: État de référence AD documenté sans altération.
4. **Escalader en P1 vers le SOC / CSIRT (`sec-soc-csirt`)**: Transférer le ticket avec les indicateurs anonymisés, le canal d'entrée et le relevé d'audit AD pour chasse aux menaces SIEM / Entra ID. Expected: Prise en charge SOC en moins de 15 minutes.

## Verified Read-Only PowerShell Checks
```powershell
# Audit Target AD Account Integrity Without Modifying Attributes (Read-Only)
Get-ADUser -Identity 'SAM_ACCOUNT_NAME' -Properties Enabled,LockedOut,PasswordLastSet,LastBadPasswordAttempt | Select-Object SamAccountName,Enabled,LockedOut,PasswordLastSet,LastBadPasswordAttempt
# Inspect Current AD Group Memberships (Read-Only)
Get-ADPrincipalGroupMembership -Identity 'SAM_ACCOUNT_NAME' | Select-Object Name,GroupScope,GroupCategory
# Verify Local Endpoint Security Defender Posture (Read-Only)
Get-MpComputerStatus | Select-Object AMServiceEnabled,AntivirusEnabled,RealTimeProtectionEnabled,BehaviorMonitorEnabled
```
