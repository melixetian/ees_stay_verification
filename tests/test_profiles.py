from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from ees_stay_verification.paths import ApplicationPaths
from ees_stay_verification.profiles import (
    ProfileRepository,
    ProfileStoreError,
    create_profile,
    slugify,
)


def sample_profile(name: str = "Анна"):
    return create_profile(
        name=name,
        document_type="P",
        passport_number="123456789",
        issuing_country="RUS",
        member_state="ITA",
        entry_date=date(2026, 8, 7),
        exit_date=date(2026, 8, 24),
    )


class ProfileRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.paths = ApplicationPaths(Path(self.temporary_directory.name) / "data")
        self.repository = ProfileRepository(self.paths)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_create_update_and_delete_profile(self) -> None:
        profile = self.repository.save(sample_profile())
        self.assertEqual([profile], self.repository.list())

        updated = self.repository.save(
            profile.with_changes(name="Анна П.", config=profile.config)
        )
        self.assertEqual("Анна П.", self.repository.list()[0].name)

        browser_file = self.paths.browser_profile_dir(str(updated.id)) / "Cookies"
        browser_file.parent.mkdir(parents=True)
        browser_file.write_text("test", encoding="utf-8")
        history_file = self.paths.history_file(str(updated.id))
        history_file.write_text("[]", encoding="utf-8")

        self.repository.delete(updated.id)
        self.assertEqual([], self.repository.list())
        self.assertFalse(browser_file.parent.exists())
        self.assertFalse(history_file.exists())

    def test_duplicate_names_are_rejected_case_insensitively(self) -> None:
        self.repository.save(sample_profile("Anna"))
        with self.assertRaises(ProfileStoreError):
            self.repository.save(sample_profile("anna"))

    def test_slug_is_lowercase_latin_and_gets_unique_suffix(self) -> None:
        first = self.repository.save(sample_profile("Анна"))
        second = self.repository.save(sample_profile("Анна Мария"))
        collision = self.repository.save(sample_profile("Anna"))

        self.assertEqual("anna", first.id)
        self.assertEqual("anna-mariia", second.id)
        self.assertEqual("anna-2", collision.id)
        self.assertEqual("tigran-petrosyan", slugify("Տիգրան Պետրոսյան"))
        self.assertEqual("testovyi-polzovatel", slugify("Тестовый пользователь"))

    def test_legacy_configs_are_imported_only_into_empty_store(self) -> None:
        configs_dir = Path(self.temporary_directory.name) / "configs"
        configs_dir.mkdir()
        payload = {
            "document_type": "P",
            "passport_number": "123456789",
            "issuing_country": "RUS",
            "member_state": "ITA",
            "entry_date": "2026-08-07",
            "exit_date": "2026-08-24",
        }
        (configs_dir / "ann.json").write_text(json.dumps(payload), encoding="utf-8")
        (configs_dir / "example.json").write_text(json.dumps(payload), encoding="utf-8")
        (configs_dir / "config.json").write_text(json.dumps(payload), encoding="utf-8")

        self.assertEqual(1, self.repository.import_legacy_configs(configs_dir))
        self.assertEqual(["Ann"], [profile.name for profile in self.repository.list()])
        self.assertEqual(0, self.repository.import_legacy_configs(configs_dir))

    def test_legacy_configs_are_added_to_existing_profiles(self) -> None:
        self.repository.save(sample_profile("Existing"))
        configs_dir = Path(self.temporary_directory.name) / "configs"
        configs_dir.mkdir()
        payload = {
            "document_type": "P",
            "passport_number": "987654321",
            "issuing_country": "ARM",
            "member_state": "FRA",
            "entry_date": "2026-09-01",
            "exit_date": "2026-09-10",
        }
        (configs_dir / "narek.json").write_text(json.dumps(payload), encoding="utf-8")

        self.assertEqual(1, self.repository.import_legacy_configs(configs_dir))
        self.assertEqual(
            ["Existing", "Narek"],
            [profile.name for profile in self.repository.list()],
        )

    def test_profiles_json_is_migrated_to_individual_configs(self) -> None:
        legacy_paths = ApplicationPaths(Path(self.temporary_directory.name) / "legacy-data")
        legacy_paths.ensure()
        old_id = "c8879b19-2fd2-4f25-9f35-66ff50840c06"
        legacy_payload = [
            {
                "id": old_id,
                "name": "Анна",
                "config": {
                    "document_type": "P",
                    "passport_number": "123456789",
                    "issuing_country": "RUS",
                    "member_state": "ITA",
                    "entry_date": "2026-08-07",
                    "exit_date": "2026-08-24",
                },
                "created_at": "2026-07-27T12:00:00Z",
                "updated_at": "2026-07-27T12:00:00Z",
            }
        ]
        legacy_paths.profiles_file.write_text(
            json.dumps(legacy_payload),
            encoding="utf-8",
        )
        old_history = legacy_paths.history_file(old_id)
        old_history.write_text("[]", encoding="utf-8")

        repository = ProfileRepository(legacy_paths)

        self.assertFalse(legacy_paths.profiles_file.exists())
        self.assertTrue((legacy_paths.configs_dir / "anna.json").exists())
        self.assertEqual(["Анна"], [profile.name for profile in repository.list()])
        self.assertFalse(old_history.exists())
        self.assertTrue(legacy_paths.history_file("anna").exists())


if __name__ == "__main__":
    unittest.main()
