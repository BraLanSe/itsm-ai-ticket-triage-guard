---
id: KB-WKS-204
kb_reference: KB-RO-WKS-008
title: Bureautique, Device ID, Office/Outlook, Menu LANA, Lenovo Dock & Disque Plein
domain: IAM & Postes de travail
category: Modern Workplace & Bureautique
priority: P3
ci_to_use: Matériel ou logiciel général / Office365 -> Device ID du PC (étiquette bleue unité centrale ; sinon 'desktop pc' / 'laptop pc') | Menu LANA multi-users -> ParkOps Active Directory
escalation_group: euc-servicedesk-n1
escalation_prerequisites: Nom complet et téléphone de l'appelant; Device ID du PC (lu sur l'unité centrale, jamais l'écran); Impact (1 seul utilisateur ou plusieurs utilisateurs ?); Licence Office vérifiée (F3 web uniquement vs E5); Message d'erreur exact et actions Software Center réalisées
script_reference: scripts/diagnostics/Get-DisplayLinkDiagnostics.ps1
tags: [bureautique, device, id, office, outlook, f3, e5, onedrive, lana, appnet, lenovo, dock, ecran, displaylink, disque, plein, file, server, imprimante, hp]
---

# KB-RO-WKS-008: Arbre de Décision Bureautique, Office, Menu LANA & Périphériques PC

## Règles de Routage Bureautique & Logiciel
- **Règle d'or Device ID & CI :**
  - Le `Device ID` figure sur l'**étiquette bleue** collée sur l'**unité centrale** (jamais sur l'écran). Si manquant -> **`euc-field-ops`**.
  - *Incident matériel (PC, clavier, souris, écran)* -> **`euc-field-ops`**.
  - *Logiciel général / Office 365 / Outlook* -> **`euc-servicedesk-n1`**, sous-catégorie `Software`, CI = `Device ID` (pas de CI au nom du logiciel Office).
- **Outlook ne synchronise plus / Licences Office :** vérifier la licence (F3 = web OWA uniquement ; E5 = client lourd). Si plantage Outlook -> désactiver la connexion limitée + installer `TSK - MAJ - Microsoft Office 365 Apps` (Software Center). Si déconnexion compte *Work or School* nécessaire : **NE JAMAIS déconnecter le domaine AD**. Si persiste -> **`euc-servicedesk-n1`**.
- **Menu LANA figé sur `appnet` ou application absente :** vérifier l'appartenance au groupe AD requis ; si présent, lancer `TSK - REPAIR LANA` (Software Center). *1 utilisateur* -> **`euc-servicedesk-n1`** ; *plusieurs utilisateurs* -> **`ops-messaging-mcss`** (CI : `ParkOps Active Directory`).
- **PC Lenovo (son, caméra, station d'accueil / écrans externes) :** lancer *Lenovo System Update* (Critical updates, PC sur secteur) -> si persiste **`euc-servicedesk-n1`**.
- **Disque dur saturé :** libérer OneDrive / Temp / installer `scr - Nettoyage de disque` (Software Center) puis reboot -> **`euc-servicedesk-n1`**.
- **Serveur de fichiers `H:` :** *1 utilisateur* -> **`euc-servicedesk-n1`** ; *plusieurs utilisateurs* -> **`ops-datacenter-itoc`** (procédure Incidents Multiples).

## Checklist Chronologique N1 avant Escalade
1. **Relever le Device ID exact et distinguer Matériel vs Logiciel**: Demander le `Device ID` sur l'étiquette bleue du châssis (pas de l'écran) et vérifier s'il s'agit d'une panne matérielle (`euc-field-ops`) ou logicielle (`euc-servicedesk-n1`). Expected: CI et périmètre bureautique validés.
2. **Qualifier l'impact (1 poste vs plusieurs postes)**: Pour Menu LANA (`appnet`), serveur de fichiers `H:` ou serveur d'impression, confirmer si d'autres utilisateurs sont touchés. Expected: Escalade immédiate vers `ops-messaging-mcss` ou `ops-datacenter-itoc` si incident multiple.
3. **Appliquer le dépannage Software Center / Diagnostic lecture seule**: Vérifier espace disque, services d'affichage/DisplayLink, processus OneDrive/Outlook et lancer le package Software Center adapté (`TSK - REPAIR LANA`, `scr - Nettoyage de disque`, `Lenovo System Update`). Expected: Résolution au premier contact ou diagnostic technique collecté.
4. **Compléter les prérequis avant escalade**: Documenter Device ID, licence F3/E5 (si Office), chemin complet `H:\...` (si File Server) et message d'erreur exact. Expected: Ticket routé proprement sans rejet.

## Verified Read-Only PowerShell Checks
```powershell
# Inspect System Volume Free Space (Read-Only)
Get-Volume -DriveLetter C | Select-Object DriveLetter,FileSystemLabel,SizeRemaining,Size
# Verify DisplayLink and Display PnP Device Status
Get-PnPDevice -Class Display | Select-Object Status,FriendlyName,InstanceId
# Check Running OneDrive Process Version
Get-Process -Name OneDrive -ErrorAction SilentlyContinue | Select-Object ProcessName,Id,ProductVersion,StartTime
```
