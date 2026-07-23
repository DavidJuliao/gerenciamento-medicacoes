import pytest
from pydantic import ValidationError

from app.schemas.auth import RegisterRequest
from app.schemas.medication import MedicationIn


def test_register_requires_min_password_length() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(email="a@b.com", password="123")


def test_register_accepts_valid_payload() -> None:
    req = RegisterRequest(email="a@b.com", password="segredo123")

    assert req.email == "a@b.com"


def test_medication_in_rejects_empty_nome() -> None:
    with pytest.raises(ValidationError):
        MedicationIn(nome="", descricao="d", laboratorio="l", composicao="c")
