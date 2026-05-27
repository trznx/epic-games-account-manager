import base64
import hashlib
import io
import json
import os
import shutil
import struct
import tempfile
import uuid
import zipfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Dict, List, Optional, Tuple

try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
except ImportError:
    AESGCM = None
    Argon2id = None
    InvalidTag = Exception

from src.core.profile_store import (
    NAME_MAX_LENGTH,
    NAME_MIN_LENGTH,
    ProfileRecord,
    ProfileStore,
    utc_now_iso,
)
from src.services.profile_detail_service import ProfileDetailService
from src.services.vault_service import VaultService


class TransferService:
    PACKAGE_FORMAT = "EGAS2"
    LEGACY_PACKAGE_FORMAT = "EGAS1"
    PACKAGE_SCHEMA_VERSION = 1
    PACKAGE_MAGIC = PACKAGE_FORMAT.encode("ascii")
    PACKAGE_HEADER = struct.Struct(">5sBHHII")
    KDF_ITERATIONS = 3
    KDF_LANES = 4
    KDF_MEMORY_COST = 64 * 1024
    KEY_LENGTH = 32
    NONCE_LENGTH = 12
    MAX_PACKAGE_BYTES = 512 * 1024 * 1024
    MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
    MAX_ARCHIVE_ENTRIES = 10000

    CODE_SUCCESS_EXPORTED = "PACKAGE_EXPORTED"
    CODE_SUCCESS_IMPORTED = "PACKAGE_IMPORTED"
    CODE_ERROR_PASSWORD_REQUIRED = "PASSWORD_REQUIRED"
    CODE_ERROR_PACKAGE_REQUIRED = "PACKAGE_REQUIRED"
    CODE_ERROR_DESTINATION_REQUIRED = "EXPORT_DESTINATION_REQUIRED"
    CODE_ERROR_IMPORT_PASSWORD = "IMPORT_PASSWORD_INVALID"
    CODE_ERROR_IMPORT_MANIFEST = "IMPORT_MANIFEST_INVALID"
    CODE_ERROR_IMPORT_ACCOUNT_CONFLICT = "IMPORT_ACCOUNT_ID_CONFLICT"
    CODE_ERROR_DEPENDENCY_MISSING = "DEPENDENCY_MISSING"
    CODE_ERROR_PROFILE_NOT_FOUND = "PROFILE_NOT_FOUND"
    CODE_ERROR_PROFILE_LOCKED = "PROFILE_LOCKED"
    CODE_ERROR_PACKAGE_TOO_LARGE = "PACKAGE_TOO_LARGE"
    CODE_ERROR_PASSWORD_WEAK = "PASSWORD_WEAK"
    CODE_ERROR_UNKNOWN = "UNKNOWN_ERROR"

    def __init__(
        self,
        store: ProfileStore,
        profile_detail_service: Optional[ProfileDetailService] = None,
        vault_service: Optional[VaultService] = None,
    ):
        self.store = store
        self.profile_detail_service = profile_detail_service
        self.vault_service = vault_service

    def _has_crypto(self) -> bool:
        return AESGCM is not None and Argon2id is not None

    def _derive_key(self, password: str, salt: bytes) -> bytes:
        kdf = Argon2id(
            salt=salt,
            length=self.KEY_LENGTH,
            iterations=self.KDF_ITERATIONS,
            lanes=self.KDF_LANES,
            memory_cost=self.KDF_MEMORY_COST,
            ad=None,
            secret=None,
        )
        return kdf.derive(password.encode("utf-8"))

    def _build_manifest(self, staging_root: Path) -> Dict:
        checksums = {}
        for file_path in staging_root.rglob("*"):
            if file_path.is_file():
                relative_path = file_path.relative_to(staging_root).as_posix()
                checksums[relative_path] = self._sha256(file_path)
        return {
            "format": self.PACKAGE_FORMAT,
            "schema_version": self.PACKAGE_SCHEMA_VERSION,
            "created_at": utc_now_iso(),
            "checksums": checksums,
        }

    def _build_export_manifest(self, checksums: Dict[str, str], profiles: List[ProfileRecord]) -> Dict:
        return {
            "format": self.PACKAGE_FORMAT,
            "schema_version": self.PACKAGE_SCHEMA_VERSION,
            "created_at": utc_now_iso(),
            "checksums": checksums,
            "profiles": [profile.to_dict() for profile in profiles],
        }

    def _sha256(self, path: Path) -> str:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _sha256_bytes(self, payload: bytes) -> str:
        digest = hashlib.sha256()
        digest.update(payload)
        return digest.hexdigest()

    def _sha256_archive_member(self, archive: zipfile.ZipFile, member: zipfile.ZipInfo) -> str:
        digest = hashlib.sha256()
        with archive.open(member, "r") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _json_bytes(self, payload: Dict) -> bytes:
        return json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")

    def _collect_archive_members(self, archive: zipfile.ZipFile) -> Dict[str, zipfile.ZipInfo]:
        members = archive.infolist()
        if len(members) > self.MAX_ARCHIVE_ENTRIES:
            raise ValueError("Archive contains too many files.")

        total_uncompressed_bytes = 0
        member_map: Dict[str, zipfile.ZipInfo] = {}
        for member in members:
            if member.is_dir():
                continue
            relative_path = PurePosixPath(member.filename)
            if not self._is_safe_relative_path(relative_path):
                raise ValueError("Archive contains an invalid path.")
            relative_key = relative_path.as_posix()
            if relative_key in member_map:
                raise ValueError("Archive contains a duplicate path.")
            total_uncompressed_bytes += member.file_size
            if total_uncompressed_bytes > self.MAX_ARCHIVE_BYTES:
                raise ValueError("Archive is too large.")
            member_map[relative_key] = member
        return member_map

    def _group_profile_members(
        self,
        member_map: Dict[str, zipfile.ZipInfo],
    ) -> Dict[str, Dict[str, zipfile.ZipInfo]]:
        grouped: Dict[str, Dict[str, zipfile.ZipInfo]] = {}
        for relative_key, member in member_map.items():
            path = PurePosixPath(relative_key)
            if len(path.parts) < 3 or path.parts[0] != "profiles":
                continue
            bundle_profile_id = path.parts[1]
            relative_profile_path = PurePosixPath(*path.parts[2:]).as_posix()
            grouped.setdefault(bundle_profile_id, {})[relative_profile_path] = member
        return grouped

    def _copy_payload(self, source: Path, destination: Path) -> None:
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(source, destination)

    @staticmethod
    def is_strong_export_password(password: str) -> bool:
        value = str(password or "")
        if len(value) < 8:
            return False
        if not any(char.islower() for char in value):
            return False
        if not any(char.isupper() for char in value):
            return False
        if not any((not char.isalnum()) and (not char.isspace()) for char in value):
            return False
        return True

    @staticmethod
    def _is_safe_relative_path(relative_path: Path) -> bool:
        return not relative_path.is_absolute() and ".." not in relative_path.parts

    @staticmethod
    def _normalize_imported_account_id(account_id: Optional[str]) -> Optional[str]:
        value = str(account_id or "").strip().lower()
        if len(value) == 32 and all(char in "0123456789abcdef" for char in value):
            return value
        return None

    @classmethod
    def _sanitize_import_display_name(cls, display_name: Optional[str]) -> str:
        raw = str(display_name or "").strip()
        filtered = "".join(
            char for char in raw if ProfileStore.is_supported_display_name_character(char)
        ).strip()
        if len(filtered) > NAME_MAX_LENGTH:
            filtered = filtered[:NAME_MAX_LENGTH].rstrip()
        if len(filtered) < NAME_MIN_LENGTH:
            return "Imported Account"
        return filtered

    def _build_binary_package(self, *, salt: bytes, nonce: bytes, aad: bytes, ciphertext: bytes) -> bytes:
        header = self.PACKAGE_HEADER.pack(
            self.PACKAGE_MAGIC,
            self.PACKAGE_SCHEMA_VERSION,
            len(salt),
            len(nonce),
            len(aad),
            len(ciphertext),
        )
        return header + salt + nonce + aad + ciphertext

    def _read_binary_package(self, package_bytes: bytes) -> Tuple[int, bytes, bytes, bytes, bytes]:
        if len(package_bytes) < self.PACKAGE_HEADER.size:
            raise ValueError("Package is too small.")
        magic, schema_version, salt_len, nonce_len, aad_len, ciphertext_len = self.PACKAGE_HEADER.unpack(
            package_bytes[: self.PACKAGE_HEADER.size]
        )
        if magic != self.PACKAGE_MAGIC:
            raise ValueError("Package magic is invalid.")
        offset = self.PACKAGE_HEADER.size
        end_offset = offset + salt_len + nonce_len + aad_len + ciphertext_len
        if end_offset != len(package_bytes):
            raise ValueError("Package layout is invalid.")
        salt = package_bytes[offset : offset + salt_len]
        offset += salt_len
        nonce = package_bytes[offset : offset + nonce_len]
        offset += nonce_len
        aad = package_bytes[offset : offset + aad_len]
        offset += aad_len
        ciphertext = package_bytes[offset : offset + ciphertext_len]
        return schema_version, salt, nonce, aad, ciphertext

    def _decrypt_package(self, package_path: str, password: str) -> bytes:
        raw_bytes = Path(package_path).read_bytes()
        if not raw_bytes or len(raw_bytes) > self.MAX_PACKAGE_BYTES:
            raise ValueError("Package size is invalid.")

        if raw_bytes.startswith(self.PACKAGE_MAGIC):
            schema_version, salt, nonce, aad, ciphertext = self._read_binary_package(raw_bytes)
            if schema_version != self.PACKAGE_SCHEMA_VERSION:
                raise ValueError("Package schema version is not supported.")
            key = self._derive_key(password, salt)
            return AESGCM(key).decrypt(nonce, ciphertext, aad)

        try:
            package_payload = json.loads(raw_bytes.decode("utf-8"))
        except Exception as exc:
            raise ValueError("Package payload is invalid.") from exc

        if package_payload.get("format") != self.LEGACY_PACKAGE_FORMAT:
            raise ValueError("Package format is invalid.")

        kdf_payload = package_payload["kdf"]
        cipher_payload = package_payload["cipher"]
        salt = base64.b64decode(kdf_payload["salt"])
        nonce = base64.b64decode(cipher_payload["nonce"])
        aad = base64.b64decode(cipher_payload["aad"])
        ciphertext = base64.b64decode(cipher_payload["ciphertext"])
        key = self._derive_key(password, salt)
        return AESGCM(key).decrypt(nonce, ciphertext, aad)

    def _safe_extract_archive(self, archive_bytes: bytes, extract_root: Path) -> None:
        total_uncompressed_bytes = 0
        with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as archive:
            members = archive.infolist()
            if len(members) > self.MAX_ARCHIVE_ENTRIES:
                raise ValueError("Archive contains too many files.")
            for member in members:
                relative_path = Path(member.filename)
                if member.is_dir():
                    continue
                if not self._is_safe_relative_path(relative_path):
                    raise ValueError("Archive contains an invalid path.")
                total_uncompressed_bytes += member.file_size
                if total_uncompressed_bytes > self.MAX_ARCHIVE_BYTES:
                    raise ValueError("Archive is too large.")
                target_path = extract_root / relative_path
                target_path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member, "r") as source, open(target_path, "wb") as target:
                    shutil.copyfileobj(source, target)

    def _write_sanitized_registry_backup(self, destination: Path, account_id: Optional[str]) -> None:
        if not account_id:
            return
        with open(destination, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "account_id": account_id,
                    "registry_key": "Software\\Epic Games\\Unreal Engine\\Identifiers",
                    "save_time": utc_now_iso(),
                },
                handle,
                indent=2,
                ensure_ascii=False,
            )

    def _directory_size(self, root: Path) -> int:
        total = 0
        for file_path in root.rglob("*"):
            if file_path.is_file():
                total += file_path.stat().st_size
        return total

    def _runtime_temp_root(self) -> Path:
        root = Path(tempfile.gettempdir()) / "EpicGamesSwitch-runtime"
        root.mkdir(parents=True, exist_ok=True)
        return root

    @contextmanager
    def _temporary_workspace(self, prefix: str):
        temp_dir = self._runtime_temp_root() / f"{prefix}-{uuid.uuid4().hex}"
        temp_dir.mkdir(parents=True, exist_ok=False)
        try:
            yield temp_dir
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def export_profiles(
        self,
        profile_ids: List[str],
        destination_path: str,
        password: str,
        master_key: Optional[bytes] = None,
    ) -> Tuple[bool, str, Dict]:
        if not self._has_crypto():
            return False, self.CODE_ERROR_DEPENDENCY_MISSING, {}
        if not profile_ids:
            return False, self.CODE_ERROR_PROFILE_NOT_FOUND, {}
        if not destination_path:
            return False, self.CODE_ERROR_DESTINATION_REQUIRED, {}
        if not password:
            return False, self.CODE_ERROR_PASSWORD_REQUIRED, {}
        if not self.is_strong_export_password(password):
            return False, self.CODE_ERROR_PASSWORD_WEAK, {}

        profiles: List[ProfileRecord] = []
        for profile_id in profile_ids:
            profile = self.store.find_by_id(profile_id)
            if profile is None:
                return False, self.CODE_ERROR_PROFILE_NOT_FOUND, {}
            if bool(profile.is_locked):
                if self.vault_service is None or master_key is None:
                    return False, self.CODE_ERROR_PROFILE_LOCKED, {}
            elif not self.store.payload_path(profile.id).exists():
                return False, self.CODE_ERROR_PROFILE_LOCKED, {}
            profiles.append(profile)

        destination = Path(destination_path)
        destination.parent.mkdir(parents=True, exist_ok=True)

        archive_entries: List[Dict] = []
        for profile in profiles:
            profile_root = f"profiles/{profile.id}"
            archive_entries.append(
                {"arcname": f"{profile_root}/metadata.json", "path": self.store.metadata_path(profile.id)}
            )

            details_payload = (
                self.profile_detail_service.export_payload(profile.id)
                if self.profile_detail_service
                else None
            )
            if details_payload is not None:
                archive_entries.append(
                    {
                        "arcname": f"{profile_root}/details.json",
                        "data": self._json_bytes(details_payload),
                    }
                )

            if bool(profile.is_locked):
                locked_entries = self.vault_service.export_locked_profile_entries(profile.id, master_key=master_key)
                registry_backup_bytes = locked_entries.get("registry_backup")
                if registry_backup_bytes is not None:
                    archive_entries.append(
                        {
                            "arcname": f"{profile_root}/registry_backup.json",
                            "data": registry_backup_bytes,
                        }
                    )
                for payload_entry in locked_entries.get("payload_files", []):
                    archive_entries.append(
                        {
                            "arcname": f"{profile_root}/payload/{payload_entry['relative_path']}",
                            "data": payload_entry["data"],
                        }
                    )
            else:
                registry_path = self.store.registry_backup_path(profile.id)
                if registry_path.exists():
                    archive_entries.append(
                        {"arcname": f"{profile_root}/registry_backup.json", "path": registry_path}
                    )

                payload_root = self.store.payload_path(profile.id)
                for file_path in sorted(payload_root.rglob("*")):
                    if file_path.is_file():
                        relative_payload_path = file_path.relative_to(payload_root).as_posix()
                        archive_entries.append(
                            {
                                "arcname": f"{profile_root}/payload/{relative_payload_path}",
                                "path": file_path,
                            }
                        )

        checksums: Dict[str, str] = {}
        total_uncompressed_bytes = 0
        for entry in archive_entries:
            arcname = entry["arcname"]
            if "path" in entry:
                source_path = entry["path"]
                checksums[arcname] = self._sha256(source_path)
                total_uncompressed_bytes += source_path.stat().st_size
            else:
                data_bytes = entry["data"]
                checksums[arcname] = self._sha256_bytes(data_bytes)
                total_uncompressed_bytes += len(data_bytes)

        manifest = self._build_export_manifest(checksums, profiles)
        manifest_bytes = self._json_bytes(manifest)
        if total_uncompressed_bytes + len(manifest_bytes) > self.MAX_ARCHIVE_BYTES:
            return False, self.CODE_ERROR_PACKAGE_TOO_LARGE, {}

        archive_bytes = io.BytesIO()
        with zipfile.ZipFile(archive_bytes, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for entry in archive_entries:
                if "path" in entry:
                    archive.write(entry["path"], entry["arcname"])
                else:
                    archive.writestr(entry["arcname"], entry["data"])
            archive.writestr("manifest.json", manifest_bytes)

        salt = os.urandom(16)
        key = self._derive_key(password, salt)
        nonce = os.urandom(self.NONCE_LENGTH)
        aad = json.dumps(
            {"format": self.PACKAGE_FORMAT, "schema_version": self.PACKAGE_SCHEMA_VERSION},
            sort_keys=True,
        ).encode("utf-8")
        encrypted_payload = AESGCM(key).encrypt(nonce, archive_bytes.getvalue(), aad)

        package_bytes = self._build_binary_package(
            salt=salt,
            nonce=nonce,
            aad=aad,
            ciphertext=encrypted_payload,
        )
        if len(package_bytes) > self.MAX_PACKAGE_BYTES:
            return False, self.CODE_ERROR_PACKAGE_TOO_LARGE, {}

        temp_destination = destination.with_suffix(destination.suffix + ".tmp")
        with open(temp_destination, "wb") as handle:
            handle.write(package_bytes)
        temp_destination.replace(destination)

        return True, self.CODE_SUCCESS_EXPORTED, {"count": len(profiles), "path": str(destination)}

    def import_profiles(
        self,
        package_path: str,
        password: str,
        conflict_strategy: str = "rename",
    ) -> Tuple[bool, str, Dict]:
        if not self._has_crypto():
            return False, self.CODE_ERROR_DEPENDENCY_MISSING, {}
        if not package_path:
            return False, self.CODE_ERROR_PACKAGE_REQUIRED, {}
        if not password:
            return False, self.CODE_ERROR_PASSWORD_REQUIRED, {}

        try:
            archive_bytes = self._decrypt_package(package_path, password)
        except InvalidTag:
            return False, self.CODE_ERROR_IMPORT_PASSWORD, {}
        except Exception:
            return False, self.CODE_ERROR_IMPORT_MANIFEST, {}

        imported_count = 0
        skipped_count = 0
        warnings: List[str] = []
        normalized_conflict_strategy = conflict_strategy if conflict_strategy in {"rename", "skip"} else "rename"

        try:
            archive = zipfile.ZipFile(io.BytesIO(archive_bytes), "r")
        except Exception:
            return False, self.CODE_ERROR_IMPORT_MANIFEST, {}

        with archive:
            try:
                member_map = self._collect_archive_members(archive)
            except Exception:
                return False, self.CODE_ERROR_IMPORT_MANIFEST, {}

            manifest_member = member_map.get("manifest.json")
            if manifest_member is None:
                return False, self.CODE_ERROR_IMPORT_MANIFEST, {}

            try:
                with archive.open(manifest_member, "r") as handle:
                    manifest = json.load(handle)
            except Exception:
                return False, self.CODE_ERROR_IMPORT_MANIFEST, {}

            if manifest.get("format") not in {self.LEGACY_PACKAGE_FORMAT, self.PACKAGE_FORMAT}:
                return False, self.CODE_ERROR_IMPORT_MANIFEST, {}

            checksums = manifest.get("checksums", {})
            for relative_path, expected_digest in checksums.items():
                relative_file_path = PurePosixPath(relative_path)
                if not self._is_safe_relative_path(relative_file_path):
                    return False, self.CODE_ERROR_IMPORT_MANIFEST, {}
                member = member_map.get(relative_file_path.as_posix())
                if member is None or self._sha256_archive_member(archive, member) != expected_digest:
                    return False, self.CODE_ERROR_IMPORT_MANIFEST, {}

            bundled_profiles = self._group_profile_members(member_map)
            if not bundled_profiles:
                return False, self.CODE_ERROR_IMPORT_MANIFEST, {}

            for bundle_profile_id, profile_members in bundled_profiles.items():
                metadata_member = profile_members.get("metadata.json")
                payload_members = {
                    relative_path: member
                    for relative_path, member in profile_members.items()
                    if PurePosixPath(relative_path).parts and PurePosixPath(relative_path).parts[0] == "payload"
                }
                if metadata_member is None or not payload_members:
                    skipped_count += 1
                    continue

                try:
                    with archive.open(metadata_member, "r") as handle:
                        metadata = json.load(handle)
                except Exception:
                    skipped_count += 1
                    continue

                imported_account_id = self._normalize_imported_account_id(metadata.get("account_id"))
                if imported_account_id and self.store.find_by_account_id(imported_account_id):
                    warnings.append(self.CODE_ERROR_IMPORT_ACCOUNT_CONFLICT)
                    skipped_count += 1
                    continue

                display_name = self._sanitize_import_display_name(metadata.get("display_name"))
                if self.store.display_name_exists(display_name):
                    if normalized_conflict_strategy == "skip":
                        skipped_count += 1
                        continue
                    display_name = self.store.make_unique_display_name(display_name)
                    if len(display_name) > NAME_MAX_LENGTH:
                        display_name = display_name[:NAME_MAX_LENGTH].rstrip()

                created_profile = self.store.create_profile(display_name, imported_account_id)
                try:
                    target_payload_root = self.store.payload_path(created_profile.id)
                    for relative_path, member in payload_members.items():
                        payload_relative_path = PurePosixPath(relative_path).relative_to("payload")
                        target_path = target_payload_root.joinpath(*payload_relative_path.parts)
                        target_path.parent.mkdir(parents=True, exist_ok=True)
                        with archive.open(member, "r") as source, open(target_path, "wb") as target:
                            shutil.copyfileobj(source, target)

                    self._write_sanitized_registry_backup(
                        self.store.registry_backup_path(created_profile.id),
                        imported_account_id,
                    )
                    self.store.update_profile_metadata(
                        created_profile.id,
                        account_id=imported_account_id,
                    )

                    imported_detail_payload = None
                    detail_member = profile_members.get("details.json")
                    if detail_member is not None:
                        try:
                            with archive.open(detail_member, "r") as handle:
                                imported_detail_payload = json.load(handle)
                        except Exception:
                            imported_detail_payload = None
                    if self.profile_detail_service:
                        self.profile_detail_service.import_detail(created_profile.id, imported_detail_payload)

                    profile = self.store.load_profile(created_profile.id)
                    profile.created_at = str(metadata.get("created_at") or profile.created_at)
                    profile.updated_at = str(metadata.get("updated_at") or profile.updated_at)
                    profile.last_synced_at = str(metadata.get("last_synced_at") or "").strip() or profile.last_synced_at
                    profile.last_used_at = str(metadata.get("last_used_at") or "").strip() or profile.last_used_at
                    profile.last_switched_at = str(metadata.get("last_switched_at") or "").strip() or profile.last_switched_at
                    self.store.save_metadata(profile)
                    imported_count += 1
                except Exception:
                    try:
                        self.store.delete_profile(created_profile.id)
                    except Exception:
                        shutil.rmtree(self.store.profile_dir(created_profile.id), ignore_errors=True)
                    skipped_count += 1

        result_code = self.CODE_SUCCESS_IMPORTED
        if self.CODE_ERROR_IMPORT_ACCOUNT_CONFLICT in warnings:
            result_code = self.CODE_ERROR_IMPORT_ACCOUNT_CONFLICT
        return True, result_code, {"imported": imported_count, "skipped": skipped_count}
