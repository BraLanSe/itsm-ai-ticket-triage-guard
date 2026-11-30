---
id: KB-WIFI-007
title: Enterprise Wi-Fi 802.1X EAP-TLS Machine Certificate Failures
category: Network & Wireless Infrastructure
priority: P2
escalation_group: Network Operations L2 (Wireless & PKI)
script_reference: scripts/diagnostics/Get-WorkstationNetworkAudit.ps1
tags: [wifi, wireless, 802.1x, eap-tls, certificate, certificat, radius, network, wlan]
---

# KB-WIFI-007: Enterprise Wi-Fi 802.1X Authentication Failures

## Scope & Business Impact
Diagnoses endpoints unable to associate with the corporate 802.1X WPA3-Enterprise SSID due to expired machine PKI certificates, WLAN AutoConfig issues, or RADIUS authentication rejections.

## L1 / On-Field Diagnostic Checklist
1. **Inspect Active Wireless Interface & Association State**: Check current SSID, radio signal strength, and authentication state via read-only `netsh wlan show interfaces`. Expected: Adapter radio ON and exact association failure reason captured.
2. **Audit Local Machine Certificate Store Expiry**: List computer certificates in `Cert:\LocalMachine\My` to identify expired or missing enterprise machine authentication certificates. Expected: Valid non-expired corporate PKI client authentication certificate present.
3. **Verify WLAN AutoConfig Service**: Confirm `WlanSvc` is running and inspect recent `WLAN-AutoConfig` operational events. Expected: `WlanSvc` running and EAP error reason code logged.
4. **Escalate Expired PKI Certs**: If machine certificate is expired and auto-enrollment failed, advise temporary wired Ethernet connection on corporate LAN and escalate to PKI/Wireless L2. Expected: Clean handoff with certificate thumbprint and expiry date.

## Verified Read-Only PowerShell Checks
```powershell
# Show Current Wireless Interface State (Read-Only)
netsh wlan show interfaces
# Inspect Machine Store Certificates and Expiration Dates
Get-ChildItem -Path Cert:\LocalMachine\My | Select-Object Subject,Issuer,NotAfter,Thumbprint
# Check WLAN AutoConfig Service Status
Get-Service -Name WlanSvc | Select-Object Name,Status,StartType
```
