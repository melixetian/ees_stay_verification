from __future__ import annotations

import os
import re
import sys
from collections.abc import Awaitable
from datetime import date
from pathlib import Path
from typing import Any

from playwright.async_api import BrowserContext
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Locator, Page, Playwright
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright

from .config import AppConfig

if getattr(sys, "frozen", False):
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "0")

EES_PAGE_URL = "https://travel-europe.europa.eu/en/ees/check-how-long-you-can-stay"
STAY_VERIFICATION_API_PATH = "/api/tcn/stay-verification"
DEFAULT_USER_DATA_DIR = Path("user_data")
DEFAULT_DEBUG_DIR = Path("debug")

FORM_TIMEOUT_MS = 90_000
CAPTCHA_TIMEOUT_MS = 30 * 60_000
API_TIMEOUT_MS = 120_000


class BrowserAutomationError(Exception):
    pass


class BrowserSession:
    def __init__(
        self,
        user_data_dir: Path = DEFAULT_USER_DATA_DIR,
        headless: bool = False,
        captcha_timeout_ms: int = CAPTCHA_TIMEOUT_MS,
        debug_dir: Path = DEFAULT_DEBUG_DIR,
    ) -> None:
        self.user_data_dir = user_data_dir
        self.headless = headless
        self.captcha_timeout_ms = captcha_timeout_ms
        self.debug_dir = debug_dir
        self._playwright: Playwright | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._submit_button: Locator | None = None

    async def __aenter__(self) -> BrowserSession:
        self.user_data_dir.mkdir(parents=True, exist_ok=True)
        try:
            self._playwright = await async_playwright().start()
            self._context = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.user_data_dir),
                headless=self.headless,
                viewport={"width": 1440, "height": 1000},
            )
            self._page = self._context.pages[0] if self._context.pages else await self._context.new_page()
            return self
        except PlaywrightError as exc:
            await self.close()
            raise BrowserAutomationError(f"Could not launch Chromium: {exc}") from exc

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
        await self.close()

    async def close(self) -> None:
        if self._context is not None:
            await self._context.close()
            self._context = None
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None

    @property
    def page(self) -> Page:
        if self._page is None:
            raise BrowserAutomationError("Browser page is not available.")
        return self._page

    async def open_page(self, url: str = EES_PAGE_URL) -> None:
        try:
            await self.page.goto(url, wait_until="domcontentloaded", timeout=FORM_TIMEOUT_MS)
            await self.page.wait_for_load_state("networkidle", timeout=FORM_TIMEOUT_MS)
            await self._dismiss_cookie_banner()
            await self._wait_for_form()
        except PlaywrightTimeoutError as exc:
            await self.save_debug_artifacts()
            raise BrowserAutomationError(f"Timed out while loading EES page: {url}") from exc
        except PlaywrightError as exc:
            await self.save_debug_artifacts()
            raise BrowserAutomationError(f"Could not open EES page: {exc}") from exc

    async def fill_form(self, config: AppConfig) -> None:
        try:
            await self._run_fill_step(
                "document type",
                self._select_value("document type", "documentType", config.document_type),
            )
            await self._run_fill_step(
                "passport number",
                self._fill_passport_number(config.passport_number),
            )
            await self._run_fill_step(
                "issuing country",
                self._select_value("issuing country", "issuingCountry", config.issuing_country),
            )
            await self._run_fill_step(
                "entry date",
                self._fill_date_by_name("travel.entryDate", config.entry_date),
            )
            await self._run_fill_step(
                "exit date",
                self._fill_date_by_name("travel.exitDate", config.exit_date),
            )
            await self._run_fill_step(
                "member state",
                self._select_value("member state", "memberStateOfEntry", config.member_state),
            )
        except BrowserAutomationError:
            await self.save_debug_artifacts()
            raise

    async def wait_for_captcha_ready(self) -> None:
        submit_button = self.page.locator("[data-testid='verification-form-submit']").first
        try:
            await submit_button.wait_for(state="visible", timeout=FORM_TIMEOUT_MS)
            button_handle = await submit_button.element_handle(timeout=FORM_TIMEOUT_MS)
            if button_handle is None:
                raise BrowserAutomationError("Submit button was not found.")

            await self.page.wait_for_function(
                """
                (button) => {
                    const ariaDisabled = button.getAttribute("aria-disabled");
                    const className = String(button.className || "");
                    return !button.disabled
                        && ariaDisabled !== "true"
                        && !className.toLowerCase().includes("disabled");
                }
                """,
                arg=button_handle,
                timeout=self.captcha_timeout_ms,
            )
            self._submit_button = submit_button
        except PlaywrightTimeoutError as exc:
            await self.save_debug_artifacts()
            raise BrowserAutomationError("Timed out waiting for the CAPTCHA to be completed.") from exc
        except PlaywrightError as exc:
            await self.save_debug_artifacts()
            raise BrowserAutomationError(f"Browser was closed or became unavailable: {exc}") from exc

    async def submit_and_wait_for_response(self) -> dict[str, Any]:
        submit_locator = self.page.locator("[data-testid='verification-form-submit']").first
        submit_button = self._submit_button or submit_locator

        try:
            async with self.page.expect_response(
                lambda response: STAY_VERIFICATION_API_PATH in response.url
                and response.request.method.upper() == "POST",
                timeout=API_TIMEOUT_MS,
            ) as response_info:
                await submit_button.click(timeout=FORM_TIMEOUT_MS)

            response = await response_info.value
            payload = await response.json()
            if not isinstance(payload, dict):
                raise BrowserAutomationError("API response JSON is not an object.")
            return payload
        except PlaywrightTimeoutError as exc:
            await self.save_debug_artifacts()
            raise BrowserAutomationError("Timed out waiting for the stay verification API response.") from exc
        except PlaywrightError as exc:
            await self.save_debug_artifacts()
            raise BrowserAutomationError(f"Network or browser error while reading API response: {exc}") from exc

    async def save_debug_artifacts(self, debug_dir: Path | None = None) -> None:
        debug_dir = debug_dir or self.debug_dir
        debug_dir.mkdir(parents=True, exist_ok=True)
        try:
            await self.page.screenshot(path=str(debug_dir / "last_error.png"), full_page=True)
        except PlaywrightError:
            pass
        try:
            html = await self.page.content()
            (debug_dir / "last_error.html").write_text(html, encoding="utf-8")
        except PlaywrightError:
            pass

    async def _run_fill_step(self, name: str, action: Awaitable[None]) -> None:
        try:
            await action
        except BrowserAutomationError as exc:
            raise BrowserAutomationError(f"Could not fill {name}: {exc}") from exc
        except PlaywrightTimeoutError as exc:
            raise BrowserAutomationError(f"Timed out while filling {name}.") from exc
        except PlaywrightError as exc:
            raise BrowserAutomationError(f"Could not fill {name}: {exc}") from exc

    async def _wait_for_form(self) -> None:
        markers = [
            self.page.locator("[data-testid='verification-document-type']").first,
            self.page.locator("[data-testid='verification-travel-document']").first,
            self.page.locator("[data-testid='verification-form-submit']").first,
        ]

        for marker in markers:
            try:
                await marker.wait_for(state="visible", timeout=FORM_TIMEOUT_MS)
                return
            except PlaywrightError:
                continue

        raise BrowserAutomationError("EES form did not appear on the page.")

    async def _select_value(self, field_name: str, element_id: str, value: str) -> None:
        selector = f"select#{element_id}"
        field = self.page.locator(selector).first
        if not await _is_visible(field):
            raise BrowserAutomationError(f"{field_name} select was not found with selector {selector}.")

        normalized_value = value.strip().upper()
        try:
            await field.select_option(value=normalized_value, timeout=FORM_TIMEOUT_MS)
        except PlaywrightError as exc:
            options = await field.locator("option").evaluate_all(
                "(options) => options.map((option) => `${option.value}:${option.textContent.trim()}`)"
            )
            raise BrowserAutomationError(
                f"could not select value {normalized_value}. Available options include: {options[:20]}"
            ) from exc

    async def _fill_date_by_name(self, name: str, value: date) -> None:
        field = self.page.locator(f"input[name='{name}']").first
        if not await _is_visible(field):
            raise BrowserAutomationError(f"date input was not found by name {name}.")

        await _fill_input(field, _format_date_for_ui(value))
        await field.press("Tab", timeout=FORM_TIMEOUT_MS)

    async def _dismiss_cookie_banner(self) -> None:
        button_names = [
            "Accept all cookies",
            "Accept all",
            "Accept",
            "Only essential cookies",
            "Reject all",
        ]

        for name in button_names:
            button = self.page.get_by_role("button", name=re.compile(re.escape(name), re.IGNORECASE)).first
            try:
                if await button.is_visible(timeout=800):
                    await button.click(timeout=1_000)
                    return
            except PlaywrightError:
                continue

    async def _fill_date(self, label_patterns: list[str], fallback_index: int, value: date) -> None:
        candidates: list[Locator] = []
        for pattern in label_patterns:
            candidates.append(self.page.get_by_label(re.compile(pattern, re.IGNORECASE)).first)

        date_inputs = self.page.locator("input[placeholder='DD-MM-YYYY']")
        if await date_inputs.count() > fallback_index:
            candidates.append(date_inputs.nth(fallback_index))

        for field in candidates:
            if await _can_fill(field):
                await _fill_input(field, _format_date_for_ui(value))
                await field.press("Tab", timeout=FORM_TIMEOUT_MS)
                return

        raise BrowserAutomationError("date input was not found.")

    async def _fill_passport_number(self, passport_number: str) -> None:
        direct_field = self.page.locator("[data-testid='verification-travel-document']").first
        if await _can_fill(direct_field):
            await _fill_input(direct_field, passport_number)
            return

        label_patterns = [
            r"number\s+of\s+travel\s+document",
            r"travel\s+document\s+number",
            r"document\s+number",
            r"passport\s+number",
        ]

        for pattern in label_patterns:
            field = self.page.get_by_label(re.compile(pattern, re.IGNORECASE)).first
            if await _can_fill(field):
                await _fill_input(field, passport_number)
                return

        inputs = self.page.locator("input")
        for index in range(await inputs.count()):
            field = inputs.nth(index)
            input_type = (await field.get_attribute("type") or "text").lower()
            placeholder = await field.get_attribute("placeholder")
            if input_type in {"hidden", "submit", "button"} or placeholder == "DD-MM-YYYY":
                continue
            if await _can_fill(field):
                await _fill_input(field, passport_number)
                return

        raise BrowserAutomationError("passport number input was not found.")

    async def _select_by_meaning(
        self,
        label_patterns: list[str],
        option_candidates: list[str],
        fallback_index: int,
    ) -> None:
        if await self._try_native_select(label_patterns, option_candidates, fallback_index):
            return

        for control in await self._find_combobox_controls(label_patterns, fallback_index):
            if await self._try_open_and_select_option(control, option_candidates):
                return

        raise BrowserAutomationError(
            f"matching control or option was not found. Tried options: {', '.join(option_candidates)}"
        )

    async def _try_native_select(
        self,
        label_patterns: list[str],
        option_candidates: list[str],
        fallback_index: int,
    ) -> bool:
        selects: list[Locator] = []
        for pattern in label_patterns:
            selects.append(self.page.get_by_label(re.compile(pattern, re.IGNORECASE)).first)

        all_selects = self.page.locator("select")
        if await all_selects.count() > fallback_index:
            selects.append(all_selects.nth(fallback_index))

        for select in selects:
            if not await _is_visible(select):
                continue
            for option in option_candidates:
                for mode in ("value", "label"):
                    try:
                        await select.select_option(**{mode: option}, timeout=1_500)
                        return True
                    except PlaywrightError:
                        continue
        return False

    async def _find_combobox_controls(self, label_patterns: list[str], fallback_index: int) -> list[Locator]:
        controls: list[Locator] = []
        for pattern in label_patterns:
            controls.append(self.page.get_by_label(re.compile(pattern, re.IGNORECASE)).first)

        comboboxes = self.page.get_by_role("combobox")
        if await comboboxes.count() > fallback_index:
            controls.append(comboboxes.nth(fallback_index))

        generic_controls = self.page.locator(
            "[role='combobox'], .mat-mdc-select, .mat-select, ng-select, button:has-text('Select')"
        )
        if await generic_controls.count() > fallback_index:
            controls.append(generic_controls.nth(fallback_index))

        return controls

    async def _try_open_and_select_option(self, control: Locator, option_candidates: list[str]) -> bool:
        if not await _is_visible(control):
            return False

        try:
            await control.scroll_into_view_if_needed(timeout=FORM_TIMEOUT_MS)
            await control.click(timeout=FORM_TIMEOUT_MS)
        except PlaywrightError:
            return False

        for option in option_candidates:
            option_patterns = [
                re.compile(rf"^{re.escape(option)}$", re.IGNORECASE),
                re.compile(re.escape(option), re.IGNORECASE),
            ]
            for pattern in option_patterns:
                option_locators = [
                    self.page.get_by_role("option", name=pattern).first,
                    self.page.locator(".mat-mdc-option, .mat-option, [role='option']").filter(has_text=pattern).first,
                    self.page.get_by_text(pattern).first,
                ]
                for option_locator in option_locators:
                    if await _is_visible(option_locator):
                        await option_locator.click(timeout=FORM_TIMEOUT_MS)
                        return True

        await self.page.keyboard.press("Escape")
        return False


