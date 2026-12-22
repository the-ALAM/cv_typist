"""Progress tracking — PhaseTracker with timing, tqdm integration, and LLM heartbeat.

Usage::

    tracker = PhaseTracker(verbose=True, model_name="gpt-4o-mini")

    with tracker.phase("Parsing JD"):
        result = parse(...)

    tracker.llm_request()   # heartbeat before LLM call
    response = llm.complete(...)
    tracker.llm_response()  # marks call complete + timing

    for _ in tracker.iter("Rendering", range(5)):
        render(...)

    tracker.summary()  # prints total + per-phase timing

Dependency rule: infra/ only. Application code accepts an optional PhaseTracker
via constructor injection and calls it as a no-op if None.
"""

from __future__ import annotations

import logging
import sys
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from typing import Any, TypedDict

logger = logging.getLogger(__name__)


class ProgressEvent(TypedDict):
    """Transport-neutral progress notification emitted by ``PhaseTracker``."""

    event: str
    stage: str
    elapsed_s: float
    success: bool | None


ProgressCallback = Callable[[ProgressEvent], None]

# Characters that render well in most terminals
_PHASE_DONE = "✓"
_PHASE_FAIL = "✗"
_BULLET = "•"


class PhaseTracker:
    """Track and display generation phases with timing and optional tqdm progress bars.

    All output goes to stderr so stdout remains clean for piping.
    When *verbose* is False (default), only phase labels and tqdm bars are shown
    (no per-item log lines).  Use *quiet* to suppress all progress output.
    """

    def __init__(
        self,
        verbose: bool = False,
        quiet: bool = False,
        model_name: str = "unknown",
        callback: ProgressCallback | None = None,
    ) -> None:
        self._verbose = verbose
        self._quiet = quiet
        self._model_name = model_name
        self._start = time.monotonic()
        self._phase_timings: list[tuple[str, float, bool]] = []
        self._current_phase: str | None = None
        self._current_llm_start: float | None = None
        self._llm_call_count = 0
        self._callback = callback

    # ── Phase tracking ──────────────────────────────────────────────────────

    @contextmanager
    def phase(self, name: str) -> Iterator[None]:
        """Context manager for a named phase with auto-timing.

        Usage::

            with tracker.phase("Scoring experiences"):
                result = score()
        """
        if not self._quiet:
            self._write(f"  {_BULLET} {name}... ")
            sys.stderr.flush()
        self._current_phase = name
        phase_start = time.monotonic()
        self._emit("stage_started", name, 0.0, None)
        ok = True
        try:
            yield
        except Exception:
            ok = False
            raise
        finally:
            elapsed = time.monotonic() - phase_start
            self._phase_timings.append((name, elapsed, ok))
            self._emit("stage_completed" if ok else "stage_failed", name, elapsed, ok)
            if not self._quiet:
                if ok:
                    self._write(f"\r  {_PHASE_DONE} {name} — {elapsed:.1f}s\n")
                else:
                    self._write(f"\r  {_PHASE_FAIL} {name} — {elapsed:.1f}s (failed)\n")
                sys.stderr.flush()

    # ── LLM heartbeat ───────────────────────────────────────────────────────

    def llm_request(self, attempt: int = 1, max_retries: int = 0) -> None:
        """Call before an LLM request to show a heartbeat."""
        self._llm_call_count += 1
        self._current_llm_start = time.monotonic()
        self._emit("llm_started", self._current_phase or "LLM request", 0.0, None)
        if self._verbose and not self._quiet:
            label = "" if attempt == 1 else f" (attempt {attempt}/{max_retries + 1})"
            self._write(
                f"    ⏳ LLM call ({self._model_name}){label}...\n",
            )
            sys.stderr.flush()

    def llm_response(self, success: bool = True) -> None:
        """Call after an LLM response to log timing."""
        elapsed = time.monotonic() - self._current_llm_start if self._current_llm_start else 0.0
        self._current_llm_start = None
        self._emit(
            "llm_completed" if success else "llm_failed",
            self._current_phase or "LLM request",
            elapsed,
            success,
        )
        if self._verbose and not self._quiet:
            if success:
                self._write(f"    ✅ LLM responded in {elapsed:.1f}s\n")
            else:
                self._write(f"    ⚠ LLM failed after {elapsed:.1f}s\n")
            sys.stderr.flush()

    def llm_retry(self, attempt: int, max_retries: int, wait: float) -> None:
        """Call when an LLM call fails and will be retried."""
        if not self._quiet:
            self._write(
                f"    ⚠ LLM call failed (attempt {attempt}/{max_retries + 1})"
                f" — retrying in {wait}s\n",
            )
            sys.stderr.flush()

    def llm_call_blocked(self, reason: str) -> None:
        """Call when an LLM call is skipped (timeout guard, rate limit, etc.)."""
        if self._verbose and not self._quiet:
            self._write(f"    ⏭ LLM call skipped: {reason}\n")
            sys.stderr.flush()

    # ── Counting progress (for simple sequential work) ───────────────────────

    def count(self, current: int, total: int, label: str = "") -> None:
        """Simple counter for sequential work (no tqdm)."""
        if self._verbose and not self._quiet:
            msg = f"    [{current}/{total}] {label}".strip()
            self._write(f"\r{msg}")
            if current == total:
                self._write("\n")
            sys.stderr.flush()

    # ── tqdm integration ────────────────────────────────────────────────────

    def iter(self, desc: str, iterable: Iterable[Any], **tqdm_kw: Any) -> Iterator[Any]:
        """Wrap an iterable with a tqdm progress bar.

        Usage::

            for item in tracker.iter("Pruning", state.content.experiences):
                process(item)

        Falls back to a simple counter when tqdm is not available.
        """
        if self._quiet:
            return iter(iterable)
        try:
            from tqdm import tqdm
        except ImportError:
            logger.debug("tqdm not available, using simple counter")
            return self._fallback_counter(desc, iterable)

        return tqdm(
            iterable,
            desc=f"  {desc}",
            unit=" step",
            leave=False,
            file=sys.stderr,
            **tqdm_kw,
        )

    def _fallback_counter(self, desc: str, iterable: Iterable[Any]) -> Iterator[Any]:
        """Simple counter fallback when tqdm is not installed."""
        items = list(iterable)
        total = len(items)
        for i, item in enumerate(items, 1):
            if self._verbose and not self._quiet:
                sys.stderr.write(f"\r  {_BULLET} {desc} [{i}/{total}]")
                if i == total:
                    sys.stderr.write("\n")
                sys.stderr.flush()
            yield item

    # ── Summary ──────────────────────────────────────────────────────────────

    def summary(self) -> float:
        """Print a summary of all phases and total elapsed time.

        Returns total elapsed seconds.
        """
        total = time.monotonic() - self._start
        if not self._quiet:
            ok_count = sum(1 for _, _, ok in self._phase_timings if ok)
            fail_count = len(self._phase_timings) - ok_count
            llm_calls = ""
            if self._llm_call_count:
                llm_calls = f", {self._llm_call_count} LLM calls"
            status = ""
            if fail_count:
                status = f" ({fail_count} failed)"
            self._write(
                f"\n{'=' * 48}\n"
                f"  Done: {ok_count} phases completed{status}{llm_calls}\n"
                f"  Total: {total:.1f}s\n"
                f"{'=' * 48}\n"
            )
            sys.stderr.flush()
        return total

    # ── helpers ──────────────────────────────────────────────────────────────

    @staticmethod
    def _write(msg: str) -> None:
        """Write to stderr, safely."""
        sys.stderr.write(msg)

    def log(self, msg: str, level: str = "info") -> None:
        """Emit a log message, respecting quiet mode."""
        if self._quiet:
            return
        getattr(logger, level, logger.info)(msg)

    def _emit(
        self,
        event: str,
        stage: str,
        elapsed_s: float,
        success: bool | None,
    ) -> None:
        if self._callback is not None:
            self._callback(
                ProgressEvent(
                    event=event,
                    stage=stage,
                    elapsed_s=round(elapsed_s, 3),
                    success=success,
                )
            )


def llm_error_hint(exc: BaseException, timeout_s: float | None = None) -> str | None:
    """Return deterministic user guidance for wrapped provider failures."""
    chain: list[BaseException] = []
    current: BaseException | None = exc
    while current is not None and current not in chain:
        chain.append(current)
        current = current.__cause__ or current.__context__
    combined = " ".join(f"{type(item).__name__}: {item}" for item in chain).lower()
    if "ratelimit" in combined or "rate limit" in combined or "429" in combined:
        return "Provider limit hit; retry shortly with exponential backoff."
    if "timeout" in combined or "timed out" in combined:
        duration = f"; the operation took more than {timeout_s:g}s" if timeout_s else ""
        return f"Check your API key, network, and provider status{duration}."
    return None
