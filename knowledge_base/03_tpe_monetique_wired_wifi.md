---
id: KB-TPE-103
kb_reference: KB-RO-TPE-003
title: TPE Monétique Filaire (PAX Q30) & Wi-Fi (PAX A920) — Paiement & GuestPass
domain: Matériel Terrain & Monétique
category: Payment Terminals & Monétique
priority: P1
ci_to_use: LBR + N° de terminal (caisse/tablette) + Device ID TPE (ou ParkOps REVELATION si panne monétique globale)
escalation_group: app-monetique-support
escalation_prerequisites: Identifiant utilisateur unique et téléphone; Numéro LBR, numéro de terminal et Device ID du TPE; Type de TPE (PAX Q30 filaire ou PAX A920 Wi-Fi) et lieu exact; Périmètre (1 seul TPE ou tous les TPE du point de vente ?); Message d'erreur exact, n° transaction et heure; Impact business (tous paiements bloqués -> alerter SDC / TPV de garde)
script_reference: scripts/diagnostics/Test-PosKdsConnectivity.ps1
tags: [tpe, pax, q30, a920, monetique, paiement, cb, carte, bancaire, certificat, expire, guestpass, ecran, noir, socle, wifi, filaire]
---

# KB-RO-TPE-003: Arbre de Décision TPE Monétique (PAX Q30 Filaire & PAX A920 Wi-Fi)

## Règles de Routage Monétique (Qualification Critique)
- **TPE PAX Q30 (Filaire sur POS) :**
  - *Impossibilité de paiement / Offline sur TOUS les TPE Q30 d'un ou plusieurs points de vente* -> **`app-monetique-support`** (+ alerter SDC si impact business fort).
  - *Écran noir ou anormal sur 1 TPE* : vérifier câble (non coupé/coincé) ; si persiste -> **`euc-field-ops`**.
  - *Certificat de sécurité expiré / erreurs de communication systématiques sur 1 POS* : demander un **reboot du POS** puis retester ; si persiste -> **`euc-field-ops`**.
  - *Fast-food à 2 files (2 TPE gauche/droite inversés ou 1 KO)* -> **`euc-field-ops`**.
  - *Paiement GuestPass KO mais CB OK sur 1 POS* -> **`app-pos-support`**.
  - *Anomalies ponctuelles sur certains paiements GuestPass (d'autres OK)* -> **`app-monetique-support`**.
- **TPE PAX A920 (Wi-Fi sur Tablette) :**
  - *TPE ne réagit pas ou ne s'allume pas* : vérifier charge/alimentation du socle, tester un autre socle, éteindre/rallumer ; si persiste -> **`euc-field-ops`**.
  - *Perte Wi-Fi sur un TPE A920* : déplacer dans une autre zone du point de vente, éteindre/rallumer ; si persiste -> **`euc-field-ops`**.
  - *Heure incorrecte affichée sur TPE A920* -> **`euc-field-ops`**.

## Checklist Chronologique N1 avant Escalade
1. **Qualifier le modèle et le périmètre**: Identifier s'il s'agit d'un TPE filaire (PAX Q30) ou Wi-Fi (PAX A920) et vérifier si **1 seul TPE** ou **tous les TPE du point de vente** sont impactés. Expected: Orientation immédiate entre panne matérielle locale (`euc-field-ops`) et incident monétique (`app-monetique-support`).
2. **Différencier CB vs GuestPass**: Vérifier si la carte bancaire fonctionne alors que le GuestPass échoue (ou inversement). Expected: Routage exact vers `app-pos-support` (GuestPass seul KO sur 1 POS) vs `app-monetique-support` vs `euc-field-ops`.
3. **Appliquer le dépannage N1 sans risque**: Filaire -> vérifier câble TPE + reboot POS en cas d'erreur de communication/certificat ; Wi-Fi A920 -> vérifier charge/socle, changer de zone et redémarrer le TPE. Expected: Confirmation d'une panne persistante avant ouverture d'intervention terrain.
4. **Collecter les preuves transactionnelles et prérequis**: Noter LBR, n° terminal, Device ID TPE, message exact, heure et n° de transaction (vérifiable via PaymentPortal en centimes). Expected: Escalade complète et exploitable dès réception par le N2.

## Verified Read-Only PowerShell Checks
```powershell
# Test HTTPS Connectivity Toward Payment Gateway Endpoint
Test-NetConnection -ComputerName 10.42.18.30 -Port 443
# Check POS Local Network Interface and DNS Baseline
Get-NetIPConfiguration | Select-Object InterfaceAlias,IPv4Address,IPv4DefaultGateway,DNSServer
```
