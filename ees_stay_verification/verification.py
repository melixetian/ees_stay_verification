from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .browser import BrowserSession
from .history import HistoryError, append_history
from .models import VerificationResponse
from .parser import parse_verification_response
from .paths import ApplicationPaths
from .profiles import UserProfile

ProgressCallback = Callable[[str], None]


@dataclass(frozen=True)
class VerificationResult:
    response: VerificationResponse
    full_response: dict[str, Any]
    history_path: Path
    previous_status: str | None
    current_status: str | None
    status_changed: bool
    history_error: str | None = None


class VerificationService:
    def __init__(
        self,
        paths: ApplicationPaths | None = None,
        *,
        captcha_timeout_seconds: int = 30 * 60,
        browser_close_delay_seconds: int = 5,
    ) -> None:
        self.paths = paths or ApplicationPaths.default()
        self.captcha_timeout_seconds = captcha_timeout_seconds
        self.browser_close_delay_seconds = browser_close_delay_seconds

    async def verify(
        self,
        profile: UserProfile,
        progress: ProgressCallback | None = None,
        *,
        browser_profile_dir: Path | None = None,
        history_path: Path | None = None,
        debug_dir: Path | None = None,
        headless: bool = False,
    ) -> VerificationResult:
        profile_id = str(profile.id)
        emit = progress or (lambda _message: None)
        resolved_browser_profile = browser_profile_dir or self.paths.browser_profile_dir(profile_id)
        resolved_history_path = history_path or self.paths.history_file(profile_id)
        resolved_debug_dir = debug_dir or self.paths.debug_profile_dir(profile_id)

        emit("Открываем браузер…")
        async with BrowserSession(
            user_data_dir=resolved_browser_profile,
            headless=headless,
            captcha_timeout_ms=self.captcha_timeout_seconds * 1000,
            debug_dir=resolved_debug_dir,
        ) as browser:
            emit("Загружаем страницу EES…")
            await browser.open_page()

            emit("Заполняем данные пользователя…")
            await browser.fill_form(profile.config)

            emit("Решите CAPTCHA в открывшемся браузере")
            await browser.wait_for_captcha_ready()

            emit("Отправляем форму…")
            full_response = await browser.submit_and_wait_for_response()
            response = parse_verification_response(full_response)

            emit("Результат получен. Закрываем браузер…")
            if self.browser_close_delay_seconds:
                await asyncio.sleep(self.browser_close_delay_seconds)

        history_error = None
        try:
            previous_status, current_status, changed = append_history(
                response,
                full_response,
                resolved_history_path,
            )
        except HistoryError as exc:
            previous_status = None
            current_status = (
                response.verification_status.verification_status
                if response.verification_status
                else None
            )
            changed = False
            history_error = str(exc)
        return VerificationResult(
            response=response,
            full_response=full_response,
            history_path=resolved_history_path,
            previous_status=previous_status,
            current_status=current_status,
            status_changed=changed,
            history_error=history_error,
        )
