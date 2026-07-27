"""Utilidades de segurança: hash de senha e tokens JWT/refresh."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from passlib.context import CryptContext

from app.core.config import Settings

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@dataclass(frozen=True)
class TokenPayload:
    """Claims decodificadas de um JWT: subject e role."""

    sub: str
    role: str


def hash_password(password: str) -> str:
    """Gera o hash bcrypt de uma senha."""
    return _pwd_context.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    """Verifica se a senha corresponde ao hash armazenado."""
    return _pwd_context.verify(password, hashed)


def create_access_token(subject: str, role: str, settings: Settings) -> str:
    """Cria um access token JWT assinado.

    Args:
        subject: Identificador do usuário (claim ``sub``).
        role: Papel do usuário (claim ``role``).
        settings: Configuração com segredo e expiração.

    Returns:
        JWT codificado.
    """
    expire = datetime.now(UTC) + timedelta(
        minutes=settings.access_token_expire_minutes
    )
    payload = {"sub": subject, "role": role, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, settings: Settings) -> TokenPayload:
    """Decodifica e valida um access token.

    Exige as claims ``sub`` e ``role``; sua ausência num token assinado
    válido gera ``jwt.MissingRequiredClaimError`` (subclasse de
    ``InvalidTokenError``), em vez de ``KeyError``.

    Raises:
        jwt.InvalidTokenError: Se o token for inválido, expirado ou não
            trouxer as claims obrigatórias.
    """
    data = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "role"]},
    )
    return TokenPayload(sub=str(data["sub"]), role=str(data["role"]))


def generate_refresh_token() -> str:
    """Gera um refresh token opaco aleatório."""
    return secrets.token_urlsafe(48)


def hash_token(raw: str) -> str:
    """Calcula o hash SHA-256 de um token para armazenamento."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
