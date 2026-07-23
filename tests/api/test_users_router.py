import asyncio

from app.domain import Role


def test_list_users_requires_admin(client_as) -> None:
    viewer_client = client_as(Role.VIEWER)

    assert viewer_client.get("/users").status_code == 403


def test_admin_lists_users(client_as, context) -> None:
    asyncio.run(context["users"].create("x@b.com", "h", Role.VIEWER))
    admin_client = client_as(Role.ADMIN)

    response = admin_client.get("/users")

    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    assert any(u["email"] == "x@b.com" for u in body)


def test_admin_updates_user_role(client_as, context) -> None:
    created = asyncio.run(context["users"].create("y@b.com", "h", Role.VIEWER))
    admin_client = client_as(Role.ADMIN)

    response = admin_client.patch(
        f"/users/{created.id}/role", json={"role": "EDITOR"}
    )

    assert response.status_code == 200
    assert response.json()["role"] == "EDITOR"
