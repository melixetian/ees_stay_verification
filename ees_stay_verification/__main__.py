from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

DEFAULT_CONFIG_DIR = Path("configs")
DEFAULT_PROFILE_DIR = Path("user_data")
DEFAULT_HISTORY_DIR = Path("history")


def _profile_paths(profile_name: str) -> tuple[Path, Path, Path]:
    suffix = "" if profile_name == "config" else profile_name
    config_path = DEFAULT_CONFIG_DIR / f"{profile_name}.json"
    history_path = DEFAULT_HISTORY_DIR / (f"{suffix + '_' if suffix else ''}history.json")
    profile_path = DEFAULT_PROFILE_DIR / (suffix or "default")
    return config_path, history_path, profile_path


def _extract_profile_flag(argv: list[str] | None = None) -> tuple[str, list[str] | None]:
    effective_argv = sys.argv[1:] if argv is None else argv
    if "-h" in effective_argv or "--help" in effective_argv:
        return "config", argv

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--history", type=Path)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--captcha-timeout", type=int)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--profile-name")
    known, unknown = parser.parse_known_args(effective_argv)
    if known.config is not None:
        return "config", argv

    profile_flags = [arg for arg in unknown if arg.startswith("--") and "=" not in arg and len(arg) > 2]
    if len(profile_flags) > 1:
        raise SystemExit(f"Use only one profile shortcut flag, got: {', '.join(profile_flags)}")
    if not profile_flags:
        return "config", argv

    profile_flag = profile_flags[0]
    profile_name = profile_flag[2:].replace("-", "_")
    cleaned_argv = [arg for arg in effective_argv if arg != profile_flag]
    return profile_name, cleaned_argv


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    profile_name, cleaned_argv = _extract_profile_flag(argv)
    config_path, history_path, profile_path = _profile_paths(profile_name)

    parser = argparse.ArgumentParser(description="Check EU EES stay verification with manual CAPTCHA.")
    parser.add_argument(
        "--config",
        type=Path,
        default=config_path,
        help="Path to a JSON config. Defaults to configs/config.json or configs/<profile>.json.",
    )
    parser.add_argument("--history", type=Path, default=history_path)
    parser.add_argument("--profile", type=Path, default=profile_path)
    parser.add_argument("--captcha-timeout", type=int, default=1800, help="Seconds to wait for CAPTCHA.")
    parser.add_argument("--headless", action="store_true", help="Not useful when CAPTCHA must be solved manually.")
    parser.add_argument(
        "--profile-name",
        default=profile_name,
        help="Resolved config profile name. Usually set via shortcuts like --ann or --narek.",
    )
    return parser.parse_args(cleaned_argv)


async def run() -> int:
    args = parse_args()

    try:
        from pydantic import ValidationError
        from rich.console import Console
        from rich.panel import Panel

        from .browser import BrowserAutomationError
        from .config import load_config
        from .parser import format_summary
        from .paths import ApplicationPaths
        from .profiles import UserProfile, slugify
        from .verification import VerificationService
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
        resolved_config = config
        if config.name is None:
            resolved_config = config.model_copy(
                update={"name": args.profile_name.replace("_", " ").title()}
            )
        profile = UserProfile(id=slugify(args.profile_name), config=resolved_config)
        service = VerificationService(
            ApplicationPaths(Path(".")),
            captcha_timeout_seconds=args.captcha_timeout,
        )
        result = await service.verify(
            profile,
            lambda message: console.print(message),
            browser_profile_dir=args.profile,
            history_path=args.history,
            debug_dir=Path("debug"),
            headless=args.headless,
        )
    except BrowserAutomationError as exc:
        console.print(f"[red]Browser automation error:[/red] {exc}")
        return 1
    except ValidationError as exc:
        console.print(f"[red]Unexpected API response structure:[/red] {exc}")
        return 1

    console.print()
    console.print(Panel(format_summary(result.response), title="EES Verification Result", expand=False))

    if result.status_changed:
        console.print()
        console.print("====================================")
        console.print("[bold red]STATUS CHANGED[/bold red]")
        console.print(f"Previous: {result.previous_status}")
        console.print(f"Current: {result.current_status}")
        console.print("====================================")

    if result.history_error is not None:
        console.print(f"\n[yellow]Could not save history:[/yellow] {result.history_error}")
    else:
        console.print(f"\nHistory saved to {result.history_path}")
    return 0


def main() -> int:
    return asyncio.run(run())


if __name__ == "__main__":
    raise SystemExit(main())
