from app.domain import Role


def test_notifications_endpoint_requires_admin(client_as) -> None:
    viewer_client = client_as(Role.VIEWER)

    assert viewer_client.get("/notifications").status_code == 403


def test_admin_lists_notifications_empty(client_as) -> None:
    admin_client = client_as(Role.ADMIN)

    response = admin_client.get("/notifications")

    assert response.status_code == 200
    assert response.json() == []
