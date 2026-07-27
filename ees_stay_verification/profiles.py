from __future__ import annotations

import json
import re
import shutil
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from unidecode import unidecode

from .config import AppConfig, load_config
from .paths import ApplicationPaths, legacy_config_directories

PROFILE_ID_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
IGNORED_CONFIG_NAMES = {"config.json", "example.json"}


class ProfileStoreError(Exception):
    pass


class UserProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(default="", pattern=PROFILE_ID_PATTERN)
    config: AppConfig

    @property
    def name(self) -> str:
        return self.config.name or self.id.replace("-", " ").title()

    def with_changes(self, *, name: str, config: AppConfig) -> UserProfile:
        return self.model_copy(
            update={
                "config": config.model_copy(update={"name": name.strip()}),
            }
        )


class ProfileRepository:
    def __init__(self, paths: ApplicationPaths | None = None) -> None:
        self.paths = paths or ApplicationPaths.default()
        self.paths.ensure()
        self._migrate_profiles_file()

    def list(self) -> list[UserProfile]:
        profiles: list[UserProfile] = []
        for config_path in sorted(self.paths.configs_dir.glob("*.json")):
            try:
                config = load_config(config_path)
            except (FileNotFoundError, ValueError, ValidationError) as exc:
                raise ProfileStoreError(
                    f"Не удалось прочитать конфиг {config_path.name}: {exc}"
                ) from exc

            display_name = config.name or config_path.stem.replace("-", " ").title()
            try:
                profiles.append(
                    UserProfile(
                        id=config_path.stem,
                        config=config.model_copy(update={"name": display_name}),
                    )
                )
            except ValidationError as exc:
                raise ProfileStoreError(
                    f"Имя файла {config_path.name} должно содержать только "
                    "строчные латинские буквы, цифры и дефисы."
                ) from exc
        return sorted(profiles, key=lambda profile: profile.name.casefold())

    def save(self, profile: UserProfile) -> UserProfile:
        profiles = self.list()
        self._ensure_unique_name(profile, profiles)

        profile_id = profile.id or unique_profile_id(
            profile.name,
            {current.id for current in profiles},
        )
        saved_profile = profile.model_copy(
            update={
                "id": profile_id,
                "config": profile.config.model_copy(update={"name": profile.name.strip()}),
            }
        )
        self._write_config(saved_profile)
        return saved_profile

    def delete(self, profile_id: str) -> None:
        config_path = self.paths.configs_dir / f"{profile_id}.json"
        if not config_path.exists():
            raise ProfileStoreError("Пользователь уже удалён или не найден.")

        config_path.unlink()
        self.paths.remove_runtime_data(profile_id)

    def import_legacy_configs(self, configs_dir: Path | None = None) -> int:
        if configs_dir is None and self.paths.legacy_import_marker.exists():
            return 0

        source_directories = [configs_dir] if configs_dir is not None else legacy_config_directories()
        source_directories = [directory for directory in source_directories if directory.is_dir()]
        if not source_directories:
            return 0

        profiles = self.list()
        existing_ids = {profile.id for profile in profiles}
        existing_names = {profile.name.casefold() for profile in profiles}
        imported = 0

        for source_dir in source_directories:
            for config_path in sorted(source_dir.glob("*.json")):
                if config_path.name in IGNORED_CONFIG_NAMES:
                    continue

                try:
                    config = load_config(config_path)
                except (FileNotFoundError, ValueError, ValidationError):
                    continue

                display_name = config.name or config_path.stem.replace("-", " ").title()
                profile_id = slugify(config_path.stem)
                if profile_id in existing_ids or display_name.casefold() in existing_names:
                    continue

                profile = UserProfile(
                    id=profile_id,
                    config=config.model_copy(update={"name": display_name}),
                )
                self._write_config(profile)
                existing_ids.add(profile_id)
                existing_names.add(display_name.casefold())
                imported += 1

        if configs_dir is None:
            self.paths.legacy_import_marker.touch()
        return imported

    def _migrate_profiles_file(self) -> None:
        legacy_path = self.paths.profiles_file
        if not legacy_path.exists():
            return

        try:
            raw_profiles = json.loads(legacy_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProfileStoreError(f"Не удалось мигрировать profiles.json: {exc}") from exc
        if not isinstance(raw_profiles, list):
            raise ProfileStoreError("Не удалось мигрировать profiles.json: неверный формат.")

        existing_profiles = self.list()
        used_ids = {profile.id for profile in existing_profiles}
        used_names = {profile.name.casefold() for profile in existing_profiles}

        try:
            for raw_profile in raw_profiles:
                if not isinstance(raw_profile, dict):
                    raise ValueError("профиль должен быть JSON-объектом")
                raw_config = raw_profile.get("config")
                raw_name = raw_profile.get("name")
                old_id = str(raw_profile.get("id", ""))
                if not isinstance(raw_config, dict) or not isinstance(raw_name, str):
                    raise ValueError("в профиле отсутствуют name или config")

                config = AppConfig.model_validate({**raw_config, "name": raw_name})
                if raw_name.casefold() in used_names:
                    existing = next(
                        profile
                        for profile in existing_profiles
                        if profile.name.casefold() == raw_name.casefold()
                    )
                    self._move_runtime_data(old_id, existing.id)
                    continue

                profile_id = unique_profile_id(raw_name, used_ids)
                profile = UserProfile(id=profile_id, config=config)
                self._write_config(profile)
                self._move_runtime_data(old_id, profile_id)
                existing_profiles.append(profile)
                used_ids.add(profile_id)
                used_names.add(raw_name.casefold())
        except (OSError, ValueError, ValidationError) as exc:
            raise ProfileStoreError(f"Не удалось мигрировать profiles.json: {exc}") from exc

        legacy_path.unlink()

    def _move_runtime_data(self, old_id: str, profile_id: str) -> None:
        if not old_id or old_id == profile_id:
            return

        path_pairs = [
            (
                self.paths.browser_profile_dir(old_id),
                self.paths.browser_profile_dir(profile_id),
            ),
            (
                self.paths.history_file(old_id),
                self.paths.history_file(profile_id),
            ),
            (
                self.paths.debug_profile_dir(old_id),
                self.paths.debug_profile_dir(profile_id),
            ),
        ]
        for source, destination in path_pairs:
            if source.exists() and not destination.exists():
                shutil.move(str(source), str(destination))

    def _write_config(self, profile: UserProfile) -> None:
        config_path = self.paths.configs_dir / f"{profile.id}.json"
        temporary_path = config_path.with_suffix(".tmp")
        try:
            temporary_path.write_text(
                json.dumps(
                    profile.config.model_dump(mode="json"),
                    ensure_ascii=False,
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            temporary_path.replace(config_path)
        except OSError as exc:
            raise ProfileStoreError(f"Не удалось сохранить пользователя: {exc}") from exc

    @staticmethod
    def _ensure_unique_name(profile: UserProfile, profiles: list[UserProfile]) -> None:
        normalized_name = profile.name.strip().casefold()
        if not normalized_name:
            raise ProfileStoreError("Введите имя пользователя.")

        duplicate = next(
            (
                current
                for current in profiles
                if current.id != profile.id and current.name.casefold() == normalized_name
            ),
            None,
        )
        if duplicate is not None:
            raise ProfileStoreError(f"Пользователь «{profile.name.strip()}» уже существует.")


def slugify(value: str) -> str:
    ascii_value = unidecode(value).lower().replace("'", "")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_value).strip("-")
    return slug or "user"


def unique_profile_id(name: str, existing_ids: set[str]) -> str:
    base_id = slugify(name)
    if base_id not in existing_ids:
        return base_id

    suffix = 2
    while f"{base_id}-{suffix}" in existing_ids:
        suffix += 1
    return f"{base_id}-{suffix}"


def create_profile(
    *,
    name: str,
    document_type: str,
    passport_number: str,
    issuing_country: str,
    member_state: str,
    entry_date: date,
    exit_date: date,
) -> UserProfile:
    return UserProfile(
        config=AppConfig(
            name=name.strip(),
            document_type=document_type,
            passport_number=passport_number,
            issuing_country=issuing_country,
            member_state=member_state,
            entry_date=entry_date,
            exit_date=exit_date,
        ),
    )
