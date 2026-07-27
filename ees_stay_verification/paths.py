from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_path

APP_NAME = "EES Stay Verification"
DATA_DIR_ENV = "EES_STAY_VERIFICATION_DATA_DIR"
LEGACY_CONFIG_DIR_ENV = "EES_STAY_VERIFICATION_LEGACY_CONFIG_DIR"


@dataclass(frozen=True)
class ApplicationPaths:
    root: Path

    @classmethod
    def default(cls) -> ApplicationPaths:
        custom_root = os.environ.get(DATA_DIR_ENV)
        root = Path(custom_root).expanduser() if custom_root else user_data_path(APP_NAME, appauthor=False)
        return cls(root=root)

    @property
    def profiles_file(self) -> Path:
        return self.root / "profiles.json"

    @property
    def configs_dir(self) -> Path:
        return self.root / "configs"

    @property
    def legacy_import_marker(self) -> Path:
        return self.root / ".legacy_configs_imported"

    @property
    def browser_profiles_dir(self) -> Path:
        return self.root / "browser_profiles"

    @property
    def history_dir(self) -> Path:
        return self.root / "history"

    @property
    def debug_dir(self) -> Path:
        return self.root / "debug"

    def browser_profile_dir(self, profile_id: str) -> Path:
        return self.browser_profiles_dir / profile_id

    def history_file(self, profile_id: str) -> Path:
        return self.history_dir / f"{profile_id}.json"

    def debug_profile_dir(self, profile_id: str) -> Path:
        return self.debug_dir / profile_id

    def ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.configs_dir.mkdir(parents=True, exist_ok=True)
        self.browser_profiles_dir.mkdir(parents=True, exist_ok=True)
        self.history_dir.mkdir(parents=True, exist_ok=True)
        self.debug_dir.mkdir(parents=True, exist_ok=True)

    def remove_runtime_data(self, profile_id: str) -> None:
        browser_profile = self.browser_profile_dir(profile_id)
        history_file = self.history_file(profile_id)
        debug_dir = self.debug_profile_dir(profile_id)

        if browser_profile.exists():
            shutil.rmtree(browser_profile)
        if history_file.exists():
            history_file.unlink()
        if debug_dir.exists():
            shutil.rmtree(debug_dir)


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def legacy_config_directories() -> list[Path]:
    candidates: list[Path] = []
    custom_dir = os.environ.get(LEGACY_CONFIG_DIR_ENV)
    if custom_dir:
        candidates.append(Path(custom_dir).expanduser())

    candidates.extend([Path.cwd() / "configs", project_root() / "configs"])
    if getattr(sys, "frozen", False):
        executable_path = Path(sys.executable).resolve()
        candidates.extend(parent / "configs" for parent in executable_path.parents)

    unique_directories: list[Path] = []
    seen: set[Path] = set()
    for candidate in candidates:
        resolved_candidate = candidate.resolve()
        if resolved_candidate in seen or not resolved_candidate.is_dir():
            continue
        seen.add(resolved_candidate)
        unique_directories.append(resolved_candidate)
    return unique_directories
