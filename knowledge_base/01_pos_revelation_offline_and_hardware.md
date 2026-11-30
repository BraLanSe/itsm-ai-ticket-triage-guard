---
id: KB-POS-101
kb_reference: KB-RO-POS-001
title: Revelation POS — Offline, Panne Matérielle, MSR, Impression & Touches
domain: Matériel Terrain & Monétique
category: Retail POS & Store Systems
priority: P1
ci_to_use: Matériel -> LBR + N° de caisse + élément impacté (ex. 40601-4024-2, ou 000000-POS si introuvable) | Logiciel -> ParkOps REVELATION
escalation_group: app-pos-support
escalation_prerequisites: Identifiant utilisateur et n° de téléphone; Numéro LBR et numéro de terminal (caisse); Device ID du périphérique impacté; Localisation exacte (restaurant, boutique, bar + nom); Périmètre (1 seul terminal ou plusieurs ? Filaire ou Wi-Fi ?); Message d'erreur exact et impact business
script_reference: scripts/diagnostics/Test-PosKdsConnectivity.ps1
tags: [pos, revelation, offline, caisse, lbr, tpv, msr, badge, tiroir, scanner, imprimante, coupon, cnc, deposit, touche, 0.00]
---

# KB-RO-POS-001: Arbre de Décision Revelation POS (Offline, Matériel & Logiciel)

## Règles de Qualification & Routage (1 incident par appareil)
- **Error Code `Offline` — Qualification obligatoire :**
  - *1 seul POS filaire* : vérifier le câble réseau puis écran Fonctions -> `[Go Online]` (le carré passe du rouge au vert). Si toujours KO -> `euc-field-ops`.
  - *1 seul POS Wi-Fi ou tous les POS/tablettes Wi-Fi d'un point de vente* : `euc-field-ops` (levée de doute sur site) + prévenir `ops-datacenter-itoc`.
  - *Plusieurs POS filaires d'une même zone ou réseau bureaux également impacté* : `ops-network` + contacter `ops-datacenter-itoc`.
  - *Tous les POS de zones différentes mais bureaux OK* : `app-pos-support` + alerter les coordinateurs SDC (Incident Majeur).
- **Panne matérielle POS** (alimentation, affichage, blocage, écran client Guest Display noir, scanner, tiroir, imprimante tickets EPSON) : vérifier alimentation/papier/reboot, puis `euc-field-ops`.
- **Lecteur de badge (MSR) / `Badge Lu Inconnu` :** tester un autre badge Staff Member ; si un seul badge KO -> clock-out et réassignation (ou renouvellement badge) ; si tous KO sur le POS -> reboot puis `euc-field-ops`.
- **Imprimante cuisine / préparation / Click & Collect :** vérifier papier, On/Off, prise réseau puis test Ping via `AssetLookup` (`non pingable` -> `euc-field-ops` ; `pingable` ou toutes les imprimantes cuisine KO -> `app-pos-support`).
- **Touches à `0.00 €` / mauvais écran :** écran Fonctions -> `[Reload scripts]` puis `[Relance config]` (`fonction/remise` -> `app-pos-support` ; `article/promo PWP` -> email `sco-support@resortops.local`).

## Checklist Chronologique N1 avant Escalade
1. **Qualifier le périmètre et la connectivité**: Demander si 1 seul POS ou plusieurs terminaux du point de vente sont impactés, et préciser si l'appareil est filaire ou Wi-Fi. Expected: Distinction claire entre panne isolée, réseau de zone ou incident général POS.
2. **Collecter le CI exact (LBR + N° caisse)**: Relever le code LBR et le numéro de terminal sur l'écran POS (ou via AssetLookup ; sinon `000000-POS`). Expected: Configuration Item CMDB exact prêt pour le ticket.
3. **Exécuter le contournement N1 adapté**: POS Offline filaire -> vérifier câble + `[Go Online]` ; blocage/lenteur/écran client noir -> reboot POS ; imprimante -> vérifier papier thermique + `[Stop Start Print]` ; touche 0.00 € -> `[Reload scripts]` puis `[Relance config]`. Expected: Restauration rapide ou confirmation d'anomalie persistante.
4. **Valider les prérequis d'escalade et l'impact business**: Rassembler LBR, n° caisse, lieu exact, matériel précis et message d'erreur ; si tous les paiements/caisses sont bloqués, déclencher la coordination SDC / TPV de garde. Expected: Ticket complet transféré sans aller-retour au bon groupe cible.

## Verified Read-Only PowerShell Checks
```powershell
# Check POS NIC IPv4 Configuration and Default Gateway
Get-NetIPConfiguration | Select-Object InterfaceAlias,IPv4Address,IPv4DefaultGateway,DNSServer
# Test TCP Reachability Toward Store POS/KDS Controller
Test-NetConnection -ComputerName 10.42.18.30 -Port 8080
# Inspect Recent POS Application Event Logs
Get-WinEvent -LogName Application -MaxEvents 10 | Select-Object TimeCreated,Id,ProviderName,LevelDisplayName,Message
```
