"""Enforced Lead Status state machine (transitions validated in Python code)."""

from enum import Enum


class LeadStatus(str, Enum):
    NEW = "New"
    QUALIFYING = "Qualifying"
    SCORED = "Scored"
    FOLLOWUP_SENT = "Follow-up Sent"
    HANDED_OVER = "Handed Over"
    CLOSED = "Closed"
    OPTED_OUT = "Opted-out"


VALID_TRANSITIONS: dict[LeadStatus, set[LeadStatus]] = {
    LeadStatus.NEW: {LeadStatus.QUALIFYING, LeadStatus.HANDED_OVER, LeadStatus.OPTED_OUT},
    LeadStatus.QUALIFYING: {LeadStatus.SCORED, LeadStatus.HANDED_OVER, LeadStatus.OPTED_OUT},
    LeadStatus.SCORED: {LeadStatus.FOLLOWUP_SENT, LeadStatus.HANDED_OVER, LeadStatus.OPTED_OUT, LeadStatus.CLOSED},
    LeadStatus.FOLLOWUP_SENT: {LeadStatus.QUALIFYING, LeadStatus.SCORED, LeadStatus.FOLLOWUP_SENT, LeadStatus.HANDED_OVER, LeadStatus.OPTED_OUT, LeadStatus.CLOSED},
    LeadStatus.HANDED_OVER: {LeadStatus.QUALIFYING, LeadStatus.SCORED, LeadStatus.FOLLOWUP_SENT, LeadStatus.CLOSED, LeadStatus.OPTED_OUT},
    LeadStatus.CLOSED: {LeadStatus.QUALIFYING},
    LeadStatus.OPTED_OUT: set(),  # Terminal unless explicit re-consent outside automated flow
}


class InvalidStatusTransitionError(ValueError):
    """Raised when an invalid LeadStatus transition is attempted."""


def transition_lead_status(current: str, target: LeadStatus) -> str:
    """Validate and return the new status string, raising on invalid transitions."""
    try:
        curr_enum = LeadStatus(current)
    except ValueError:
        # Legacy/initial fallback
        return target.value

    if curr_enum == target:
        return target.value

    allowed = VALID_TRANSITIONS.get(curr_enum, set())
    if target not in allowed:
        raise InvalidStatusTransitionError(
            f"Invalid status transition: {curr_enum.value} -> {target.value}"
        )
    return target.value
