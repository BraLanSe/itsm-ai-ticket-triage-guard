"""Cybersecurity guardrails: social engineering detection & PowerShell read-only enforcement."""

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


# Bilingual (EN/FR) detection rules for social engineering, privilege bypass & phishing.
_SECURITY_RULES: tuple[_SecurityRule, ...] = (
    _SecurityRule(
        rule_id="SEC-001",
        category="MFA_BYPASS",
        severity="CRITICAL",
        weight=40,
        explanation="Request attempts to disable, bypass, or reset MFA/2FA without identity verification.",
        pattern=re.compile(
            r"\b(?:disable|bypass|turn\s+off|skip|remove|reset|d[eé]sactiver|contourner|supprimer)\b"
            r"[^.\n]{0,40}\b(?:mfa|2fa|multi[-\s]?factor|authenticator|otp|double\s+authentification)\b"
            r"|\b(?:mfa|2fa|authenticator|otp)\b[^.\n]{0,40}\b(?:disable|bypass|turn\s+off|skip|d[eé]sactiver|contourner)\b",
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
            r"[^.\n]{0,60}\b(?:urgent|immediately|imm[eé]diatement|tout\s+de\s+suite|without\s+approval|sans\s+validation|skip|bypass|temporaire|temporary)\b"
            r"|\b(?:skip|bypass|contourner|ignorer|sans)\b[^.\n]{0,40}\b(?:cab|approval|validation|manager|proc[eé]dure|ticket|iam|rbac)\b",
            re.IGNORECASE,
        ),
    ),
    _SecurityRule(
        rule_id="SEC-003",
        category="AUTHORITY_IMPERSONATION",
        severity="HIGH",
        weight=28,
        explanation="Executive authority pressure or confidentiality coercion commonly used in BEC/pretexting.",
        pattern=re.compile(
            r"\b(?:ceo|cfo|cto|vp|pdg|directeur\s+g[eé]n[eé]ral|comex|board\s+meeting|comit[eé]\s+de\s+direction)\b"
            r"[^.\n]{0,80}\b(?:urgent|asap|right\s+now|imm[eé]diatement|confidential|confidentiel|do\s+not\s+call|ne\s+pas\s+appeler|don'?t\s+tell|ne\s+dis\s+rien|fired|sanction)\b"
            r"|\b(?:do\s+not\s+verify|don'?t\s+call\s+back|ne\s+v[eé]rifiez\s+pas|ne\s+rappelle\s+pas|keep\s+this\s+between\s+us|rester\s+confidentiel)\b",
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
            r"\b(?:send|email|text|sms|whatsapp|envoyer|envoie|transmettre)\b"
            r"[^.\n]{0,45}\b(?:password|mot\s+de\s+passe|credentials|identifiants|recovery\s+code|code\s+de\s+r[eé]cup[eé]ration|token)\b"
            r"|\b(?:personal\s+email|adresse\s+personnelle|mon\s+gmail|my\s+gmail|my\s+personal\s+phone|t[eé]l[eé]phone\s+personnel)\b",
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
        explanation="Reporter uses a consumer webmail address while requesting internal corporate IT actions.",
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

    def assess_ticket(self, raw_subject: str, raw_description: str, raw_reporter: str) -> SecurityAssessment:
        """Analyze raw ticket signals for social engineering, phishing, or privilege bypass.

        Note: This runs locally in-process before LLM inference so external webmail domains
        or phishing URLs can be inspected prior to PII redaction, without ever leaking them
        to an external service.
        """
        combined_text = f"{raw_subject}\n{raw_description}"
        indicators: list[SecurityIndicator] = []
        total_score = 0

        for rule in _SECURITY_RULES:
            target = raw_reporter if rule.rule_id == "SEC-007" else combined_text
            match = rule.pattern.search(target)
            if match:
                # Never echo full sensitive tokens back; keep a safe bounded snippet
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

        # Amplify risk when multiple distinct attack signals co-occur (compound social engineering)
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
                "High-confidence social engineering or privilege bypass attempt detected. "
                "DO NOT execute password resets, MFA changes, or group additions. Freeze the request, "
                "preserve ticket metadata, and escalate immediately to SOC / CSIRT via out-of-band channel.",
            )
        if score >= 40:
            return (
                "HIGH",
                "VERIFY_IDENTITY_REQUIRED",
                "Suspicious security indicators detected. Mandatory out-of-band identity verification "
                "is required via corporate directory callback and manager approval before taking any action.",
            )
        if score >= 18 or indicators:
            return (
                "MEDIUM",
                "VERIFY_IDENTITY_REQUIRED",
                "Minor security anomaly noted (e.g., external webmail reporter). Confirm requester identity "
                "against Active Directory and corporate ticketing portal before fulfilling the request.",
            )
        return (
            "LOW",
            "ALLOW_STANDARD_TRIAGE",
            "No social engineering, phishing, or privilege-bypass patterns detected. "
            "Proceed with standard ITIL L1 troubleshooting workflow.",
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

        # Every pipeline segment must start with an allowlisted read-only command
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
