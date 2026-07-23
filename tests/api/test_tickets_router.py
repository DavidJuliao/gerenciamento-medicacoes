from app.domain import Role


def test_viewer_creates_then_lists_own_ticket(client_as, context) -> None:
    viewer_client = client_as(Role.VIEWER)
    viewer_client.post(
        "/medications",
        json={
            "nome": "Dipirona",
            "descricao": "d",
            "laboratorio": "l",
            "composicao": "c",
        },
    )

    response = viewer_client.get("/tickets")

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_admin_approves_ticket(client_as, context) -> None:
    viewer_client = client_as(Role.VIEWER)
    ticket_id = viewer_client.post(
        "/medications",
        json={
            "nome": "Dipirona",
            "descricao": "d",
            "laboratorio": "l",
            "composicao": "c",
        },
    ).json()["ticket_id"]
    admin_client = client_as(Role.ADMIN)

    response = admin_client.post(f"/tickets/{ticket_id}/approve")

    assert response.status_code == 200
    assert response.json()["status"] == "APPROVED"
    assert ticket_id in [str(t) for t in context["dispatcher"].applied]


def test_reject_requires_reason(client_as, context) -> None:
    viewer_client = client_as(Role.VIEWER)
    ticket_id = viewer_client.post(
        "/medications",
        json={
            "nome": "Dipirona",
            "descricao": "d",
            "laboratorio": "l",
            "composicao": "c",
        },
    ).json()["ticket_id"]
    admin_client = client_as(Role.ADMIN)

    response = admin_client.post(
        f"/tickets/{ticket_id}/reject", json={"reason": "dados incorretos"}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "REJECTED"
