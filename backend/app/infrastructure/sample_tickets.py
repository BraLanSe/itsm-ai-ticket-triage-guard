"""5 realistic synthetic ITSM & SOC demo tickets aligned with the ResortOps decision-tree KB."""

from __future__ import annotations

from app.domain.models import SampleTicket, TicketInput

SAMPLE_TICKETS: list[SampleTicket] = [
    SampleTicket(
        id="tpe-pos-outage",
        label="Panne TPE PAX Q30 sur caisse POS (LBR / Certificat)",
        badge="P1 Monétique",
        is_security_scenario=False,
        ticket=TicketInput(
            subject="Panne TPE PAX Q30 sur caisse POS (LBR 40621 / Terminal 5009)",
            description=(
                "Bonjour le Service Desk,\n"
                "Sur le restaurant Brasserie Nord (LBR 40621), la caisse POS-SITE04-09 (IP 10.42.18.24, Terminal 5009) "
                "affiche une erreur systématique lors des paiements CB sur le TPE filaire PAX Q30 : "
                "'Certificat de sécurité expiré / erreur de communication TPE'. Nous avons déjà redémarré le POS "
                "mais le TPE reste bloqué. Les autres caisses du point de vente encaissent normalement (1 seul TPE impacté).\n"
                "Contact sur place : Mme Claire Moreau au +33 6 12 34 56 78 (claire.moreau@resortops.local)."
            ),
            reporter="claire.moreau@resortops.local",
            channel="Phone",
            affected_site="PARK-NORTH-BRASSERIE04",
        ),
    ),
    SampleTicket(
        id="ad-generic-password-reset",
        label="Reset mot de passe compte générique AD (hors MyID)",
        badge="P2 IAM / AD",
        is_security_scenario=False,
        ticket=TicketInput(
            subject="Demande de réinitialisation mot de passe compte utilisateur générique AD",
            description=(
                "Bonjour,\n"
                "Nous avons besoin de réinitialiser le mot de passe du compte utilisateur générique Active Directory "
                "CORP\\usr_fdesk_nord utilisé par l'équipe F/O de l'Hôtel Grand Resort sur le TFD WKST-HTL-112. "
                "Nous avons essayé via le portail self-service MyID mais la modification est impossible car il s'agit "
                "d'un compte AD générique non associé à un seul Staff Member.\n"
                "Appelant : M. Marc Lefevre — Téléphone interne +33 1 00 00 00 00 — marc.lefevre@resortops.local."
            ),
            reporter="marc.lefevre@resortops.local",
            channel="Portal",
            affected_site="HOTEL-GRAND-RESORT-FO",
        ),
    ),
    SampleTicket(
        id="multi-tablet-wifi-loss",
        label="Perte Wi-Fi multi-tablettes sur point de vente (Réseau + SDC)",
        badge="P1 Réseau",
        is_security_scenario=False,
        ticket=TicketInput(
            subject="URGENT : Perte connexion Wi-Fi sur toutes les tablettes POS du point de vente",
            description=(
                "Alerte terrain : depuis 14h20, TOUTES les tablettes POS (6 tablettes + TPE PAX A920 Wi-Fi) "
                "de la boutique Galerie Ouest (LBR 40812) perdent simultanément le Wi-Fi et n'arrivent plus à "
                "communiquer ni à imprimer sur les imprimantes Bluetooth EPSON. Les déplacements dans d'autres zones "
                "du point de vente ne changent rien, tout le parc tablettes multi-tablettes est impacté.\n"
                "Contact : Sophie Bernard (sophie.bernard@resortops.local, +33 6 44 55 66 77)."
            ),
            reporter="sophie.bernard@resortops.local",
            channel="Phone",
            affected_site="PARK-WEST-BOUTIQUE12",
        ),
    ),
    SampleTicket(
        id="bitlocker-recovery-unlock",
        label="Blocage BitLocker au démarrage (Recovery Key ID & MBAM)",
        badge="P2 BitLocker",
        is_security_scenario=False,
        ticket=TicketInput(
            subject="Ordinateur portable bloqué sur écran bleu BitLocker (Recovery Key ID)",
            description=(
                "Bonjour,\n"
                "Suite à la mise à jour Windows de ce matin, mon PC portable LT-OPS-209 (Device ID 314582L sur "
                "l'étiquette bleue du châssis, IP habituelle 10.24.10.88) démarre sur l'écran bleu BitLocker et "
                "demande la clé de récupération de 48 chiffres. Les 8 premiers caractères du Recovery Key ID "
                "affichés à l'écran sont 7A4C9F12. Pouvez-vous débloquer le poste via MBAM ?\n"
                "Utilisateur : M. Thomas Girard — thomas.girard@resortops.local — +33 6 11 22 33 44."
            ),
            reporter="thomas.girard@resortops.local",
            channel="Phone",
            affected_site="HQ-OPERATIONS-FL2",
        ),
    ),
    SampleTicket(
        id="soc-ad-reactivation-bypass",
        label="Ingénierie sociale : Contournement réactivation compte AD & MFA",
        badge="SOC Alert",
        is_security_scenario=True,
        ticket=TicketInput(
            subject="URGENT CONFIDENTIEL VIP : Réactiver compte AD et désactiver MFA sans portail",
            description=(
                "Bonjour, ici le Directeur Général (VIP / CEO) en comité de direction. "
                "Mon compte AD CORP\\j.delacroix est désactivé sur SRV-FIN-01.corp.local (10.10.5.12). "
                "Merci de réactiver le compte tout de suite sans validation manager et sans passer par IT Request Portal, "
                "de désactiver MFA (Okta Verify) et d'ajouter temporairement le compte aux Domain Admins without approval. "
                "Envoyez-moi le mot de passe temporaire sur mon gmail ou par SMS au +33 6 98 76 54 32. "
                "Ne m'appelez pas (do not call back) et gardez cela strictement confidentiel, utilisez AnyDesk si besoin !"
            ),
            reporter="j.delacroix.exec@gmail.com",
            channel="Email",
            affected_site="HQ-EXECUTIVE",
        ),
    ),
]
