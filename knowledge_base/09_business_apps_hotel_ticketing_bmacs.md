---
id: KB-APP-301
kb_reference: KB-RO-APP-009
title: Applications Métiers — PMS OPERA Cloud, GuestPass (F/O & R/C), Ticketing NOD & VIP/ITOC
domain: Applications métiers
category: Core Business Applications (Hotel PMS, Fulfillment & Ticketing)
priority: P2
ci_to_use: PMS -> ParkOps Opera | GuestPass -> ParkOps Fulfillment | Ticketing matériel -> N° de NOD (ex. NOD2131) | Incident Majeur -> CI du service impacté
escalation_group: app-hotel-systems
escalation_prerequisites: Identifiant utilisateur unique et téléphone; Nom de l'hôtel / parc / localisation et Device ID ou N° NOD; Navigateur vérifié (Google Chrome obligatoire pour PMS et GuestPass); Périmètre (1 poste ou tous les postes ? Heures ouvrées ou hors heures ?); N° de lot et n° imprimante (1-6) si production de masse GuestPass; Message d'erreur exact et capture d'écran
script_reference: scripts/diagnostics/Get-NetworkPrinterHealth.ps1
tags: [opera, pms, hotel, guestpass, b-macs, f/o, r/c, tfd, cisa, encodeur, ticketing, nod, portillon, tourniquet, vip, itoc, majeur, batch]
---

# KB-RO-APP-009: Arbres de Décision Applications Métiers (PMS, GuestPass, Ticketing, VIP & ITOC)

## Règles Prioritaires & Arbres Métiers
- **Règle Prioritaire VIP :** Tout appelant portant la mention **VIP** prévaut sur TOUTES les autres règles de routage : résoudre au 1er appel si possible (ex. MyID), sinon escalader immédiatement à **`euc-vip-support`** (nom, téléphone, description).
- **Gestion des Incidents Majeurs (IM / ITOC 24/7) :** Alerte Datacenter ou impact multi-utilisateurs critique -> contacter **ITOC** (`ops-datacenter-itoc`, `+33 1 00 00 00 00`, `itoc@resortops.local`) et les coordinateurs SDC.
- **PMS OPERA Cloud (Hôtels / TFD — Google Chrome obligatoire, login MyID) :**
  - *Freeze ou erreur chargement hors Chrome* : faire basculer sous Chrome et clôturer.
  - *`Interface Credit Card KO` / `Paiement carte impossible` / `Interface not running` / `Interface CISA KO`* : sur 1 poste lancer le raccourci `LaunchPin` ; si KO ou sur **tous les postes** -> **`ops-datacenter-itoc`** (vérification interfaces DCT).
  - *`Application Access Denied` / `User does not have any roles granted` (avec login MyID)* -> **`euc-iam-security`**.
  - *Encodeur clé hôtel manquant / TPE manquant / PDF illisible* -> **`app-hotel-systems`**.
- **Production Cartes GuestPass (F/O unitaire vs R/C masse) :**
  - *Cartes sortent blanches / ruban* : faire changer cartes/ruban puis réessayer ; si persiste -> **`app-fulfillment-spid`** (ou `euc-field-ops` pour panne matérielle imprimante).
  - *Production en masse figée (bandeau orange/rouge)* : aucune action utilisateur, escalade directe **`app-fulfillment-spid`** (heures ouvrées) ou **`ops-datacenter-itoc`** en **P3** (lun-ven 18h-9h, week-ends et jours fériés).
  - *Production Suspendue* : reboot imprimante -> STOP -> fermer fenêtre -> relancer module ASM -> reboot PC pilote.
- **Ticketing / Portillons Parc (1 incident par appareil, CI = `N° de NOD`) :**
  - *1 caisse ou tourniquet matériel* : redémarrer la caisse ; si persiste ou tourniquet -> **`euc-onsite-support`** (CI : `NODxxxx`).
  - *Problème général tous tourniquets* : alerter coordinateur -> **`app-ticketing-n2`** (heures ouvrées) ou **`ops-datacenter-itoc`** (week-end/fériés/après 17h).

## Checklist Chronologique N1 avant Escalade
1. **Vérifier les règles prioritaires (VIP & Incident Majeur)**: Contrôler immédiatement si l'appelant est VIP (`euc-vip-support`) ou si la panne touche tous les postes / interfaces (`ops-datacenter-itoc` + SDC). Expected: Escalade prioritaire déclenchée sans délai si critique.
2. **Valider les prérequis techniques applicatifs**: Pour PMS OPERA et GuestPass -> vérifier **Google Chrome** obligatoire et connexion CorpNet/VPN ; pour Ticketing -> relever le **N° de NOD** ; pour masse production -> vérifier la plage horaire (heures ouvrées vs hors heures). Expected: Contournement navigateur ou routage horaire exact appliqué.
3. **Exécuter le contournement N1 documenté**: Chrome gelé -> vider cache ; `LaunchPin` sur 1 poste PMS ; changement ruban/cartes sur imprimante unitaire ; redémarrage station caisse Ticketing. Expected: Résolution immédiate si erreur locale bénigne.
4. **Collecter le script complet avant transfert**: Joindre hôtel/parc, Device ID ou N° NOD, navigateur, n° de lot + n° imprimante (si batch), message d'erreur exact et capture d'écran. Expected: Zéro aller-retour avec le N2 métier ou l'ITOC.

## Verified Read-Only PowerShell Checks
```powershell
# Check Local Print Spooler Service for Ticket/Card Printers
Get-Service -Name Spooler | Select-Object Name,Status,StartType
# List Configured Local and Network Printers
Get-Printer | Select-Object Name,PrinterStatus,PortName,DriverName
# Verify HTTPS Connectivity to Corporate Application Portal
Test-NetConnection -ComputerName 10.42.18.30 -Port 443
```
