import io
import json
import os
import shutil
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

from src.core.epic_saved_filter import should_skip_epic_saved_relative_path
from src.core.profile_store import ProfileStore
from src.core.vault_crypto import decrypt_bytes, encrypt_bytes, utc_now_iso
from src.core.vault_models import PROFILE_VAULT_VERSION, ProfileVaultRecord
from src.services.security_service import SecurityService


class VaultServiceError(Exception):
    pass


class ProfileVaultNotFoundError(VaultServiceError):
    pass


class ActiveProfileLockError(VaultServiceError):
    pass


class VaultProfileDataAccessError(PermissionError, VaultServiceError):
    pass


class VaultService:
    def __init__(self, store: ProfileStore, security_service: SecurityService):
        self.store = store
        self.security_service = security_service

    def vault_path(self, profile_id: str) -> Path:
        return self.store.profile_dir(profile_id) / "vault.json"

    def has_vault(self, profile_ref: str) -> bool:
        profile = self._resolve_profile(profile_ref)
        return self.vault_path(profile.id).exists()

    def is_locked(self, profile_ref: str) -> bool:
        profile = self._resolve_profile(profile_ref)
        return bool(self._read_metadata(profile.id).get("is_locked", False))

    def lock_profile(self, profile_ref: str, *, pin: Optional[str] = None, allow_session: bool = True, is_active: bool = False) -> dict:
        profile = self._resolve_profile(profile_ref)
        if is_active:
            raise ActiveProfileLockError("The active profile cannot be locked.")
        metadata = self._read_metadata(profile.id)
        if bool(metadata.get("is_locked", False)) and self.vault_path(profile.id).exists():
            return metadata

        payload_dir = self.store.payload_path(profile.id)
        registry_path = self.store.registry_backup_path(profile.id)
        if self.vault_path(profile.id).exists() and not bool(metadata.get("is_locked", False)):
            self.vault_path(profile.id).unlink(missing_ok=True)
        if not payload_dir.exists() and not registry_path.exists():
            raise VaultServiceError("No plaintext profile data exists to lock.")

        master_key = self.security_service.resolve_master_key(pin=pin, allow_session=allow_session)
        archive_bytes = self._create_archive(payload_dir, registry_path)
        vault_record = ProfileVaultRecord(
            version=PROFILE_VAULT_VERSION,
            profile_id=profile.id,
            encrypted_at=utc_now_iso(),
            payload=encrypt_bytes(archive_bytes, master_key, aad=self._build_profile_aad(profile.id)),
        )
        self._write_vault_record(profile.id, vault_record)
        self._delete_plaintext_profile_data(profile.id)
        locked_profile = self.store.update_profile_metadata(profile.id, is_locked=True)
        return locked_profile.to_dict()

    def unlock_profile(self, profile_ref: str, *, pin: Optional[str] = None, allow_session: bool = True) -> dict:
        profile = self._resolve_profile(profile_ref)
        master_key = self.security_service.resolve_master_key(pin=pin, allow_session=allow_session)
        return self._unlock_profile_with_master_key(profile.id, master_key)

    def unlock_all_profiles(self, *, pin: str) -> int:
        master_key = self.security_service.resolve_master_key(pin=pin, allow_session=False)
        return self.unlock_all_profiles_with_master_key(master_key)

    def unlock_all_profiles_with_master_key(self, master_key: bytes) -> int:
        unlocked = 0
        for profile in self.store.list_profiles():
            if not self.vault_path(profile.id).exists():
                continue
            metadata = self._read_metadata(profile.id)
            if not bool(metadata.get("is_locked", False)):
                continue
            self._unlock_profile_with_master_key(profile.id, master_key)
            unlocked += 1
        return unlocked

    def export_locked_profile_entries(self, profile_ref: str, *, master_key: bytes) -> Dict[str, object]:
        profile = self._resolve_profile(profile_ref)
        metadata = self._read_metadata(profile.id)
        if not bool(metadata.get("is_locked", False)):
            raise VaultServiceError("Profile is not locked.")
        vault_record = self._read_vault_record(profile.id)
        archive_bytes = decrypt_bytes(vault_record.payload, master_key, aad=self._build_profile_aad(profile.id))
        payload_files: List[Dict[str, bytes]] = []
        registry_backup_bytes: Optional[bytes] = None
        with zipfile.ZipFile(io.BytesIO(archive_bytes), mode="r") as archive:
            for member in archive.infolist():
                relative_path = Path(member.filename)
                if member.is_dir():
                    continue
                if relative_path.is_absolute() or ".." in relative_path.parts:
                    raise VaultServiceError("Vault archive contains an invalid path.")
                with archive.open(member, "r") as handle:
                    file_bytes = handle.read()
                if relative_path == Path("registry_backup.json"):
                    registry_backup_bytes = file_bytes
                    continue
                if not relative_path.parts or relative_path.parts[0] != "payload":
                    raise VaultServiceError("Vault archive contains an unexpected file.")
                payload_files.append(
                    {
                        "relative_path": relative_path.relative_to("payload").as_posix(),
                        "data": file_bytes,
                    }
                )
        payload_files.sort(key=lambda item: item["relative_path"])
        return {"payload_files": payload_files, "registry_backup": registry_backup_bytes}

    def _unlock_profile_with_master_key(self, profile_id: str, master_key: bytes) -> dict:
        vault_record = self._read_vault_record(profile_id)
        archive_bytes = decrypt_bytes(vault_record.payload, master_key, aad=self._build_profile_aad(profile_id))
        self._extract_archive(archive_bytes, self.store.payload_path(profile_id), self.store.registry_backup_path(profile_id))
        self.vault_path(profile_id).unlink(missing_ok=True)
        unlocked_profile = self.store.update_profile_metadata(profile_id, is_locked=False)
        return unlocked_profile.to_dict()

    def _resolve_profile(self, profile_ref: str):
        profile = self.store.resolve_profile(profile_ref)
        if profile is None:
            raise VaultServiceError("Profile could not be resolved.")
        return profile

    def _read_metadata(self, profile_id: str) -> dict:
        return self.store.load_profile(profile_id).to_dict()

    def _write_metadata(self, profile_id: str, payload: dict) -> None:
        profile = self.store.load_profile(profile_id)
        profile.account_id = payload.get("account_id")
        profile.created_at = str(payload.get("created_at") or profile.created_at)
        profile.updated_at = str(payload.get("updated_at") or utc_now_iso())
        profile.last_synced_at = payload.get("last_synced_at")
        profile.last_used_at = payload.get("last_used_at")
        profile.last_switched_at = payload.get("last_switched_at")
        profile.is_locked = bool(payload.get("is_locked", profile.is_locked))
        self.store.save_metadata(profile)

    def _write_vault_record(self, profile_id: str, record: ProfileVaultRecord) -> None:
        path = self.vault_path(profile_id)
        temp_path = path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(record.to_dict(), handle, indent=2)
        temp_path.replace(path)

    def _read_vault_record(self, profile_id: str) -> ProfileVaultRecord:
        path = self.vault_path(profile_id)
        if not path.exists():
            raise ProfileVaultNotFoundError("Encrypted vault file was not found.")
        with open(path, "r", encoding="utf-8") as handle:
            return ProfileVaultRecord.from_dict(json.load(handle))

    def _delete_plaintext_profile_data(self, profile_id: str) -> None:
        payload_dir = self.store.payload_path(profile_id)
        registry_path = self.store.registry_backup_path(profile_id)
        try:
            if payload_dir.exists():
                shutil.rmtree(payload_dir, onerror=self._remove_readonly)
            if registry_path.exists():
                os.chmod(registry_path, 0o666)
                registry_path.unlink()
        except PermissionError as exc:
            raise VaultProfileDataAccessError("Plaintext profile data could not be removed.") from exc
        except OSError as exc:
            raise VaultProfileDataAccessError("Plaintext profile data could not be removed.") from exc

    def _create_archive(self, payload_dir: Path, registry_path: Path) -> bytes:
        buffer = io.BytesIO()
        try:
            with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
                if payload_dir.exists():
                    for file_path in payload_dir.rglob("*"):
                        if file_path.is_file():
                            relative_path = file_path.relative_to(payload_dir)
                            if should_skip_epic_saved_relative_path(relative_path):
                                continue
                            archive.write(file_path, arcname=str(Path("payload") / relative_path))
                if registry_path.exists():
                    archive.write(registry_path, arcname="registry_backup.json")
        except PermissionError as exc:
            raise VaultProfileDataAccessError("Plaintext profile data could not be archived.") from exc
        except OSError as exc:
            raise VaultProfileDataAccessError("Plaintext profile data could not be archived.") from exc
        return buffer.getvalue()

    def _extract_archive(self, archive_bytes: bytes, payload_dir: Path, registry_path: Path) -> None:
        if payload_dir.exists():
            shutil.rmtree(payload_dir, ignore_errors=False)
        if registry_path.exists():
            registry_path.unlink()
        payload_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(io.BytesIO(archive_bytes), mode="r") as archive:
            for member in archive.infolist():
                relative_path = Path(member.filename)
                if member.is_dir():
                    continue
                if relative_path.is_absolute() or ".." in relative_path.parts:
                    raise VaultServiceError("Vault archive contains an invalid path.")
                if relative_path == Path("registry_backup.json"):
                    target_path = registry_path
                else:
                    if not relative_path.parts or relative_path.parts[0] != "payload":
                        raise VaultServiceError("Vault archive contains an unexpected file.")
                    target_path = payload_dir / relative_path.relative_to("payload")
                target_path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member, "r") as source, open(target_path, "wb") as target:
                    shutil.copyfileobj(source, target)

    @staticmethod
    def _build_profile_aad(profile_id: str) -> bytes:
        return ("egs:profile-vault:" + profile_id).encode("utf-8")

    @staticmethod
    def _remove_readonly(func, path, excinfo):
        try:
            os.chmod(path, 0o666)
            func(path)
        except Exception:
            raise excinfo[1]
