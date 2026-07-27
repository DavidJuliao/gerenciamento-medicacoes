from app.domain import Role, TicketAction, TicketStatus


def test_role_values() -> None:
    assert Role.ADMIN.value == "ADMIN"
    assert {r.value for r in Role} == {"ADMIN", "EDITOR", "VIEWER"}


def test_ticket_status_has_terminal_states() -> None:
    values = {s.value for s in TicketStatus}
    assert {"PENDING", "APPROVED", "REJECTED", "APPLIED", "FAILED"} == values


def test_ticket_action_values() -> None:
    assert {a.value for a in TicketAction} == {"CREATE", "UPDATE", "DELETE"}
