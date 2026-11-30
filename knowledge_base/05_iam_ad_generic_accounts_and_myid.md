---
id: KB-IAM-201
kb_reference: KB-RO-IAM-005
title: IAM, MyID Self-Service vs Compte AD Générique, Réactivation & Poste AD
domain: IAM & Postes de travail
category: Identity & Access Management (IAM / Active Directory)
priority: P2
ci_to_use: Compte générique / AD -> ParkOps Active Directory | Inscription/Reset MyID -> MyID | Poste hors domaine -> Device ID du PC
escalation_group: euc-servicedesk-n1
escalation_prerequisites: Nom complet du compte utilisateur (ex. CORP\usr_gen01) ou identifiant MyID; Nom complet et numéro de téléphone de l'appelant; Vérification d'identité et type DirectoryPortal (Staff vs Externe IDR-3PV); Statut 'Eligible for New User Registration' (Yes/No) si MyID; Contexte réseau (CorpNet sur site ou hors réseau); Message d'erreur exact et capture d'écran
script_reference: scripts/diagnostics/Get-AdUserLockoutStatus.ps1
tags: [active, directory, ad, generique, generic, mot, de, passe, password, reset, myid, reactivation, compte, lockout, domaine, desactive, mfa, okta, admin, 48h]
---

# KB-RO-IAM-005: Arbre de Décision IAM — MyID, Comptes AD Génériques & Postes AD

## Règles de Décision IAM / Active Directory
- **Réinitialisation mot de passe — Compte Nominatif vs Compte Générique :**
  - *Compte utilisateur classique (nominatif)* : passage obligatoire en self-service via **MyID** (`https://itsm.resortops.local/myid`). Toujours contrôler dans `DirectoryPortal > MyID Snapshot` le champ `Eligible for New User Registration` : si **`No`**, ne JAMAIS relancer une nouvelle inscription (orienter vers la réinitialisation).
  - *Compte utilisateur générique* (description AD `Utilisateur générique...`, non rattaché à une seule personne) : **non modifiable via MyID** -> escalade vers **`euc-servicedesk-n1`** après vérification d'identité.
- **Demande de nouveau compte, boîte mail ou réactivation AD :**
  - *Pas de compte réseau* ou *ajout d'adresse mail* : pas de ticket incident -> le manager doit soumettre le formulaire sur **IT Request Portal**.
  - *Compte + e-mail déjà existants (demande de réactivation ou anomalie)* : ticket vers **`euc-iam-security`** (uniquement après contrôle d'identité strict et validation hiérarchique).
- **Ajout d'un utilisateur dans un groupe AD :** pas de ticket -> orienter vers **IT Request Portal** (*Demander l'accès aux applications métier*, type `Ajouter`, application `ParkOps Active Directory`).
- **Vérifier un poste (Device) dans l'Active Directory :** rechercher l'objet ordinateur dans ADUC :
  - *Introuvable (poste plus sur le domaine)* -> **`euc-field-ops`**.
  - *Trouvé mais désactivé* (inactivité prolongée, sécurité, patch manquant ; lire le champ Description) -> **`euc-servicedesk-n1`**.
- **Incidents MyID / MFA non résolus :**
  - *Mot de passe toujours expiré après réinitialisation confirmée* -> **`app-global-iam`**.
  - *Autre incident MyID non résolu* -> **`sec-global-auth`**.
  - *Droits admin temporaires 48h* : via Software Center (`TSK - Droits d'admin`, poste attribué uniquement).

## Checklist Chronologique N1 avant Escalade
1. **Contrôler l'identité et la nature du compte**: Vérifier l'identité officielle de l'appelant et déterminer s'il s'agit d'un compte nominatif (MyID), d'un **compte AD générique**, ou d'une demande de réactivation soumise à validation manager. Expected: Prévention de toute réinitialisation frauduleuse et distinction Nominatif vs Générique.
2. **Vérifier le profil DirectoryPortal & le statut AD en lecture seule**: Contrôler l'état du compte dans AD (`Enabled`, `LockedOut`, `Description`, `PasswordLastSet`) et, pour MyID, la valeur `Eligible for New User Registration`. Expected: Diagnostic factuel (verrouillé, désactivé, générique ou non éligible).
3. **Appliquer la règle de contournement / self-service**: Si nominatif -> guider sur MyID (16 caractères requis, 2 champs identiques) ; si création/groupe AD -> rediriger vers IT Request Portal ; si compte générique -> préparer le transfert vers `euc-servicedesk-n1`. Expected: Respect strict du circuit IAM sans contournement hors procédure.
4. **Collecter les prérequis obligatoires d'escalade**: Noter le nom complet du compte (`CORP\...`), nom et téléphone de l'appelant, contexte réseau (CorpNet/externe) et message d'erreur exact. Expected: Transfert conforme vers `euc-servicedesk-n1`, `euc-iam-security`, `app-global-iam` ou `sec-global-auth`.

## Verified Read-Only PowerShell Checks
```powershell
# Audit AD Account Status, Lockout State and Generic Description (Read-Only)
Get-ADUser -Identity 'SAM_ACCOUNT_NAME' -Properties Enabled,LockedOut,BadPwdCount,PasswordLastSet,Description | Select-Object SamAccountName,Enabled,LockedOut,BadPwdCount,PasswordLastSet,Description
# Verify Active Directory Group Memberships (Read-Only)
Get-ADPrincipalGroupMembership -Identity 'SAM_ACCOUNT_NAME' | Select-Object Name,GroupScope,GroupCategory
# Verify Active Directory Domain Controller Discovery
nltest /dsgetdc:resortops.local
```
