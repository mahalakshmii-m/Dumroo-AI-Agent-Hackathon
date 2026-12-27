"""Agent keys, and signing and verifying requests with Ed25519."""

import hashlib
import os
import secrets
import time
from pathlib import Path

from nacl.exceptions import BadSignatureError
from nacl.signing import SigningKey, VerifyKey

AGENT_HEADER = "x-agent-id"
TIME_HEADER = "x-time"
NONCE_HEADER = "x-nonce"
SIGNATURE_HEADER = "x-signature"


def write_private_file(path: Path, content: bytes) -> None:
    """Create a file that only its owner can read. Fails if it already exists."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(content)


def load_or_create_key(path: Path) -> SigningKey:
    """Read an agent's private key, creating it readable only by its owner."""
    if path.exists():
        return SigningKey(path.read_bytes())
    key = SigningKey.generate()
    write_private_file(path, bytes(key))
    return key


def agent_id_from_public_key(public_key: bytes) -> str:
    """Derive the agent ID by hashing its public key."""
    return "agent-" + hashlib.sha256(public_key).hexdigest()[:32]


def message_to_sign(
    agent_id: str, method: str, path: str, sent_at: str, nonce: str, body: bytes
) -> bytes:
    """Everything a signature covers, so that no part of a request can be changed."""
    body_hash = hashlib.sha256(body).hexdigest()
    return "\n".join([agent_id, method, path, sent_at, nonce, body_hash]).encode()


def sign_request(
    key: SigningKey, agent_id: str, method: str, path: str, body: bytes
) -> dict[str, str]:
    """Return headers that carry the ID, time, one-time number and signature."""
    sent_at, nonce = str(int(time.time())), secrets.token_hex(16)
    message = message_to_sign(agent_id, method, path, sent_at, nonce, body)
    return {
        AGENT_HEADER: agent_id,
        TIME_HEADER: sent_at,
        NONCE_HEADER: nonce,
        SIGNATURE_HEADER: key.sign(message).signature.hex(),
    }


def verify_signature(public_key: bytes, message: bytes, signature: bytes) -> bool:
    """Return whether `signature` over `message` was made by `public_key`'s owner."""
    try:
        VerifyKey(public_key).verify(message, signature)
    except (BadSignatureError, ValueError, TypeError):
        return False
    return True
