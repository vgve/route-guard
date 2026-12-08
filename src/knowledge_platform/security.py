"""Local identities and bounded, single-use state. No request logging."""

import hashlib
import re
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

ROUTES = ("ticket_status", "instruction_search", "equipment_regulations")
PERMISSIONS = {
    "operator": frozenset(ROUTES[:2]),
    "engineer": frozenset(ROUTES),
}


@dataclass(frozen=True)
class Principal:
    username: str
    role: str


def authorized(principal: Principal, route: str) -> bool:
    return route in PERMISSIONS.get(principal.role, frozenset())


def visible(principal: Principal, allowed_roles: object) -> bool:
    return (
        principal.role in PERMISSIONS
        and isinstance(allowed_roles, (list, tuple))
        and principal.role in allowed_roles
    )


def mask_pii(text: str) -> str:
    """Only email addresses and conventional Russian +7/8 phone numbers."""
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[EMAIL]", text)
    return re.sub(
        r"(?<!\w)(?:\+7|8)[ -]?\(?\d{3}\)?[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}(?!\d)",
        "[PHONE]",
        text,
    )


def validate_query(text: str) -> str:
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 500:
        raise ValueError("invalid_query")
    if any(ord(char) < 32 and char not in "\n\t" for char in text):
        raise ValueError("invalid_query")
    return mask_pii(text.strip())


class ExpiringStore[T]:
    """Memory-only store. Tokens are hashed; expiry is lazy; operations atomic."""

    def __init__(
        self, ttl: float, capacity: int = 128, clock: Callable[[], float] = time.monotonic
    ):
        self.ttl, self.capacity, self.clock = ttl, capacity, clock
        self._items: dict[str, tuple[float, str, T]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def _prune(self) -> None:
        now = self.clock()
        self._items = {k: v for k, v in self._items.items() if v[0] > now}

    def put(self, owner: str, value: T) -> str:
        with self._lock:
            self._prune()
            if len(self._items) >= self.capacity:
                raise ValueError("capacity_exceeded")
            token = secrets.token_urlsafe(32)
            self._items[self._key(token)] = (self.clock() + self.ttl, owner, value)
            return token

    def get(self, token: str, owner: str | None = None, consume: bool = False) -> T:
        with self._lock:
            self._prune()
            key = self._key(token)
            item = self._items.get(key)
            if item is None or (owner is not None and owner != item[1]):
                raise ValueError("invalid_or_expired_token")
            if consume:
                del self._items[key]
            return item[2]


class IdentityService:
    def __init__(self, passwords: dict[str, str]):
        if set(passwords) != set(PERMISSIONS):
            raise ValueError("invalid_identity_configuration")
        if any(len(p) < 12 for p in passwords.values()) or len(set(passwords.values())) != 2:
            raise ValueError("invalid_identity_configuration")
        self._digests = {u: hashlib.sha256(p.encode()).digest() for u, p in passwords.items()}
        self.sessions: ExpiringStore[Principal] = ExpiringStore(ttl=1800)

    def login(self, username: str, password: str) -> str:
        actual = hashlib.sha256(password.encode()).digest()
        expected = self._digests.get(username, bytes(32))
        matched = secrets.compare_digest(actual, expected)
        if username not in self._digests or not matched:
            raise ValueError("invalid_credentials")
        return self.sessions.put(username, Principal(username, username))

    def authenticate(self, token: str) -> Principal:
        return self.sessions.get(token)

    def logout(self, token: str) -> None:
        self.sessions.get(token, consume=True)
