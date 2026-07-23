from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import VerificationResponse
from .parser import remaining_days_on_entry, remaining_days_on_exit, verification_status_value

DEFAULT_HISTORY_PATH = Path("history.json")


class HistoryError(Exception):
    pass


def load_history(path: Path = DEFAULT_HISTORY_PATH) -> list[dict[str, Any]]:
    if not path.exists():
        return []

    try:
        history = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HistoryError(f"History file is not valid JSON: {path}") from exc

    if not isinstance(history, list):
        raise HistoryError(f"History file must contain a JSON list: {path}")

    return history


def append_history(
    response: VerificationResponse,
    full_response: dict[str, Any],
    path: Path = DEFAULT_HISTORY_PATH,
) -> tuple[str | None, str | None, bool]:
    history = load_history(path)
    previous_status = _last_status(history)
    current_status = verification_status_value(response)

    history.append(
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "verification_status": current_status,
            "remaining_days_on_entry": remaining_days_on_entry(response),
            "remaining_days_on_exit": remaining_days_on_exit(response),
            "full_response": full_response,
        }
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return previous_status, current_status, previous_status is not None and previous_status != current_status


def _last_status(history: list[dict[str, Any]]) -> str | None:
    if not history:
        return None

    last_entry = history[-1]
    if not isinstance(last_entry, dict):
        return None

    status = last_entry.get("verification_status")
    return status if isinstance(status, str) else None
