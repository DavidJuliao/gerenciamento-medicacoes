from app.domain import Role


def test_viewer_create_returns_202_pending(client_as) -> None:
    client = client_as(Role.VIEWER)

    response = client.post(
        "/medications",
        json={
            "nome": "Dipirona",
            "descricao": "analgésico",
            "laboratorio": "Lab X",
            "composicao": "dipirona",
        },
    )

    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    assert response.json()["ticket_id"] is not None


def test_editor_create_applies_directly(client_as) -> None:
    client = client_as(Role.EDITOR)

    response = client.post(
        "/medications",
        json={
            "nome": "Dipirona",
            "descricao": "analgésico",
            "laboratorio": "Lab X",
            "composicao": "dipirona",
        },
    )

    assert response.status_code == 201
    assert response.json()["status"] == "applied"
    assert response.json()["medication"]["nome"] == "Dipirona"


def test_admin_create_applies_directly(client_as) -> None:
    client = client_as(Role.ADMIN)

    response = client.post(
        "/medications",
        json={
            "nome": "Paracetamol",
            "descricao": "antitérmico",
            "laboratorio": "Lab Y",
            "composicao": "paracetamol",
        },
    )

    assert response.status_code == 201
    assert response.json()["status"] == "applied"
    assert response.json()["medication"]["nome"] == "Paracetamol"


def test_deep_pagination_returns_400_not_500(client_as) -> None:
    client = client_as(Role.VIEWER)

    response = client.get("/medications", params={"offset": 10000, "limit": 20})

    assert response.status_code == 400


def test_list_medications_returns_created_items(client_as) -> None:
    client = client_as(Role.EDITOR)
    client.post(
        "/medications",
        json={
            "nome": "Dipirona",
            "descricao": "analgésico",
            "laboratorio": "Lab X",
            "composicao": "dipirona",
        },
    )

    response = client.get("/medications")

    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert any(m["nome"] == "Dipirona" for m in response.json())
