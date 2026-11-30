---
id: KB-TAB-104
kb_reference: KB-RO-TAB-004
title: Tablettes Terrain POS/Onstage, Wi-Fi Multi-Tablettes & Imprimante Bluetooth
domain: Matériel Terrain & Monétique
category: Mobile Devices & Wireless POS
priority: P2
ci_to_use: 1 tablette -> Device ID tablette + LBR/N° terminal | Toutes tablettes Wi-Fi KO -> ParkOps WIFI-PARK ou WIFI-HOTEL (Production)
escalation_group: ops-network
escalation_prerequisites: Identifiant utilisateur et téléphone; Numéro LBR, numéro de tablette et Device ID; Localisation exacte (nom du point de vente / zone); Périmètre exact (1 seule tablette ou TOUTES les tablettes du point de vente ?); Exemples de n° de transaction si anomalie de clôture paiement A920; Message d'erreur exact
script_reference: scripts/diagnostics/Get-WorkstationNetworkAudit.ps1
tags: [tablette, wifi, bluetooth, imprimante, epson, a920, socle, charge, scanner, init, multi-tablettes, appairage, perte]
---

# KB-RO-TAB-004: Arbre de Décision Tablettes Terrain & Imprimantes Bluetooth

## Arbre de Routage selon le Symptôme & le Périmètre
- **Perte de connexion Wi-Fi (Question critique : 1 tablette ou TOUTES ?) :**
  - *1 seule tablette* : vérifier la force du signal Wi-Fi et déplacer la tablette dans une autre zone du point de vente ; si persiste -> **`euc-field-ops`**.
  - *TOUTES les tablettes du point de vente perdent le Wi-Fi* -> **`ops-network`** + informer immédiatement les coordinateurs SDC (procédure Incidents Utilisateurs Multiples).
- **Tablette ne communique pas avec TPE PAX A920 ou Imprimante EPSON Bluetooth :**
  - Vérifier la charge batterie du TPE/imprimante et la présence du rouleau de papier.
  - **Ordre strict d'appairage Bluetooth :** éteindre la tablette ET l'imprimante -> rallumer **l'imprimante EN PREMIER**, puis la tablette -> retester l'impression. Si persiste -> **`euc-field-ops`**.
- **Tablette s'éteint ou ne charge pas :** tester sur le socle d'une autre tablette ; si persiste -> **`euc-field-ops`**.
- **Scanner tablette boutique KO :** utiliser la touche `[Init scanner]`, puis rebooter la tablette ; si persiste -> **`euc-field-ops`**.
- **Paiement accepté sur TPE A920 mais note non clôturée sur la tablette :**
  - *Cas isolé/aléatoire* : clôturer la note en Code Non Cash (CNC) et ouvrir un ticket justificatif clôturé sans escalade.
  - *Cas fréquent/récurrent* : collecter des exemples de numéros de transaction et escalader à **`app-monetique-support`**.

## Checklist Chronologique N1 avant Escalade
1. **Qualifier le périmètre Wi-Fi (1 appareil vs tout le site)**: Demander immédiatement si une seule tablette est déconnectée ou si **toutes les tablettes du point de vente** perdent le Wi-Fi simultanément. Expected: Arbitrage net entre matériel isolé (`euc-field-ops`) et incident réseau zone (`ops-network` + SDC).
2. **Contrôler l'alimentation et la couverture locale**: Sur incident isolé, faire tester un autre socle de charge ou déplacer la tablette dans une zone mieux couverte. Expected: Élimination rapide d'un socle HS ou d'une zone d'ombre locale.
3. **Appliquer la séquence d'appairage Bluetooth / Scanner**: Pour l'imprimante EPSON Bluetooth, éteindre les deux appareils puis rallumer l'imprimante en premier ; pour le scanner, appuyer sur `[Init scanner]` puis redémarrer. Expected: Rétablissement immédiat de la liaison périphérique ou confirmation de panne.
4. **Documenter le CI et les prérequis avant transfert**: Joindre Device ID, LBR/n° tablette, localisation précise et exemples de transactions si anomalie paiement ; notifier le SDC si multi-tablettes. Expected: Escalade complète vers `ops-network`, `euc-field-ops` ou `app-monetique-support`.

## Verified Read-Only PowerShell Checks
```powershell
# Inspect Wireless Interface Association and Signal Quality (Read-Only)
netsh wlan show interfaces
# Audit Local Machine Wi-Fi Certificates Expiration
Get-ChildItem -Path Cert:\LocalMachine\My | Select-Object Subject,Issuer,NotAfter,Thumbprint
# Check WLAN AutoConfig Windows Service
Get-Service -Name WlanSvc | Select-Object Name,Status,StartType
```
