from dataclasses import dataclass
from typing import Any, Dict


VAULT_CONFIG_VERSION = 1
PROFILE_VAULT_VERSION = 1


@dataclass(frozen=True)
class AesGcmEnvelope:
    algorithm: str
    nonce_b64: str
    ciphertext_b64: str

    def to_dict(self) -> Dict[str, str]:
        return {
            "algorithm": self.algorithm,
            "nonce_b64": self.nonce_b64,
            "ciphertext_b64": self.ciphertext_b64,
        }

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "AesGcmEnvelope":
        if not isinstance(payload, dict):
            raise ValueError("Envelope payload must be a dictionary.")
        return cls(
            algorithm=str(payload["algorithm"]),
            nonce_b64=str(payload["nonce_b64"]),
            ciphertext_b64=str(payload["ciphertext_b64"]),
        )


@dataclass(frozen=True)
class VaultConfig:
    version: int
    created_at: str
    updated_at: str
    pin_salt_b64: str
    recovery_salt_b64: str
    wrapped_master_key_by_pin: AesGcmEnvelope
    wrapped_master_key_by_recovery: AesGcmEnvelope
    scrypt_n: int
    scrypt_r: int
    scrypt_p: int
    key_length: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "version": self.version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "pin_salt_b64": self.pin_salt_b64,
            "recovery_salt_b64": self.recovery_salt_b64,
            "wrapped_master_key_by_pin": self.wrapped_master_key_by_pin.to_dict(),
            "wrapped_master_key_by_recovery": self.wrapped_master_key_by_recovery.to_dict(),
            "scrypt_n": self.scrypt_n,
            "scrypt_r": self.scrypt_r,
            "scrypt_p": self.scrypt_p,
            "key_length": self.key_length,
        }

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "VaultConfig":
        if not isinstance(payload, dict):
            raise ValueError("Vault config payload must be a dictionary.")
        return cls(
            version=int(payload.get("version", VAULT_CONFIG_VERSION)),
            created_at=str(payload["created_at"]),
            updated_at=str(payload["updated_at"]),
            pin_salt_b64=str(payload["pin_salt_b64"]),
            recovery_salt_b64=str(payload["recovery_salt_b64"]),
            wrapped_master_key_by_pin=AesGcmEnvelope.from_dict(payload["wrapped_master_key_by_pin"]),
            wrapped_master_key_by_recovery=AesGcmEnvelope.from_dict(payload["wrapped_master_key_by_recovery"]),
            scrypt_n=int(payload["scrypt_n"]),
            scrypt_r=int(payload["scrypt_r"]),
            scrypt_p=int(payload["scrypt_p"]),
            key_length=int(payload["key_length"]),
        )


@dataclass(frozen=True)
class ProfileVaultRecord:
    version: int
    profile_id: str
    encrypted_at: str
    payload: AesGcmEnvelope

    def to_dict(self) -> Dict[str, Any]:
        return {
            "version": self.version,
            "profile_id": self.profile_id,
            "encrypted_at": self.encrypted_at,
            "payload": self.payload.to_dict(),
        }

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "ProfileVaultRecord":
        if not isinstance(payload, dict):
            raise ValueError("Profile vault payload must be a dictionary.")
        return cls(
            version=int(payload.get("version", PROFILE_VAULT_VERSION)),
            profile_id=str(payload["profile_id"]),
            encrypted_at=str(payload["encrypted_at"]),
            payload=AesGcmEnvelope.from_dict(payload["payload"]),
        )
