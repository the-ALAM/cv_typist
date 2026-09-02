from __future__ import annotations

import json
from unittest.mock import MagicMock

from src.application.pipeline import Pipeline, serialize_review_draft
from src.application.ports import ApplicationOptimizerPort
from src.domain.models import ParsedJD, SkillRequirement, TailoredConfig
from src.domain.optimization import (
    OptimizedArtifactRef,
    OptimizerOutcome,
    OptimizerStatus,
)


def _jd_parser() -> MagicMock:
    parser = MagicMock()
    parser.parse.return_value = ParsedJD(
        title="Python Engineer",
        required_skills=[SkillRequirement(name="Python")],
    )
    return parser


def test_standard_mode_does_not_invoke_optimizer(
    mock_renderer, sample_master, tmp_work_dir
) -> None:
    llm = MagicMock()
    llm.complete.return_value = json.dumps({"exp-001": 0.9})
    optimizer = MagicMock(spec=ApplicationOptimizerPort)
    pipeline = Pipeline(
        llm=llm, renderer=mock_renderer, jd_parser=_jd_parser(), optimizer=optimizer
    )

    artifact = pipeline.run(sample_master, "Python role", TailoredConfig(), tmp_work_dir)

    optimizer.optimize.assert_not_called()
    assert artifact.pdf_bytes == b"%PDF-1.4 mock"
    assert artifact.tailoring_plan["optimizer"] is None


def test_optimize_mode_invokes_port_and_uses_improved_artifact(
    mock_renderer, sample_master, sample_resolved, tmp_work_dir
) -> None:
    llm = MagicMock()
    llm.complete.return_value = json.dumps({"exp-001": 0.9})
    optimizer = MagicMock(spec=ApplicationOptimizerPort)
    improved = sample_resolved.model_copy(
        update={
            "experiences": [
                sample_resolved.experiences[0].model_copy(
                    update={"bullets": ["Architected scalable APIs in Python", "Led a team of 3 engineers"]}
                )
            ]
        }
    )
    def optimize(package, *_args):
        artifact = package.artifact.model_copy(
            update={"pdf_bytes": b"optimized", "resolved_content": improved}
        )
        return OptimizerOutcome(
            status=OptimizerStatus.IMPROVED,
            best_iteration=1,
            final_artifact_ref=OptimizedArtifactRef(
                draft=serialize_review_draft(improved),
                resolved_content=improved,
                artifact=artifact,
            ),
        )

    optimizer.optimize.side_effect = optimize
    pipeline = Pipeline(
        llm=llm, renderer=mock_renderer, jd_parser=_jd_parser(), optimizer=optimizer
    )

    artifact = pipeline.run(
        sample_master,
        "Python role",
        TailoredConfig(optimization_level="optimize"),
        tmp_work_dir,
    )

    optimizer.optimize.assert_called_once()
    assert artifact.pdf_bytes == b"optimized"
    assert artifact.tailoring_plan["optimizer"]["status"] == "improved"


def test_degraded_optimizer_preserves_completed_standard_draft(
    mock_renderer, sample_master, tmp_work_dir
) -> None:
    llm = MagicMock()
    llm.complete.return_value = json.dumps({"exp-001": 0.9})
    optimizer = MagicMock(spec=ApplicationOptimizerPort)

    def optimize(package, *_args):
        return OptimizerOutcome(
            status=OptimizerStatus.DEGRADED,
            final_artifact_ref=OptimizedArtifactRef(
                draft=package.draft,
                resolved_content=package.resolved_content,
                artifact=package.artifact,
            ),
            degradation_note="invalid role output",
        )

    optimizer.optimize.side_effect = optimize
    pipeline = Pipeline(
        llm=llm, renderer=mock_renderer, jd_parser=_jd_parser(), optimizer=optimizer
    )

    artifact = pipeline.run(
        sample_master,
        "Python role",
        TailoredConfig(optimization_level="optimize"),
        tmp_work_dir,
    )

    assert artifact.pdf_bytes == b"%PDF-1.4 mock"
    assert any("invalid role output" in warning for warning in artifact.warnings)
