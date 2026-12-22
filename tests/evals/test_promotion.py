from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.evals.learning import ImprovementProposal, build_proposals, cluster_failures
from src.evals.promotion import (
    AggregateQuality,
    ApprovalRequiredError,
    PromotionGate,
    PromotionManager,
    ShadowEvaluator,
    ShadowReport,
)
from src.evals.report import render_promotion_report, render_proposal_report
from src.evals.runner import GateResult
from src.evals.versions import InterruptedPromotionError, VersionKind, VersionRegistry


def _proposal() -> ImprovementProposal:
    failures = [
        GateResult("run-1", "grounding", False, True, None, "unsupported metric"),
        GateResult("run-2", "grounding", False, True, None, "invented claim"),
    ]
    return build_proposals(cluster_failures(failures))[0]


def _report(
    *,
    hard_gate_failures: tuple[str, ...] = (),
    wins: int = 2,
    losses: int = 0,
    ties: int = 0,
    scenario_scores: dict[str, float] | None = None,
) -> ShadowReport:
    return ShadowReport(
        proposal_id="proposal-1",
        hard_gate_failures=hard_gate_failures,
        aggregate=AggregateQuality(wins=wins, losses=losses, ties=ties),
        scenario_scores=scenario_scores or {"protected": 1.0},
        evidence=("run-1",),
    )


@pytest.mark.parametrize(
    ("candidate", "baseline", "reason"),
    [
        (_report(hard_gate_failures=("grounding",)), _report(wins=0), "hard gate"),
        (_report(wins=1, losses=1), _report(wins=0), "aggregate quality"),
        (
            _report(scenario_scores={"protected": 0.9}),
            _report(wins=0, scenario_scores={"protected": 1.0}),
            "protected scenario",
        ),
    ],
)
def test_promotion_gate_blocks_unsafe_candidate(
    candidate: ShadowReport, baseline: ShadowReport, reason: str
) -> None:
    decision = PromotionGate().evaluate(candidate, baseline, {"protected"})

    assert not decision.approved
    assert any(reason in item for item in decision.reasons)


def test_promotion_requires_explicit_approval(tmp_path: Path) -> None:
    registry = VersionRegistry(tmp_path / "versions.json")
    registry.register(VersionKind.SKILL, "skills/grounding.md", "a" * 64)
    manager = PromotionManager(registry)
    decision = PromotionGate().evaluate(_report(), _report(wins=0), {"protected"})

    with pytest.raises(ApprovalRequiredError):
        manager.promote(_proposal(), decision, "")


def test_approved_promotion_records_hashes_and_flips_active(tmp_path: Path) -> None:
    registry = VersionRegistry(tmp_path / "versions.json")
    old = registry.register(VersionKind.SKILL, "skills/grounding.md", "a" * 64)
    manager = PromotionManager(registry)
    decision = PromotionGate().evaluate(_report(), _report(wins=0), {"protected"})

    new = manager.promote(_proposal(), decision, "APPROVE")

    assert new.active
    assert new.content_hash != old.content_hash
    assert registry.active_version(VersionKind.SKILL, "skills/grounding.md") == new
    audit = registry.audit_entries()
    assert [entry.action for entry in audit[-2:]] == ["promotion_intent", "promotion"]
    assert audit[-1].old_hash == old.content_hash
    assert audit[-1].new_hash == new.content_hash


def test_interrupted_promotion_keeps_old_active_and_is_detectable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry_path = tmp_path / "versions.json"
    registry = VersionRegistry(registry_path)
    old = registry.register(VersionKind.SKILL, "skills/grounding.md", "a" * 64)
    intent = registry.begin_promotion(old, "b" * 64, "human", ("run-1",))

    def interrupt_audit(_entry: object) -> None:
        raise OSError("simulated audit interruption")

    monkeypatch.setattr(registry, "_append_audit", interrupt_audit)
    with pytest.raises(OSError, match="interruption"):
        registry.finalize_promotion(intent)

    recovered = VersionRegistry(registry_path)

    assert recovered.active_version(VersionKind.SKILL, "skills/grounding.md") == old
    with pytest.raises(InterruptedPromotionError):
        recovered.assert_consistent()


def test_rollback_restores_prior_and_repeated_call_is_idempotent(tmp_path: Path) -> None:
    registry = VersionRegistry(tmp_path / "versions.json")
    old = registry.register(VersionKind.SKILL, "skills/grounding.md", "a" * 64)
    manager = PromotionManager(registry)
    decision = PromotionGate().evaluate(_report(), _report(wins=0), {"protected"})
    new = manager.promote(_proposal(), decision, "APPROVE")

    restored = manager.rollback(new.id, "quality regression")
    repeated = manager.rollback(new.id, "quality regression")

    assert restored == old.model_copy(update={"active": True})
    assert repeated == restored
    assert manager.current_active_versions()["skill:skills/grounding.md"] == old.content_hash
    assert [entry.action for entry in registry.audit_entries()].count("rollback") == 1


def test_shadow_mode_writes_only_under_shadow_output(tmp_path: Path) -> None:
    production = tmp_path / "production" / "skills" / "grounding.md"
    production.parent.mkdir(parents=True)
    production.write_text("production", encoding="utf-8")
    shadow_dir = tmp_path / "shadow"

    class FakeRunner:
        def run_corpus(self, scenarios: list[str], overrides: dict[str, str], out_dir: Path):
            out_dir.mkdir(parents=True)
            (out_dir / "report.json").write_text(json.dumps(overrides), encoding="utf-8")
            return _report()

    result = ShadowEvaluator(FakeRunner(), shadow_dir).run_candidate(
        _proposal(), ["case-1"], {"prompt": "candidate"}
    )

    assert result.aggregate.wins == 2
    assert production.read_text(encoding="utf-8") == "production"
    assert {path for path in tmp_path.rglob("*") if path.is_file()} == {
        production,
        shadow_dir / _proposal().id / "report.json",
    }


def test_registry_rejects_tampered_integrity(tmp_path: Path) -> None:
    path = tmp_path / "versions.json"
    registry = VersionRegistry(path)
    registry.register(VersionKind.CONFIG, "timeouts", hashlib.sha256(b"old").hexdigest())
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["versions"][0]["content_hash"] = "0" * 64
    path.write_text(json.dumps(raw), encoding="utf-8")

    with pytest.raises(InterruptedPromotionError, match="integrity"):
        VersionRegistry(path)


def test_control_plane_reports_include_evidence_and_decision() -> None:
    proposal = _proposal()
    decision = PromotionGate().evaluate(_report(), _report(wins=0), {"protected"})

    proposal_markdown = render_proposal_report([proposal])
    promotion_markdown = render_promotion_report(decision)
    promotion_json = json.loads(render_promotion_report(decision, format="json"))

    assert "run-1" in proposal_markdown
    assert "grounding" in proposal_markdown
    assert "Recommended decision: promote" in promotion_markdown
    assert "Aggregate W/L/T: 2/0/0" in promotion_markdown
    assert "protected" in promotion_markdown
    assert promotion_json["recommendation"] == "promote"