def _format_date_for_ui(value: date) -> str:
    return value.strftime("%d-%m-%Y")


def _option_candidates(value: str, label_map: dict[str, str]) -> list[str]:
    normalized = value.strip()
    upper_value = normalized.upper()
    candidates = [normalized, upper_value]
    label = label_map.get(upper_value)
    if label is not None:
        candidates.append(label)
        candidates.append(f"{label} ({upper_value})")
        candidates.append(f"{upper_value} - {label}")
    return list(dict.fromkeys(candidates))


async def _fill_input(locator: Locator, value: str) -> None:
    await locator.scroll_into_view_if_needed(timeout=FORM_TIMEOUT_MS)
    try:
        await locator.fill(value, timeout=3_000)
    except PlaywrightError:
        handle = await locator.element_handle(timeout=FORM_TIMEOUT_MS)
        if handle is None:
            raise BrowserAutomationError("input element handle was not available.")
        await handle.evaluate(
            """
            (element, nextValue) => {
                const prototype = Object.getPrototypeOf(element);
                const descriptor = Object.getOwnPropertyDescriptor(prototype, "value");
                if (descriptor && descriptor.set) {
                    descriptor.set.call(element, nextValue);
                } else {
                    element.value = nextValue;
                }
                element.dispatchEvent(new Event("input", { bubbles: true }));
                element.dispatchEvent(new Event("change", { bubbles: true }));
                element.dispatchEvent(new Event("blur", { bubbles: true }));
            }
            """,
            value,
        )


async def _is_visible(locator: Locator) -> bool:
    try:
        return await locator.is_visible(timeout=1_000)
    except PlaywrightError:
        return False


async def _can_fill(locator: Locator) -> bool:
    try:
        return await locator.is_visible(timeout=1_000) and await locator.is_enabled(timeout=1_000)
    except PlaywrightError:
        return False
