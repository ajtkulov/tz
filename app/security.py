"""Password hashes and the participant session cookie."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHash
from itsdangerous import BadSignature, URLSafeSerializer


COOKIE_NAME = "ct_session"
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def password_matches(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHash):
        return False


def signer(secret: str) -> URLSafeSerializer:
    return URLSafeSerializer(secret, salt="common-time-participant")


def dump_session(secret: str, participant_id: str, event_id: str) -> str:
    return signer(secret).dumps({"p": participant_id, "e": event_id})


def load_session(secret: str, token: str | None) -> tuple[str, str] | None:
    if not token:
        return None
    try:
        payload = signer(secret).loads(token)
    except BadSignature:
        return None
    participant_id = payload.get("p")
    event_id = payload.get("e")
    if not isinstance(participant_id, str) or not isinstance(event_id, str):
        return None
    return participant_id, event_id
