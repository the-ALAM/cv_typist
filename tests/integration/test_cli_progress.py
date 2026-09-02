from __future__ import annotations

from src.infra.progress import PhaseTracker, llm_error_hint


def test_phase_tracker_emits_start_and_terminal_callbacks() -> None:
    events = []
    tracker = PhaseTracker(quiet=True, callback=events.append)

    with tracker.phase("Parsing job description"):
        pass

    assert [event["event"] for event in events] == ["stage_started", "stage_completed"]
    assert {event["stage"] for event in events} == {"Parsing job description"}


def test_phase_tracker_emits_failed_callback() -> None:
    events = []
    tracker = PhaseTracker(quiet=True, callback=events.append)

    try:
        with tracker.phase("Drafting"):
            raise RuntimeError("failed")
    except RuntimeError:
        pass

    assert events[-1]["event"] == "stage_failed"
    assert events[-1]["success"] is False


def test_timeout_hint_is_actionable_through_wrapped_error() -> None:
    error = RuntimeError("provider failed")
    error.__cause__ = TimeoutError("request timed out")

    hint = llm_error_hint(error, 30)

    assert hint is not None
    assert "API key" in hint and "network" in hint and "30s" in hint


def test_rate_limit_hint_recommends_backoff() -> None:
    hint = llm_error_hint(RuntimeError("RateLimitError: HTTP 429"))

    assert hint is not None
    assert "retry shortly" in hint and "backoff" in hint
