import base64
import hashlib
import secrets
import string
from datetime import datetime, timezone
from typing import Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from src.core.vault_models import AesGcmEnvelope


AES_KEY_LENGTH = 32
AES_GCM_NONCE_LENGTH = 12
DEFAULT_SCRYPT_N = 2 ** 15
DEFAULT_SCRYPT_R = 8
DEFAULT_SCRYPT_P = 1
DEFAULT_SCRYPT_MAXMEM = 64 * 1024 * 1024
RECOVERY_KEY_ALPHABET = string.ascii_uppercase + string.digits
PIN_WRAP_CONTEXT = b"egs:vault:pin"
RECOVERY_WRAP_CONTEXT = b"egs:vault:recovery"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def b64encode_bytes(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def b64decode_bytes(value: str) -> bytes:
    return base64.b64decode(value.encode("ascii"))


def validate_pin(pin: str) -> str:
    normalized = str(pin).strip()
    if len(normalized) not in (4, 6) or not normalized.isdigit():
        raise ValueError("PIN must be exactly 4 or 6 digits.")
    return normalized


def normalize_recovery_key(recovery_key: str) -> str:
    compact = "".join(char for char in str(recovery_key).upper() if char.isalnum())
    if len(compact) != 16 or any(char not in RECOVERY_KEY_ALPHABET for char in compact):
        raise ValueError("Recovery key format is invalid.")
    return compact


def generate_recovery_key() -> str:
    raw = "".join(secrets.choice(RECOVERY_KEY_ALPHABET) for _ in range(16))
    return "-".join(raw[index:index + 4] for index in range(0, 16, 4))


def generate_master_key(length: int = AES_KEY_LENGTH) -> bytes:
    return secrets.token_bytes(length)


def derive_secret_key(
    secret: str,
    salt_b64: str,
    *,
    n: int = DEFAULT_SCRYPT_N,
    r: int = DEFAULT_SCRYPT_R,
    p: int = DEFAULT_SCRYPT_P,
    key_length: int = AES_KEY_LENGTH,
    context: Optional[bytes] = None,
) -> bytes:
    if context is None:
        context = b""
    salt = b64decode_bytes(salt_b64) + context
    return hashlib.scrypt(
        secret.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=key_length,
        maxmem=DEFAULT_SCRYPT_MAXMEM,
    )


def encrypt_bytes(plaintext: bytes, key: bytes, *, aad: bytes = b"") -> AesGcmEnvelope:
    nonce = secrets.token_bytes(AES_GCM_NONCE_LENGTH)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, aad)
    return AesGcmEnvelope(
        algorithm="AES-256-GCM",
        nonce_b64=b64encode_bytes(nonce),
        ciphertext_b64=b64encode_bytes(ciphertext),
    )


def decrypt_bytes(envelope: AesGcmEnvelope, key: bytes, *, aad: bytes = b"") -> bytes:
    try:
        nonce = b64decode_bytes(envelope.nonce_b64)
        ciphertext = b64decode_bytes(envelope.ciphertext_b64)
        return AESGCM(key).decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise ValueError("Failed to decrypt vault payload.") from exc


def wrap_master_key(master_key: bytes, secret: str, salt_b64: str, *, n: int, r: int, p: int, key_length: int, context: bytes) -> AesGcmEnvelope:
    wrapping_key = derive_secret_key(
        secret,
        salt_b64,
        n=n,
        r=r,
        p=p,
        key_length=key_length,
        context=context,
    )
    return encrypt_bytes(master_key, wrapping_key, aad=context)


def unwrap_master_key(envelope: AesGcmEnvelope, secret: str, salt_b64: str, *, n: int, r: int, p: int, key_length: int, context: bytes) -> bytes:
    wrapping_key = derive_secret_key(
        secret,
        salt_b64,
        n=n,
        r=r,
        p=p,
        key_length=key_length,
        context=context,
    )
    return decrypt_bytes(envelope, wrapping_key, aad=context)
