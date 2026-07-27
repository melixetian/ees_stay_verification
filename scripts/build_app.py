from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import playwright

APP_NAME = "EES Stay Verification"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    browser_source = (
        Path(playwright.__file__).resolve().parent
        / "driver"
        / "package"
        / ".local-browsers"
    )
    chromium_directories = sorted(browser_source.glob("chromium-[0-9]*"))
    if not chromium_directories:
        raise SystemExit(
            "Bundled Chromium was not found. Run with PLAYWRIGHT_BROWSERS_PATH=0 "
            "python -m playwright install chromium first."
        )

    with tempfile.TemporaryDirectory(prefix="ees-playwright-browser-") as temporary_dir:
        parked_browsers = Path(temporary_dir) / ".local-browsers"
        shutil.move(browser_source, parked_browsers)
        try:
            _run_pyinstaller()
        finally:
            if browser_source.exists():
                shutil.rmtree(browser_source)
            shutil.move(parked_browsers, browser_source)

    package_dir = _find_packaged_playwright_dir()
    bundled_browsers = package_dir / ".local-browsers"
    bundled_browsers.mkdir(parents=True, exist_ok=True)
    for chromium_dir in chromium_directories:
        shutil.copytree(
            chromium_dir,
            bundled_browsers / chromium_dir.name,
            symlinks=True,
        )

    if sys.platform == "darwin":
        app_path = PROJECT_ROOT / "dist" / f"{APP_NAME}.app"
        subprocess.run(
            ["codesign", "--force", "--deep", "--sign", "-", str(app_path)],
            check=True,
        )
        print(f"Application built: {app_path}")
    else:
        executable_dir = PROJECT_ROOT / "dist" / APP_NAME
        print(f"Application built: {executable_dir}")
    return 0


def _run_pyinstaller() -> None:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--windowed",
            "--name",
            APP_NAME,
            "--collect-all",
            "pycountry",
            "run_gui.py",
        ],
        cwd=PROJECT_ROOT,
        check=True,
    )


def _find_packaged_playwright_dir() -> Path:
    if sys.platform == "darwin":
        search_root = PROJECT_ROOT / "dist" / f"{APP_NAME}.app"
    else:
        search_root = PROJECT_ROOT / "dist" / APP_NAME

    candidates = [
        candidate
        for candidate in search_root.rglob("playwright/driver/package")
        if not candidate.is_symlink()
    ]
    if len(candidates) != 1:
        raise RuntimeError(
            f"Expected one packaged Playwright directory, found {len(candidates)}."
        )
    return candidates[0]


if __name__ == "__main__":
    raise SystemExit(main())
