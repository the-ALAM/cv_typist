#!/usr/bin/env python
"""Single entrypoint — runs the API server + Telegram bot with auto-reload.

Usage:
    uv run python run.py

Starts both services and automatically restarts them when any .py file under
src/ changes.  Ctrl+C to stop everything.

Environment variables (from .env or shell):
    API_PORT     — port for the FastAPI server (default: 8800)
    BOT_TOKEN    — Telegram bot token (required by the bot)
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _find_py_files(root: Path) -> set[Path]:
    """Recursively find all .py files under *root*."""
    return set(root.rglob("*.py"))


def _snapshot(files: set[Path]) -> dict[Path, float]:
    """Return {path: mtime} for *files*.  Missing paths are skipped."""
    snap: dict[Path, float] = {}
    for f in files:
        with contextlib.suppress(OSError):
            snap[f] = f.stat().st_mtime
    return snap


def _start_api(port: str) -> subprocess.Popen:
    """Start the FastAPI server via uvicorn with --reload."""
    return subprocess.Popen(
        [
            "uv",
            "run",
            "uvicorn",
            "src.entrypoints.api:app",
            "--host",
            "0.0.0.0",
            "--port",
            port,
            "--reload",
            "--log-level",
            "info",
        ],
        cwd=ROOT,
    )


def _start_bot() -> subprocess.Popen:
    """Start the Telegram bot process."""
    return subprocess.Popen(
        ["uv", "run", "python", "-m", "src.entrypoints.telegram_bot"],
        cwd=ROOT,
    )


def main() -> None:
    port = os.environ.get("API_PORT", "8800")

    # -- Load .env so both sub-processes inherit the same env -----------
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass

    # Re-read port after load_dotenv (it may have been set in .env)
    port = os.environ.get("API_PORT", port)

    print("╔════════════════════════════════════════════════╗")
    print("║        CV Typist — Dev Server                  ║")
    print(f"║  API:  http://localhost:{port:<4}                    ║")
    print("║  Bot:  polling active                         ║")
    print("║  Reload: on .py file changes                  ║")
    print("╚════════════════════════════════════════════════╝")
    print()

    # -- Start processes ------------------------------------------------
    api = _start_api(port)
    print(f"[run] API server started on port {port}")

    bot = _start_bot()
    print("[run] Telegram bot started")

    # -- File watcher for bot restart -----------------------------------
    src_files = _find_py_files(ROOT / "src")
    last_snap = _snapshot(src_files)
    debounce: float = 0.0  # last bot-restart timestamp

    # -- Signal handling ------------------------------------------------
    shutdown = False

    def _handle_signal(signum: int, frame) -> None:  # type: ignore[no-untyped-def]
        nonlocal shutdown
        if shutdown:
            return  # already shutting down
        shutdown = True
        print(f"\n[run] Received signal {signum}, shutting down...")

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    # -- Main loop ------------------------------------------------------
    try:
        while not shutdown:
            time.sleep(1.5)

            # API died unexpectedly → bail
            if api.poll() is not None:
                print("[run] API server exited — stopping.")
                shutdown = True
                break

            # Bot died → restart immediately
            if bot.poll() is not None:
                print("[run] Bot exited — restarting...")
                bot = _start_bot()
                debounce = time.monotonic()
                continue

            # Detect file changes → restart bot (with debounce)
            now = time.monotonic()
            if now - debounce < 2.0:
                continue

            cur_snap = _snapshot(src_files)
            changed = {f for f in src_files if cur_snap.get(f) != last_snap.get(f)}

            if changed:
                for f in sorted(changed):
                    print(f"  ⚡ changed: {f.relative_to(ROOT)}")
                print("[run] Source changed — restarting bot...")
                bot.terminate()
                bot.wait(timeout=5)
                bot = _start_bot()
                debounce = time.monotonic()
                last_snap = cur_snap

    except KeyboardInterrupt:
        shutdown = True
    finally:
        print("[run] Stopping bot...")
        bot.terminate()
        try:
            bot.wait(timeout=5)
        except subprocess.TimeoutExpired:
            bot.kill()

        print("[run] Stopping API server...")
        api.terminate()
        try:
            api.wait(timeout=5)
        except subprocess.TimeoutExpired:
            api.kill()

        print("[run] Done.")


if __name__ == "__main__":
    main()
