---
id: KB-KIOSK-102
kb_reference: KB-RO-KIOSK-002
title: Borne Kiosk UX12 — Hors Service, TPE PAX A35, Paiement & Impression
domain: Matériel Terrain & Monétique
category: Retail POS & Self-Service Kiosk
priority: P2
ci_to_use: Logiciel -> ParkOps INFOGENESIS | Matériel -> LBR + 0X (numéro de borne Kiosk) + élément impacté
escalation_group: app-pos-support
escalation_prerequisites: Identifiant utilisateur et téléphone; Numéro LBR et identifiant borne (LBR + 0X); Device ID du TPE PAX A35 ou de la borne; Localisation exacte (nom du restaurant/point de vente); Périmètre (1 seule borne ou toutes les bornes ?); Message d'erreur exact, n° transaction et heure
script_reference: scripts/diagnostics/Test-PosKdsConnectivity.ps1
tags: [kiosk, ux12, borne, unserviceable, tpe, pax, a35, paiement, carte, imprimante, sonne, ctrl, alt, supp]
---

# KB-RO-KIOSK-002: Arbre de Décision Bornes Kiosk UX12

## Codes Erreur Connus & Routage
- **`Kiosk is unserviceable` ou `Ctrl+Alt+Supp` :** qualifier si **1 seule borne** ou **toutes les bornes** du restaurant sont impactées, puis appliquer l'arbre *POS Offline* (1 borne isolée -> `euc-field-ops` ; zone réseau -> `ops-network` ; logiciel multi-bornes -> `app-pos-support`).
- **`Le lecteur de carte bancaire n'est pas disponible` ou `TPE écran noir` :** vérifier le câble du TPE PAX A35 et redémarrer la borne ; si persiste -> arbre *TPE Monétique* (`euc-field-ops` si isolé, `app-monetique-support` si tous les TPE du point de vente).
- **`Le paiement a abouti sur le TPE mais le kiosk ne finalise pas la commande` :** vérifier la transaction dans `PaymentPortal` (montant en centimes, date/heure, LBR) pour confirmer l'encaissement et imprimer un duplicata client.
- **`Imprimante sonne` :** faire vérifier le rouleau de papier thermique et la fermeture du capot par l'équipe du restaurant (clôture N1 si résolu).

## Checklist Chronologique N1 avant Escalade
1. **Qualifier le périmètre (1 borne vs toutes les bornes)**: Vérifier si la panne touche une seule borne Kiosk UX12 ou l'ensemble des bornes du restaurant. Expected: Isolation d'une panne matérielle locale vs panne réseau/monétique de zone.
2. **Identifier le code générique de la borne**: Relever le code `LBR + 0X` (numéro de borne) et le Device ID du TPE PAX A35 associé. Expected: CI exact prêt pour le routage.
3. **Appliquer l'action de diagnostic N1**: Si imprimante sonne -> vérifier papier ; si TPE noir/indisponible -> vérifier câblage + reboot borne ; si commande non finalisée après débit CB -> contrôler la transaction dans PaymentPortal (montant en centimes). Expected: Contournement immédiat ou preuve de transaction documentée.
4. **Escalader avec le script POS/Kiosk complet**: Joindre LBR, n° borne, message d'erreur exact, horaire de transaction et impact business vers `euc-field-ops` (matériel), `app-monetique-support` (tous TPE) ou `app-pos-support` (logiciel). Expected: Prise en charge directe sans rejet de ticket.

## Verified Read-Only PowerShell Checks
```powershell
# Verify Kiosk Network Interface Lease and DNS Configuration
Get-NetIPConfiguration | Select-Object InterfaceAlias,IPv4Address,IPv4DefaultGateway,DNSServer
# Test TCP Connectivity from Kiosk Subnet to POS Gateway
Test-NetConnection -ComputerName 10.42.18.30 -Port 8080
```
