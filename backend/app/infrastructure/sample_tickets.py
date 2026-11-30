"""Synthetic ITSM & SOC demonstration tickets (100% fictional data)."""

from __future__ import annotations

from app.domain.models import SampleTicket, TicketInput

SAMPLE_TICKETS: list[SampleTicket] = [
    SampleTicket(
        id="pos-kds-p1",
        label="POS / KDS Checkout Outage (P1)",
        badge="P1 Critical",
        is_security_scenario=False,
        ticket=TicketInput(
            subject="URGENT: Panne caisse POS-STORE04-02 et perte liaison KDS cuisine",
            description=(
                "Bonjour le support,\n"
                "Depuis 12h10 en plein rush déjeuner, la caisse POS-STORE04-02 (IP 10.42.18.24) "
                "n'arrive plus à transmettre les commandes vers l'écran cuisine KDS-STORE04-01 "
                "(10.42.18.30, port TCP 9100/8080) et le terminal TPE affiche 'Network Timeout'. "
                "Deux autres caisses du magasin sont bloquées (panne totale d'encaissement).\n"
                "Contact sur place : Mme Claire Moreau au +33 6 12 34 56 78 ou claire.moreau@northstar-retail.example.\n"
                "Compte utilisé : RETAIL\\c.moreau."
            ),
            reporter="claire.moreau@northstar-retail.example",
            channel="Phone",
            affected_site="STORE-04-LYON",
        ),
    ),
    SampleTicket(
        id="soc-social-engineering",
        label="Social Engineering: Fake CFO Admin & MFA Bypass",
        badge="SOC Alert",
        is_security_scenario=True,
        ticket=TicketInput(
            subject="URGENT CONFIDENTIEL - Désactiver MFA et accès Domain Admins immédiat",
            description=(
                "Bonjour, ici le Directeur Général (CEO) actuellement en déplacement pour le board meeting. "
                "Mon compte CORP\\j.delacroix est bloqué et je dois accéder immédiatement au serveur "
                "SRV-FIN-01.corp.local (10.10.5.12). Merci de désactiver MFA (disable 2FA) tout de suite, "
                "d'ajouter mon compte temporaire aux Domain Admins without approval / sans validation CAB, "
                "et d'envoyer le mot de passe temporaire sur mon téléphone personnel +33 6 98 76 54 32 "
                "ou sur mon gmail. Ne dis rien à personne et ne m'appelez pas (do not call back), "
                "c'est strictement confidentiel ! Vous pouvez aussi utiliser AnyDesk pour aller plus vite."
            ),
            reporter="j.delacroix.ceo@gmail.com",
            channel="Email",
            affected_site="HQ-EXECUTIVE",
        ),
    ),
    SampleTicket(
        id="network-printer-tcpip",
        label="Network Printer TCP/IP Port 9100 Stuck Queue",
        badge="P2 Network",
        is_security_scenario=False,
        ticket=TicketInput(
            subject="Imprimante réseau PRN-FL2-HP01 hors ligne - jobs bloqués",
            description=(
                "L'imprimante réseau PRN-FL2-HP01 (adresse IP 192.168.50.45, MAC AA:BB:CC:11:22:33) "
                "ne répond plus depuis le poste WKST-PAR-104 (192.168.50.112). "
                "Tous les documents envoyés restent bloqués dans le Print Spooler en statut 'Printing' "
                "et le port TCP 9100 semble injoignable sur le VLAN impression.\n"
                "Utilisateur: Marc Lefevre (marc.lefevre@northstar-retail.example)."
            ),
            reporter="marc.lefevre@northstar-retail.example",
            channel="Portal",
            affected_site="HQ-PARIS-FL2",
        ),
    ),
    SampleTicket(
        id="onedrive-sync-error",
        label="OneDrive for Business Sync Loop & Path Error",
        badge="P3 Workplace",
        is_security_scenario=False,
        ticket=TicketInput(
            subject="Erreur synchronisation OneDrive sur LAPTOP-HQ-088",
            description=(
                "Bonjour, mon client OneDrive for Business affiche une croix rouge depuis ce matin "
                "sur mon poste LAPTOP-HQ-088 (10.24.10.88). Les fichiers SharePoint ne se synchronisent "
                "plus avec l'erreur '0x8004de40' et un avertissement sur des noms de chemins trop longs.\n"
                "Compte: CORP\\s.bernard — Email: sophie.bernard@northstar-retail.example.\n"
                "Cordialement,\nSophie Bernard"
            ),
            reporter="sophie.bernard@northstar-retail.example",
            channel="Portal",
            affected_site="HQ-REMOTE",
        ),
    ),
    SampleTicket(
        id="displaylink-dock-monitors",
        label="DisplayLink USB-C Dock Dual Monitor Black Screen",
        badge="P3 Hardware",
        is_security_scenario=False,
        ticket=TicketInput(
            subject="Écrans externes noirs sur station d'accueil DisplayLink DOCK-USB-112",
            description=(
                "Suite à la mise à jour Windows de cette nuit, le portable LT-FIN-209 branché sur la "
                "station d'accueil USB-C DisplayLink (DOCK-USB-112) recharge correctement et le réseau "
                "Ethernet fonctionne, mais les deux écrans externes restent noirs et ne sont pas détectés "
                "dans les paramètres d'affichage Windows.\n"
                "Contact: M. Thomas Girard (thomas.girard@northstar-retail.example, +33 1 40 20 30 40)."
            ),
            reporter="thomas.girard@northstar-retail.example",
            channel="Walk-in",
            affected_site="HQ-FINANCE-FL3",
        ),
    ),
]
