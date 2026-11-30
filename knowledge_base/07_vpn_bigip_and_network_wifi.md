---
id: KB-NET-203
kb_reference: KB-RO-NET-007
title: VPN BIG-IP Edge Client & Wi-Fi Certificats (Parks / Hotels)
domain: IAM & Postes de travail
category: Network, Remote Access VPN & Enterprise Wi-Fi
priority: P2
ci_to_use: VPN 1 utilisateur -> Device ID du PC | Wi-Fi -> ParkOps WIFI-PARK ou WIFI-HOTEL (toujours en Production)
escalation_group: euc-servicedesk-n1
escalation_prerequisites: Identifiant utilisateur unique et téléphone; Device ID du poste ou localisation exacte (Wi-Fi); Périmètre (1 seul utilisateur ou plusieurs utilisateurs simultanés ?); Vérification accès Internet + serveur VPN sélectionné (Hub-EU / Hub-US); Version du client BIG-IP (logo F5 à jour) et résultat authentification MyID + MFA; Message d'erreur exact
script_reference: scripts/diagnostics/Get-WorkstationNetworkAudit.ps1
tags: [vpn, big-ip, bigip, edge, client, wifi, wi-fi, certificat, parks, hotel, reseau, filaire, ethernet, pilote, driver, teletravail]
---

# KB-RO-NET-007: Arbre de Décision VPN BIG-IP & Wi-Fi Entreprise (Certificats)

## Règles de Qualification & Routage
- **VPN BIG-IP Edge Client :**
  1. Vérifier que l'accès Internet fonctionne sans coupure.
  2. Vérifier le serveur sélectionné dans *Change Server* (`Hub-EU-01`, `Hub-US-East` ou `Hub-US-West`) et l'authentification **MyID + MFA**.
  3. **Version obsolète** (logo différent du logo F5) : réinstaller `BIGIPEdgeClient` via Software Center.
  4. **Box FAI avec IP partagée (CGNAT)** : transmettre la procédure de demande d'IPv4 dédiée auprès du FAI.
  5. **Pilote réseau en erreur** (échec sur plusieurs réseaux) : vérifier les adaptateurs réseau dans le Gestionnaire de périphériques.
  6. **Routage si persistant :** *1 seul utilisateur* -> **`euc-servicedesk-n1`** ; *plusieurs utilisateurs simultanés* -> **`ops-datacenter-itoc`**.
- **Wi-Fi Entreprise (`ParkOps WIFI-PARK` / `WIFI-HOTEL`, toujours en Production) :**
  - L'authentification par login/mot de passe est **désactivée** : **authentification par certificat machine uniquement**.
  - Tout matériel (y compris Wi-Fi POS / réactivation certificat) -> **`euc-field-ops`** pour levée de doute sur site ; si non résolu, `euc-field-ops` escalade à **`ops-datacenter-itoc`** pour intervention opérateur Wi-Fi.
- **Réseau filaire (Ethernet) :** vérifier le câble et le port mural, redémarrer le poste -> **`euc-field-ops`** (ou **`ops-network`** si confirmé par un technicien).

## Checklist Chronologique N1 avant Escalade
1. **Qualifier le périmètre (1 utilisateur vs multi-utilisateurs)**: Confirmer si le problème VPN/Wi-Fi est isolé à un poste ou affecte plusieurs collaborateurs simultanément. Expected: Arbitrage immédiat entre `euc-servicedesk-n1` / `euc-field-ops` et `ops-datacenter-itoc`.
2. **Contrôler les prérequis VPN ou certificats Wi-Fi**: Pour VPN -> tester Internet, vérifier serveur BIG-IP, logo F5 à jour et MFA Okta ; pour Wi-Fi -> rappeler que l'accès est par certificat uniquement et vérifier l'expiration du certificat machine. Expected: Élimination des erreurs de configuration utilisateur.
3. **Exécuter l'audit réseau en lecture seule**: Collecter l'état des interfaces IP/DNS, profils VPN et statut WLAN sans altérer les paramètres réseau. Expected: Preuve factuelle IP/DNS/certificat jointe au ticket.
4. **Escalader avec le CI Production et les prérequis complets**: Renseigner `Device ID` (VPN) ou `ParkOps WIFI-PARK / WIFI-HOTEL` en Production (Wi-Fi) et transférer vers le bon groupe. Expected: Prise en charge directe sans demande de complément.

## Verified Read-Only PowerShell Checks
```powershell
# Inspect Configured VPN Profiles and Status
Get-VpnConnection | Select-Object Name,ServerAddress,TunnelType,ConnectionStatus,SplitTunneling
# Inspect Active Network Adapters and DNS Servers
Get-DnsClientServerAddress -AddressFamily IPv4 | Select-Object InterfaceAlias,ServerAddresses
# Check Machine Wi-Fi Certificates Expiration (Read-Only)
Get-ChildItem -Path Cert:\LocalMachine\My | Select-Object Subject,Issuer,NotAfter,Thumbprint
```
