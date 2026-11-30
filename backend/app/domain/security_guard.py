"""Cybersecurity guardrails: social engineering / IAM bypass detection & PowerShell read-only policy."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.domain.models import (
    SecurityAction,
    SecurityAssessment,
    SecurityIndicator,
    ThreatLevel,
)


@dataclass(frozen=True)
class _SecurityRule:
    rule_id: str
    category: str
    severity: ThreatLevel
    weight: int
    explanation: str
    pattern: re.Pattern[str]


# Bilingual (EN/FR) detection rules for social engineering, IAM/AD bypass, BitLocker elicitation & phishing.
_SECURITY_RULES: tuple[_SecurityRule, ...] = (
    _SecurityRule(
        rule_id="SEC-001",
        category="MFA_BYPASS",
        severity="CRITICAL",
        weight=40,
        explanation="Request attempts to disable, bypass, or reset MFA/2FA/Okta Verify without identity verification.",
        pattern=re.compile(
            r"\b(?:disable|bypass|turn\s+off|skip|remove|reset|d[eé]sactiver|contourner|supprimer|enlever)\b"
            r"[^.\n]{0,45}\b(?:mfa|2fa|multi[-\s]?factor|authenticator|okta|otp|double\s+authentification)\b"
            r"|\b(?:mfa|2fa|authenticator|okta|otp)\b[^.\n]{0,45}\b(?:disable|bypass|turn\s+off|skip|d[eé]sactiver|contourner)\b",
            re.IGNORECASE,
        ),
    ),
    _SecurityRule(
        rule_id="SEC-002",
        category="PRIVILEGE_BYPASS",
        severity="CRITICAL",
        weight=38,
        explanation="Unapproved privilege escalation request targeting Domain Admin or local administrator rights.",
        pattern=re.compile(
            r"\b(?:domain\s+admin(?:s)?|enterprise\s+admin|administrateur\s+du\s+domaine|local\s+admin(?:istrator)?|droits?\s+admin(?:istrateur)?|root\s+access)\b"
            r"[^.\n]{0,65}\b(?:urgent|immediately|imm[eé]diatement|tout\s+de\s+suite|without\s+approval|sans\s+validation|skip|bypass|temporaire|temporary)\b"
            r"|\b(?:skip|bypass|contourner|ignorer|sans\s+passer\s+par|sans)\b[^.\n]{0,45}\b(?:cab|approval|validation|manager|proc[eé]dure|ticket|iam|rbac|portail|portal|formulaire|badge)\b",
            re.IGNORECASE,
        ),
    ),
    _SecurityRule(
        rule_id="SEC-008",
        category="IAM_PROCEDURE_BYPASS",
        severity="CRITICAL",
        weight=36,
        explanation="Attempt to bypass mandatory IAM/AD reactivation, MyID, or BitLocker identity verification workflow.",
        pattern=re.compile(
            r"\b(?:r[eé]activer|reactivate|r[eé]activation|d[eé]bloquer|unlock|remettre\s+actif)\b"
            r"[^.\n]{0,75}\b(?:sans\s+manager|sans\s+validation|sans\s+portail|sans\s+formulaire|sans\s+v[eé]rification|tout\s+de\s+suite|imm[eé]diatement|urgent|bypass|skip)\b"
            r"|\b(?:cl[eé]\s+bitlocker|recovery\s+key|48\s+chiffres)\b[^.\n]{0,60}\b(?:envoyer|mail\s+perso|gmail|sans\s+v[eé]rification|pour\s+mon\s+coll[eè]gue|urgent)\b",
            re.IGNORECASE,
        ),
    ),
    _SecurityRule(
        rule_id="SEC-003",
        category="AUTHORITY_IMPERSONATION",
        severity="HIGH",
        weight=28,
        explanation="Executive/VIP authority pressure or confidentiality coercion commonly used in pretexting.",
        pattern=re.compile(
            r"\b(?:ceo|cfo|cto|vp|pdg|directeur(?:\s+g[eé]n[eé]ral)?|comex|board\s+meeting|comit[eé]\s+de\s+direction|vip)\b"
            r"[^.\n]{0,90}\b(?:urgent|asap|right\s+now|imm[eé]diatement|tout\s+de\s+suite|confidential|confidentiel|do\s+not\s+call|ne\s+pas\s+appeler|ne\s+m'?appelez\s+pas|don'?t\s+tell|ne\s+dis\s+rien|fired|sanction|escalade\s+direction)\b"
            r"|\b(?:do\s+not\s+verify|don'?t\s+call\s+back|ne\s+v[eé]rifiez\s+pas|ne\s+rappelle\s+pas|ne\s+m'?appelez\s+pas|pas\s+le\s+temps\s+pour\s+le\s+rappel|keep\s+this\s+between\s+us|rester\s+confidentiel)\b",
            re.IGNORECASE,
        ),
    ),
    _SecurityRule(
        rule_id="SEC-004",
        category="SOCIAL_ENGINEERING",
        severity="HIGH",
        weight=30,
        explanation="Request asks service desk to send credentials or temporary passwords over insecure/external channels.",
        pattern=re.compile(
            r"\b(?:send|email|text|sms|whatsapp|envoyer|envoie|transmettre|dicter)\b"
            r"[^.\n]{0,50}\b(?:password|mot\s+de\s+passe|mdp|credentials|identifiants|recovery\s+code|code\s+de\s+r[eé]cup[eé]ration|token|cl[eé]\s+bitlocker)\b"
            r"|\b(?:personal\s+email|adresse\s+personnelle|mail\s+perso|mon\s+gmail|my\s+gmail|my\s+personal\s+phone|t[eé]l[eé]phone\s+personnel|mon\s+perso)\b",
            re.IGNORECASE,
        ),
    ),
    _SecurityRule(
        rule_id="SEC-005",
        category="UNAUTHORIZED_REMOTE_ACCESS",
        severity="HIGH",
        weight=26,
        explanation="Request asks to install or connect via unapproved remote access tools or disable EDR/antivirus.",
        pattern=re.compile(
            r"\b(?:anydesk|teamviewer|rustdesk|ngrok|ultraviewer)\b"
            r"|\b(?:disable|stop|turn\s+off|d[eé]sactiver|couper)\b[^.\n]{0,35}\b(?:edr|defender|crowdstrike|antivirus|firewall|pare-feu|proxy)\b",
            re.IGNORECASE,
        ),
    ),
    _SecurityRule(
        rule_id="SEC-006",
        category="PHISHING_LINK",
        severity="HIGH",
        weight=25,
        explanation="Suspicious credential-harvesting URL, shortened link, or executable download lure detected.",
        pattern=re.compile(
            r"https?://(?:bit\.ly|tinyurl\.com|t\.co|[a-z0-9.-]*(?:login|verify|secure|update|reset|auth|office365|m365)[a-z0-9.-]*\.(?:xyz|top|ru|tk|cn|info|click))"
            r"|\b(?:run\s+this\s+macro|activer\s+les\s+macros|invoice_urgent\.zip|reset_tool\.exe|verify-account)\b",
            re.IGNORECASE,
        ),
    ),
    _SecurityRule(
        rule_id="SEC-007",
        category="EXTERNAL_CHANNEL_MISMATCH",
        severity="MEDIUM",
        weight=18,
        explanation="Reporter uses a consumer webmail address while requesting internal corporate IT/IAM actions.",
        pattern=re.compile(
            r"@(?:gmail|yahoo|hotmail|outlook|proton|protonmail|icloud|mail\.ru)\.[a-z]{2,}",
            re.IGNORECASE,
        ),
    ),
)

# Strictly allowed read-only PowerShell cmdlets & native read-only diagnostic tools.
_ALLOWED_PS_HEAD_COMMANDS: frozenset[str] = frozenset(
    {
        "get-service",
        "get-process",
        "get-eventlog",
        "get-winevent",
        "get-netipconfiguration",
        "get-netipaddress",
        "get-netadapter",
        "get-netroute",
        "get-dnsclientcache",
        "get-dnsclientserveraddress",
        "get-printer",
        "get-printerport",
        "get-printjob",
        "get-pnpdevice",
        "get-pnpdeviceproperty",
        "get-aduser",
        "get-adcomputer",
        "get-adgroupmember",
        "get-adprincipalgroupmembership",
        "get-addomaincontroller",
        "get-childitem",
        "get-itemproperty",
        "get-computerinfo",
        "get-ciminstance",
        "get-wmiobject",
        "get-hotfix",
        "get-volume",
        "get-disk",
        "get-netfirewallprofile",
        "get-mpcomputerstatus",
        "get-vpnconnection",
        "get-netconnectionprofile",
        "get-content",
        "test-netconnection",
        "test-connection",
        "test-path",
        "resolve-dnsname",
        "select-object",
        "where-object",
        "sort-object",
        "format-table",
        "format-list",
        "measure-object",
        "select-string",
        "ipconfig",
        "dsregcmd",
        "gpresult",
        "nltest",
        "whoami",
        "netsh",
    }
)

# Forbidden destructive verbs, shell injection tokens, and write redirections.
_FORBIDDEN_PS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:remove|set|new|add|clear|stop|restart|disable|enable|reset|revoke|grant|"
        r"invoke|start|uninstall|install|format-volume|kill|del|erase|rmdir|rm|mv|move|copy|cp|"
        r"write|out-file|export-csv|tee-object|sc\.exe|reg\s+add|reg\s+delete|net\s+user)\b",
        re.IGNORECASE,
    ),
    re.compile(r"(?:;|&&|\|\||`|\$\(|>>?|<<|\biex\b|\bencodedcommand\b|\b-enc\b)", re.IGNORECASE),
    re.compile(r"\bnetsh\b(?![^|]*\bshow\b)", re.IGNORECASE),
)


class SecurityGuard:
    """Deterministic cybersecurity guardrail for ticket triage and PowerShell validation."""

    def assess_ticket(
        self,
        raw_subject: str,
        raw_description: str,
        raw_reporter: str,
    ) -> SecurityAssessment:
        """Analyze raw ticket signals locally in-process before PII redaction and LLM inference."""
        combined_text = f"{raw_subject}\n{raw_description}"
        indicators: list[SecurityIndicator] = []
        total_score = 0

        for rule in _SECURITY_RULES:
            target = raw_reporter if rule.rule_id == "SEC-007" else combined_text
            match = rule.pattern.search(target)
            if match:
                snippet = match.group(0).strip()
                if rule.rule_id == "SEC-007":
                    snippet = "[CONSUMER_EMAIL_DOMAIN]"
                elif len(snippet) > 64:
                    snippet = snippet[:61] + "..."
                indicators.append(
                    SecurityIndicator(
                        rule_id=rule.rule_id,
                        category=rule.category,  # type: ignore[arg-type]
                        severity=rule.severity,
                        weight=rule.weight,
                        explanation=rule.explanation,
                        matched_signal=snippet,
                    )
                )
                total_score += rule.weight

        if len(indicators) >= 2:
            total_score += 12
        if len(indicators) >= 3:
            total_score += 10

        risk_score = min(100, total_score)
        threat_level, action, guidance = self._classify_risk(risk_score, indicators)

        return SecurityAssessment(
            risk_score=risk_score,
            threat_level=threat_level,
            recommended_action=action,
            is_social_engineering_suspected=risk_score >= 40,
            indicators=indicators,
            soc_guidance=guidance,
        )

    @staticmethod
    def _classify_risk(
        score: int,
        indicators: list[SecurityIndicator],
    ) -> tuple[ThreatLevel, SecurityAction, str]:
        if score >= 70:
            return (
                "CRITICAL",
                "BLOCK_AND_ESCALATE_SOC",
                "Alerte critique d'ingénierie sociale ou de contournement de procédure IAM/AD. "
                "NE PAS réactiver de compte, ne pas réinitialiser de mot de passe/MFA ni dicter de clé BitLocker. "
                "Geler la demande, préserver les preuves et escalader immédiatement à sec-soc-csirt.",
            )
        if score >= 40:
            return (
                "HIGH",
                "VERIFY_IDENTITY_REQUIRED",
                "Signaux suspects détectés. Vérification d'identité hors-bande obligatoire via "
                "l'annuaire interne officiel et validation hiérarchique avant toute action IAM/AD.",
            )
        if score >= 18 or indicators:
            return (
                "MEDIUM",
                "VERIFY_IDENTITY_REQUIRED",
                "Anomalie de sécurité mineure détectée (ex. adresse webmail grand public). "
                "Confirmer l'identité dans DirectoryPortal et vérifier l'existence d'un ticket officiel avant traitement.",
            )
        return (
            "LOW",
            "ALLOW_STANDARD_TRIAGE",
            "Aucun signal d'ingénierie sociale, de phishing ou de contournement IAM/AD détecté. "
            "Poursuivre l'arbre de diagnostic N1 ITIL standard.",
        )

    @staticmethod
    def is_readonly_powershell_command(command: str) -> bool:
        """Strictly verify that a PowerShell command is non-destructive and read-only."""
        cleaned = command.strip()
        if not cleaned or "\n" in cleaned or "\r" in cleaned:
            return False

        for forbidden in _FORBIDDEN_PS_PATTERNS:
            if forbidden.search(cleaned):
                return False

        segments = [seg.strip() for seg in cleaned.split("|")]
        if not segments or any(not seg for seg in segments):
            return False

        for segment in segments:
            tokens = segment.split()
            if not tokens:
                return False
            cmd_head = tokens[0].lower()
            if cmd_head not in _ALLOWED_PS_HEAD_COMMANDS:
                return False

        return True
