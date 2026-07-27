from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DEFAULT_CONFIG_PATH = Path("config.json")


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=80)
    document_type: str = Field(min_length=1)
    passport_number: str = Field(min_length=1)
    issuing_country: str = Field(min_length=2)
    member_state: str = Field(min_length=2)
    entry_date: date
    exit_date: date

    @field_validator(
        "name",
        "document_type",
        "passport_number",
        "issuing_country",
        "member_state",
        mode="before",
    )
    @classmethod
    def normalize_string(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @model_validator(mode="after")
    def validate_dates(self) -> AppConfig:
        if self.exit_date < self.entry_date:
            raise ValueError("Exit date cannot be earlier than entry date.")
        return self


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> AppConfig:
    if not path.exists():
        raise FileNotFoundError(f"Config file was not found: {path}")

    try:
        raw_config = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Config file is not valid JSON: {path}") from exc

    return AppConfig.model_validate(raw_config)
