---
id: KB-BIT-202
kb_reference: KB-RO-BIT-006
title: BitLocker — Déverrouillage Poste Bloqué & Récupération Clé MBAM
domain: IAM & Postes de travail
category: Endpoint Security & Disk Encryption (BitLocker)
priority: P2
ci_to_use: Device ID du PC (étiquette bleue sur l'unité centrale / châssis, jamais l'écran)
escalation_group: euc-workstation
escalation_prerequisites: Identité vérifiée de l'appelant (contrôle sécurité obligatoire); Device ID du poste (étiquette bleue); 8 premiers caractères du Recovery Key ID affiché sur l'écran bleu BitLocker; Confirmation de présence ou d'absence de l'écran bleu BitLocker; Numéro de téléphone et localisation du collaborateur
script_reference: scripts/diagnostics/Get-WorkstationNetworkAudit.ps1
tags: [bitlocker, mbam, recovery, key, cle, 48, chiffres, ecran, bleu, deblocage, unlock, chiffrement, disque, demarrage]
---

# KB-RO-BIT-006: Arbre de Décision BitLocker (Déverrouillage & Console MBAM)

## Règles de Traitement & Sécurité BitLocker
- **Écran bleu BitLocker présent au démarrage (Recovery Key ID affiché) :**
  1. Réaliser la **vérification d'identité stricte** de l'appelant (ne JAMAIS dicter une clé de récupération à un tiers non vérifié ou par email externe).
  2. Demander les **8 premiers caractères** du `Recovery Key ID` affiché sur l'écran bleu.
  3. Se connecter au portail **MBAM Helpdesk** (`https://itsm.resortops.local/mbam-helpdesk`) -> onglet *Récupération de lecteur* -> saisir l'ID de clé (motif : *Ordre de démarrage du système d'exploitation*).
  4. Dicter oralement la **clé de récupération de 48 chiffres**, vérifier le redémarrage normal sous Windows, puis cliquer sur *Terminer* et clôturer au N1.
- **Pas d'écran bleu BitLocker / erreur TPM ou récupération impossible dans MBAM :** escalader vers **`euc-workstation`** avec le `Device ID` du poste en CI.

## Checklist Chronologique N1 avant Escalade
1. **Confirmer l'affichage de l'écran bleu BitLocker**: Vérifier si l'utilisateur voit bien l'écran bleu de récupération BitLocker affichant un `Recovery Key ID` (sinon routage immédiat vers `euc-workstation`). Expected: Confirmation du mode de blocage (écran bleu vs panne boot/TPM).
2. **Exécuter la vérification d'identité sécurité**: Valider l'identité de l'appelant dans l'annuaire interne avant toute consultation de la console MBAM. Expected: Identité du détenteur légitime du poste confirmée.
3. **Collecter les 8 premiers caractères du Recovery Key ID et le Device ID**: Relever les 8 premiers caractères de la clé et le `Device ID` (étiquette bleue sur le châssis). Expected: Paramètres prêts pour la requête MBAM ou l'escalade.
4. **Déverrouiller via MBAM ou escalader**: Si clé trouvée dans MBAM -> dicter oralement les 48 chiffres et valider le boot Windows ; si introuvable ou sans écran bleu -> escalader à `euc-workstation`. Expected: Poste débloqué en N1 ou escalade documentée.

## Verified Read-Only PowerShell Checks
```powershell
# Inspect System Volume Encryption and Disk Health (Read-Only)
Get-Volume -DriveLetter C | Select-Object DriveLetter,FileSystemLabel,HealthStatus,SizeRemaining,Size
# Inspect TPM and Hardware Computer Info (Read-Only)
Get-CimInstance -ClassName Win32_ComputerSystem | Select-Object Name,Domain,Manufacturer,Model
# Check Recent System Boot and Security Event Logs
Get-WinEvent -LogName System -MaxEvents 10 | Select-Object TimeCreated,Id,ProviderName,LevelDisplayName,Message
```
