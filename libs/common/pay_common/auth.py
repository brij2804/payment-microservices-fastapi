"""Bearer-token authentication (mocked / pluggable).

The specs describe Azure API Management sitting in front of the services and
issuing bearer tokens. We do not verify tokens against a real IdP here; instead
we decode a JWT *without signature verification* and read its claims. This keeps
every service fully runnable with no external dependency while preserving the
exact authorization semantics from the specs:

* ``sub``   -> the token subject (a ``cus_...`` id for customer-scoped tokens)
* ``roles`` -> list of role strings, e.g. ``["admin"]``, ``["service"]``
* ``exp``   -> standard expiry; an expired token yields ``401.GATEWAY.1001``

Swap :func:`decode_token` for real verification (audience, issuer, signature)
to move from mocked to real auth without touching the routers.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from fastapi import Depends, Request
from jose import JWTError, jwt

from .errors import APIError, forbidden, unauthorized_expired

# Roles referenced across the specs.
ROLE_SERVICE = "service"
ROLE_ADMIN = "admin"
ROLE_FRAUD_OPS = "fraud-ops"
ROLE_FINANCE_OPS = "finance-ops"
ROLE_CUSTOMER_SERVICE = "customer-service"

# Signing secret used ONLY for locally minting dev/seed/test tokens. Decoding
# does not require it (signature verification is disabled in the mock).
DEV_SIGNING_SECRET = "dev-only-not-a-real-secret"


@dataclass
class Principal:
    subject: str
    roles: list[str] = field(default_factory=list)
    raw_claims: dict = field(default_factory=dict)

    def has_role(self, *roles: str) -> bool:
        return any(r in self.roles for r in roles)

    @property
    def is_service(self) -> bool:
        return self.has_role(ROLE_SERVICE)


def mint_token(subject: str, roles: list[str] | None = None, ttl_seconds: int = 3600) -> str:
    """Create a dev/seed/test bearer token. Not for production use."""
    now = int(time.time())
    payload = {
        "sub": subject,
        "roles": roles or [],
        "iat": now,
        "exp": now + ttl_seconds,
    }
    return jwt.encode(payload, DEV_SIGNING_SECRET, algorithm="HS256")


def decode_token(token: str) -> Principal:
    """Decode a bearer token into a :class:`Principal`.

    Signature verification is intentionally disabled (mock). Expiry IS checked
    so the ``401.GATEWAY.1001`` path from the specs can be exercised.
    """
    try:
        claims = jwt.decode(
            token,
            key="",
            options={"verify_signature": False, "verify_aud": False, "verify_exp": True},
        )
    except jwt.ExpiredSignatureError:
        raise unauthorized_expired()
    except JWTError:
        # Malformed token — treat as unauthenticated. Gateway would normally
        # reject this before it reaches the service.
        raise APIError(401, "401.GATEWAY.1000", "Invalid or missing access token")
    roles = claims.get("roles") or claims.get("scope", "").split() or []
    if isinstance(roles, str):
        roles = roles.split()
    return Principal(subject=claims.get("sub", ""), roles=list(roles), raw_claims=claims)


def _extract_bearer(request: Request) -> str:
    header = request.headers.get("Authorization", "")
    if not header.lower().startswith("bearer "):
        raise APIError(401, "401.GATEWAY.1000", "Invalid or missing access token")
    return header[7:].strip()


def get_principal(request: Request) -> Principal:
    """FastAPI dependency: require a valid (non-expired) bearer token."""
    return decode_token(_extract_bearer(request))


def require_roles(*allowed: str, domain: str = "PAY"):
    """Dependency factory: caller must hold at least one of ``allowed`` roles."""

    def _dep(principal: Principal = Depends(get_principal)) -> Principal:
        if not principal.has_role(*allowed):
            raise forbidden(domain=domain)
        return principal

    return _dep


def require_customer(param: str = "id", *, allow_service: bool = True, domain: str = "PAY"):
    """Dependency factory: token subject must match the path ``{param}``.

    If ``allow_service`` is true, a token holding the ``service`` role (or an
    ``admin`` role) is also permitted, matching specs that say "or hold an
    internal service role".
    """

    def _dep(request: Request, principal: Principal = Depends(get_principal)) -> Principal:
        target = request.path_params.get(param)
        if principal.subject == target:
            return principal
        if allow_service and principal.has_role(ROLE_SERVICE, ROLE_ADMIN):
            return principal
        raise forbidden(domain=domain)

    return _dep
