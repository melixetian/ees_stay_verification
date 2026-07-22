from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check EU EES stay verification with manual CAPTCHA.")
    parser.add_argument("--config", type=Path, default=Path("config.json"))
    parser.add_argument("--history", type=Path, default=Path("history.json"))
    parser.add_argument("--profile", type=Path, default=Path("user_data"))
    parser.add_argument("--captcha-timeout", type=int, default=1800, help="Seconds to wait for CAPTCHA.")
    parser.add_argument("--headless", action="store_true", help="Not useful when CAPTCHA must be solved manually.")
    return parser.parse_args()


async def run() -> int:
    args = parse_args()

    try:
        from parser import format_summary, parse_verification_response

        from pydantic import ValidationError
        from rich.console import Console
        from rich.panel import Panel

        from browser import BrowserAutomationError
        from config import load_config
        from history import HistoryError, append_history
    except ModuleNotFoundError as exc:
        print(f"Missing dependency: {exc.name}")
        print("Install dependencies:")
        print("  python3 -m pip install -r requirements.txt")
        print("  python3 -m playwright install chromium")
        return 1

    console = Console()

    try:
        config = load_config(args.config)
    except (FileNotFoundError, ValueError, ValidationError) as exc:
        console.print(f"[red]Configuration error:[/red] {exc}")
        return 1

    try:
        full_response = await run_browser_flow(console, config, args)
        response = parse_verification_response(full_response)
    except BrowserAutomationError as exc:
        console.print(f"[red]Browser automation error:[/red] {exc}")
        return 1
    except ValidationError as exc:
        console.print(f"[red]Unexpected API response structure:[/red] {exc}")
        return 1

    console.print()
    console.print(Panel(format_summary(response), title="EES Verification Result", expand=False))

    try:
        previous_status, current_status, changed = append_history(response, full_response, args.history)
    except HistoryError as exc:
        console.print(f"[yellow]Could not save history:[/yellow] {exc}")
        return 0

    if changed:
        console.print()
        console.print("====================================")
        console.print("[bold red]STATUS CHANGED[/bold red]")
        console.print(f"Previous: {previous_status}")
        console.print(f"Current: {current_status}")
        console.print("====================================")

    console.print(f"\nHistory saved to {args.history}")
    return 0


async def run_browser_flow(console: Any, config: Any, args: argparse.Namespace) -> dict[str, object]:
    from browser import BrowserSession

    console.print("Opening browser...")
    async with BrowserSession(
        user_data_dir=args.profile,
        headless=args.headless,
        captcha_timeout_ms=args.captcha_timeout * 1000,
    ) as browser:
        console.print("Loading page...")
        await browser.open_page()

        console.print("Filling form...")
        await browser.fill_form(config)

        console.print(f"Waiting for CAPTCHA... ({args.captcha_timeout // 60} minutes timeout)")
        await browser.wait_for_captcha_ready()

        console.print("Submitting...")
        console.print("Waiting for API response...")
        full_response = await browser.submit_and_wait_for_response()

        console.print("Result received. Closing browser in 5 seconds...")
        await asyncio.sleep(5)
        return full_response


def main() -> int:
    return asyncio.run(run())


if __name__ == "__main__":
    raise SystemExit(main())
