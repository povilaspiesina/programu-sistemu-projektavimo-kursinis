"""Prisijungimas ir rolės: slaptažodžių maišos, pasirašyti žetonai ir rolių taisyklės.

Žetone yra naudotojas, jo klientas ir rolė. Serveris tikrina tik parašą ir galiojimą, todėl
jam nereikia sesijų atmintyje: tą patį žetoną priima bet kuris API procesas su tuo pačiu AUTH_SECRET.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum

import jwt

PBKDF2_ITERATIONS = 200_000
TOKEN_ALGORITHM = "HS256"
MIN_SECRET_LENGTH = 32


class Role(str, Enum):
    MANAGER = "manager"   # tinklo vadybininkas: siunčia rinkimo duomenis, keičia nustatymus, skaito
    ANALYST = "analyst"   # analitikas: tik skaito


class AuthenticationError(Exception):
    """Neteisingas prisijungimas arba netinkamas žetonas (HTTP 401)."""


class PermissionDeniedError(Exception):
    """Naudotojo rolė neleidžia atlikti veiksmo (HTTP 403)."""


@dataclass(frozen=True)
class User:
    username: str
    password_hash: str
    tenant_id: str
    role: Role


@dataclass(frozen=True)
class Principal:
    """Prisijungęs naudotojas, atkurtas iš žetono kiekvienai užklausai."""

    username: str
    tenant_id: str
    role: Role

    def require(self, *allowed: Role) -> None:
        if self.role not in allowed:
            raise PermissionDeniedError(f"Rolė {self.role.value!r} negali atlikti šio veiksmo")


def hash_password(password: str, salt: str = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations, salt, expected = stored_hash.split("$")
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), int(iterations))
    return hmac.compare_digest(digest.hex(), expected)


def authenticate(user: User, password: str) -> Principal:
    if user is None or not verify_password(password, user.password_hash):
        raise AuthenticationError("Neteisingas naudotojo vardas arba slaptažodis")
    return Principal(user.username, user.tenant_id, user.role)


class TokenService:
    def __init__(self, secret: str, ttl_minutes: int = 60):
        if not secret or len(secret) < MIN_SECRET_LENGTH:
            raise ValueError(f"AUTH_SECRET turi būti bent {MIN_SECRET_LENGTH} simbolių")
        self._secret = secret
        self._ttl = timedelta(minutes=ttl_minutes)

    def issue(self, principal: Principal, now: datetime = None) -> str:
        now = now or datetime.now(timezone.utc)
        claims = {"sub": principal.username, "tenant": principal.tenant_id, "role": principal.role.value,
                  "iat": now, "exp": now + self._ttl}
        return jwt.encode(claims, self._secret, algorithm=TOKEN_ALGORITHM)

    def verify(self, token: str) -> Principal:
        try:
            claims = jwt.decode(token, self._secret, algorithms=[TOKEN_ALGORITHM],
                                options={"require": ["sub", "tenant", "role", "exp"]})
            return Principal(claims["sub"], claims["tenant"], Role(claims["role"]))
        except (jwt.PyJWTError, ValueError) as error:
            raise AuthenticationError("Netinkamas arba pasibaigęs žetonas") from error
