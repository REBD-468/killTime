import json
from pathlib import Path

from minesweeper.core import BEGINNER, EXPERT, INTERMEDIATE, Difficulty
from minesweeper.persistence import (
    DARK_THEME,
    AppSettings,
    JsonAppRepository,
    application_data_directory,
    difficulty_key,
)


def test_missing_file_uses_defaults(tmp_path: Path) -> None:
    repository = JsonAppRepository(tmp_path / "settings.json")

    assert repository.load().settings == AppSettings()
    assert repository.all_best_times() == {}


def test_settings_round_trip_and_custom_difficulty_key(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    custom = Difficulty(12, 18, 35)
    repository = JsonAppRepository(path)

    repository.save_settings(AppSettings(custom, DARK_THEME, False))
    restored = JsonAppRepository(path).load()

    assert restored.settings == AppSettings(custom, DARK_THEME, False)
    assert difficulty_key(custom) == "custom:12x18:35"


def test_records_are_separate_and_only_faster_time_replaces(tmp_path: Path) -> None:
    repository = JsonAppRepository(tmp_path / "settings.json")

    assert repository.record_best_time(BEGINNER, 42)
    assert not repository.record_best_time(BEGINNER, 50)
    assert repository.record_best_time(BEGINNER, 31)
    assert repository.record_best_time(INTERMEDIATE, 80)
    assert repository.record_best_time(EXPERT, 125)
    assert not repository.record_best_time(EXPERT, 0)

    assert repository.best_time(BEGINNER) == 31
    assert repository.best_time(INTERMEDIATE) == 80
    assert repository.best_time(EXPERT) == 125


def test_invalid_json_and_invalid_values_recover_defaults(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text('{"schema_version": 1,', encoding="utf-8")
    assert JsonAppRepository(path).load().settings == AppSettings()

    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "settings": {
                    "difficulty": {"rows": 0, "columns": 9, "mines": 10, "name": "bad"},
                    "theme": "neon",
                    "sound_enabled": "yes",
                },
                "best_times": {"beginner": -1, "expert": 1000, "intermediate": 99},
            }
        ),
        encoding="utf-8",
    )
    restored = JsonAppRepository(path).load()

    assert restored.settings == AppSettings()
    assert restored.best_times == {"intermediate": 99}


def test_unsupported_custom_or_forged_classic_difficulty_recovers_beginner(
    tmp_path: Path,
) -> None:
    path = tmp_path / "settings.json"
    for difficulty in (
        {"rows": 2, "columns": 2, "mines": 1, "name": "custom"},
        {"rows": 9, "columns": 9, "mines": 11, "name": "beginner"},
    ):
        path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "settings": {
                        "difficulty": difficulty,
                        "theme": "classic",
                        "sound_enabled": True,
                    },
                }
            ),
            encoding="utf-8",
        )

        assert JsonAppRepository(path).load().settings.difficulty == BEGINNER


def test_unknown_schema_version_recovers_defaults(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text('{"schema_version": 999, "settings": {}}', encoding="utf-8")

    assert JsonAppRepository(path).load().settings == AppSettings()


def test_save_atomically_replaces_existing_file(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("old content", encoding="utf-8")

    JsonAppRepository(path).save_settings(AppSettings(theme=DARK_THEME))

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    assert payload["settings"]["theme"] == DARK_THEME
    assert list(tmp_path.glob("*.tmp")) == []


def test_application_data_directory_supports_test_override(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("MINESWEEPER_DATA_DIR", str(tmp_path))

    assert application_data_directory() == tmp_path
