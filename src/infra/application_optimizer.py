"""Bounded critic, defender, and reviser application optimizer."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..application.ports import LLMClientPort, RendererPort, VerifierPort
from ..domain.exceptions import GroundingError, SelectionError
from ..domain.models import MasterExperience, ResolvedContent
from ..domain.optimization import (
    CriticFinding,
    DefenseDecision,
    DerivedFacts,
    FindingImpact,
    IterationResult,
    IterationVerdict,
    JDContext,
    OptimizationEvidence,
    OptimizedArtifactRef,
    OptimizeDimension,
    OptimizerBudgets,
    OptimizerOutcome,
    OptimizerStatus,
    RejectedPatch,
    RevisionPatch,
    StandardDraftPackage,
)
from .jd_parser import sanitize_jd_text
from .run_artifacts import RunArtifactWriter, utc_now_compact
from .skill_loader import load_skill_prompt_or_default
from .style_verifier import verify_style

_FALLBACK_PROMPT = "Return only strict JSON for the assigned application optimization role."
APPLICATION_OPTIMIZER_SYSTEM_PROMPT = load_skill_prompt_or_default(
    "application_optimizer", _FALLBACK_PROMPT
)


class GroundingGate(Protocol):
    def verify(self, resolved: ResolvedContent, source: MasterExperience) -> None: ...


class _CritiquePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    findings: list[CriticFinding] = Field(default_factory=list)
    metrics: dict[OptimizeDimension, float]


class _DefensePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decisions: list[DefenseDecision] = Field(default_factory=list)


class _RevisionPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    patches: list[RevisionPatch] = Field(default_factory=list)
    metrics: dict[OptimizeDimension, float]


class _AllRolesPayload(_CritiquePayload, _DefensePayload, _RevisionPayload):
    pass


class ApplicationOptimizer:
    """ApplicationOptimizerPort implementation with hard safety gates."""

    def __init__(
        self,
        llm: LLMClientPort,
        renderer: RendererPort,
        verifier: VerifierPort,
        grounding_gate: GroundingGate,
        artifact_writer: RunArtifactWriter | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._llm = llm
        self._renderer = renderer
        self._verifier = verifier
        self._grounding = grounding_gate
        self._artifact_writer = artifact_writer
        self._clock = clock

    def optimize(
        self,
        standard_draft_package: StandardDraftPackage,
        jd_context: JDContext,
        derived_facts: DerivedFacts,
        evidence: OptimizationEvidence,
        budgets: OptimizerBudgets,
    ) -> OptimizerOutcome:
        """Return the best verified candidate or preserve the standard package."""
        started = self._clock()
        best = OptimizedArtifactRef(
            draft=standard_draft_package.draft,
            resolved_content=standard_draft_package.resolved_content,
            artifact=standard_draft_package.artifact,
        )
        current = best
        seen_hashes = {self._draft_hash(current.draft)}
        iterations: list[IterationResult] = []
        best_score = -1.0
        best_iteration: int | None = None
        calls = 0
        persistence_token = utc_now_compact()

        try:
            for number in range(1, budgets.max_iterations + 1):
                if self._elapsed(started) >= budgets.time_budget_s:
                    return self._degraded(
                        best, iterations, budgets, calls, "time budget exceeded", started
                    )
                iteration_started = self._clock()
                payload, used_calls = self._roles(
                    current,
                    jd_context,
                    derived_facts,
                    evidence,
                    budgets.role_mode,
                )
                calls += used_calls
                if self._elapsed(started) >= budgets.time_budget_s:
                    return self._degraded(
                        best, iterations, budgets, calls, "time budget exceeded", started
                    )
                findings = self._valid_findings(payload.findings, current, evidence)
                decisions = self._valid_decisions(payload.decisions, findings)
                accepted_ids = {
                    decision.finding_id for decision in decisions if decision.verdict == "accept"
                }
                high_accepted = any(
                    finding.id in accepted_ids and finding.impact == FindingImpact.HIGH
                    for finding in findings
                )
                candidate, accepted, rejected = self._apply_patches(
                    current, payload.patches, findings, accepted_ids
                )
                candidate_hash = self._draft_hash(candidate.draft)
                repeated = candidate_hash in seen_hashes
                applied = candidate.draft != current.draft and not repeated
                metrics = self._complete_metrics(payload.metrics)
                score = self._score(metrics)
                verdict = IterationVerdict.DECLINED

                if repeated and candidate.draft != current.draft:
                    rejected.append(RejectedPatch(reason="draft hash repeated; oscillation detected"))
                elif applied and self._passes_grounding_and_draft_style(candidate, evidence):
                    verified = self._render_candidate(candidate, standard_draft_package, jd_context)
                    if verified is None:
                        rejected.append(RejectedPatch(reason="candidate failed PDF or style gate"))
                    else:
                        candidate = verified
                if applied and candidate.artifact is not standard_draft_package.artifact:
                    if score > best_score:
                        best = candidate
                        best_score = score
                        best_iteration = number
                        verdict = IterationVerdict.IMPROVED
                    elif score < best_score:
                        verdict = IterationVerdict.REGRESSED
                    else:
                        verdict = IterationVerdict.NEUTRAL

                result = IterationResult(
                    iteration=number,
                    critique=findings,
                    defense=decisions,
                    accepted_patches=accepted if applied else [],
                    rejected_patches=rejected,
                    applied=applied and verdict == IterationVerdict.IMPROVED,
                    draft_hash=candidate_hash,
                    metrics=metrics,
                    verdict=verdict,
                    duration_s=max(0.0, self._clock() - iteration_started),
                )
                iterations.append(result)
                self._persist_iteration(result, persistence_token)

                if verdict == IterationVerdict.REGRESSED or repeated or not high_accepted:
                    break
                current = candidate

            status = (
                OptimizerStatus.IMPROVED
                if best_iteration is not None
                else OptimizerStatus.DECLINED_TO_CHANGE
            )
            return OptimizerOutcome(
                status=status,
                best_iteration=best_iteration,
                iterations=iterations,
                final_artifact_ref=best,
                budgets_used=self._budgets_used(budgets, calls, started),
            )
        except (SelectionError, ValidationError, ValueError, TypeError, KeyError, OSError) as exc:
            return self._degraded(best, iterations, budgets, calls, str(exc), started)

    def _roles(
        self,
        current: OptimizedArtifactRef,
        jd_context: JDContext,
        derived_facts: DerivedFacts,
        evidence: OptimizationEvidence,
        role_mode: str,
    ) -> tuple[_AllRolesPayload, int]:
        context = self._context(current, jd_context, derived_facts, evidence)
        if role_mode == "single":
            for attempt in range(2):
                try:
                    raw = self._llm.complete(
                        APPLICATION_OPTIMIZER_SYSTEM_PROMPT,
                        f"ROLE: ALL_ROLES\nATTEMPT: {attempt + 1}\n{context}",
                    )
                    return _AllRolesPayload.model_validate_json(raw), attempt + 1
                except (SelectionError, ValidationError, ValueError):
                    continue

        critique = _CritiquePayload.model_validate_json(
            self._llm.complete(APPLICATION_OPTIMIZER_SYSTEM_PROMPT, f"ROLE: CRITIC\n{context}")
        )
        defense = _DefensePayload.model_validate_json(
            self._llm.complete(
                APPLICATION_OPTIMIZER_SYSTEM_PROMPT,
                "ROLE: DEFENDER\n"
                + context
                + "\nFINDINGS:\n"
                + json.dumps([item.model_dump(mode="json") for item in critique.findings]),
            )
        )
        revision = _RevisionPayload.model_validate_json(
            self._llm.complete(
                APPLICATION_OPTIMIZER_SYSTEM_PROMPT,
                "ROLE: REVISER\n"
                + context
                + "\nDECISIONS:\n"
                + json.dumps([item.model_dump(mode="json") for item in defense.decisions]),
            )
        )
        return _AllRolesPayload(
            findings=critique.findings,
            decisions=defense.decisions,
            patches=revision.patches,
            metrics=revision.metrics,
        ), 3

    @staticmethod
    def _context(
        current: OptimizedArtifactRef,
        jd_context: JDContext,
        derived_facts: DerivedFacts,
        evidence: OptimizationEvidence,
    ) -> str:
        return json.dumps(
            {
                "standard_draft": current.draft,
                "jd_contract": jd_context.parsed.model_dump(mode="json"),
                "job_posting_data": sanitize_jd_text(jd_context.raw_text),
                "derived_facts": derived_facts.facts,
                "source_evidence": [item.model_dump() for item in evidence.sources],
            }
        )

    @staticmethod
    def _valid_findings(
        findings: list[CriticFinding],
        current: OptimizedArtifactRef,
        evidence: OptimizationEvidence,
    ) -> list[CriticFinding]:
        source_ids = {item.source_id for item in evidence.sources}
        source_ids.update(exp.id for exp in evidence.master.experiences)
        valid: list[CriticFinding] = []
        for finding in findings:
            target = ApplicationOptimizer._target_text(current.resolved_content, finding.target_ref)
            if (
                finding.source_id in source_ids
                and target is not None
                and finding.quoted_draft_text in target
            ):
                valid.append(finding)
        return valid

    @staticmethod
    def _valid_decisions(
        decisions: list[DefenseDecision], findings: list[CriticFinding]
    ) -> list[DefenseDecision]:
        finding_ids = {finding.id for finding in findings}
        return [decision for decision in decisions if decision.finding_id in finding_ids]

    @staticmethod
    def _apply_patches(
        current: OptimizedArtifactRef,
        patches: list[RevisionPatch],
        findings: list[CriticFinding],
        accepted_ids: set[str],
    ) -> tuple[OptimizedArtifactRef, list[RevisionPatch], list[RejectedPatch]]:
        content = current.resolved_content
        draft = current.draft
        findings_by_id = {finding.id: finding for finding in findings}
        accepted: list[RevisionPatch] = []
        rejected: list[RejectedPatch] = []
        for patch in patches:
            finding = findings_by_id.get(patch.finding_id)
            target = ApplicationOptimizer._target_text(content, patch.target_ref)
            reason = None
            if patch.finding_id not in accepted_ids:
                reason = "finding was not accepted by defender"
            elif finding is None or patch.source_id != finding.source_id:
                reason = "patch citation does not match finding"
            elif finding.target_ref != patch.target_ref or target is None:
                reason = "patch target does not match finding"
            elif draft.count(patch.old_string) != 1 or target.count(patch.old_string) != 1:
                reason = "patch old_string is unmatched or ambiguous"
            if reason is not None:
                rejected.append(RejectedPatch(patch=patch, reason=reason))
                continue
            content = ApplicationOptimizer._replace_target(content, patch)
            draft = draft.replace(patch.old_string, patch.new_string)
            accepted.append(patch)
        return OptimizedArtifactRef(
            draft=draft,
            resolved_content=content,
            artifact=current.artifact,
        ), accepted, rejected

    @staticmethod
    def _target_text(content: ResolvedContent, path: str) -> str | None:
        node: object = content
        try:
            for part in path.split("."):
                if isinstance(node, BaseModel):
                    node = getattr(node, part)
                elif isinstance(node, list):
                    node = node[int(part)]
                elif isinstance(node, dict):
                    node = node[part]
                else:
                    return None
        except (AttributeError, IndexError, KeyError, ValueError):
            return None
        return node if isinstance(node, str) else None

    @staticmethod
    def _replace_target(content: ResolvedContent, patch: RevisionPatch) -> ResolvedContent:
        parts = patch.target_ref.split(".")

        def walk(node: object, index: int) -> object:
            if index == len(parts):
                if not isinstance(node, str):
                    raise TypeError("patch target is not text")
                return node.replace(patch.old_string, patch.new_string)
            part = parts[index]
            if isinstance(node, BaseModel):
                return node.model_copy(update={part: walk(getattr(node, part), index + 1)})
            if isinstance(node, list):
                result = list(node)
                result[int(part)] = walk(result[int(part)], index + 1)
                return result
            if isinstance(node, dict):
                result = dict(node)
                result[part] = walk(result[part], index + 1)
                return result
            raise TypeError("invalid patch path")

        updated = walk(content, 0)
        if not isinstance(updated, ResolvedContent):
            raise TypeError("patch did not produce resolved content")
        return updated

    def _passes_grounding_and_draft_style(
        self,
        candidate: OptimizedArtifactRef,
        evidence: OptimizationEvidence,
    ) -> bool:
        try:
            self._grounding.verify(candidate.resolved_content, evidence.master)
        except GroundingError:
            return False
        return all(check.status != "failed" for check in verify_style(candidate.draft))

    def _render_candidate(
        self,
        candidate: OptimizedArtifactRef,
        standard: StandardDraftPackage,
        jd_context: JDContext,
    ) -> OptimizedArtifactRef | None:
        pdf_bytes, page_count = self._renderer.render(
            candidate.resolved_content,
            standard.artifact.final_layout,
            Path(standard.tmp_dir),
        )
        keywords = [skill.name for skill in jd_context.parsed.required_skills if skill.name]
        verification = self._verifier.verify_pdf_output(
            pdf_bytes,
            standard.config.max_pages,
            keywords,
            contact=candidate.resolved_content.personal,
            section_order=candidate.resolved_content.section_order,
        )
        if not verification.passed or not verification.style_passed:
            return None
        artifact = standard.artifact.model_copy(
            update={
                "pdf_bytes": pdf_bytes,
                "final_page_count": page_count,
                "verification": verification,
                "resolved_content": candidate.resolved_content,
            }
        )
        return candidate.model_copy(update={"artifact": artifact})

    @staticmethod
    def _complete_metrics(
        metrics: dict[OptimizeDimension, float],
    ) -> dict[OptimizeDimension, float]:
        expected = set(OptimizeDimension)
        if set(metrics) != expected:
            raise ValueError("metrics must contain all optimization dimensions")
        if any(score < 0 or score > 100 for score in metrics.values()):
            raise ValueError("metric scores must be between 0 and 100")
        return metrics

    @staticmethod
    def _score(metrics: dict[OptimizeDimension, float]) -> float:
        return sum(metrics.values()) / len(metrics)

    @staticmethod
    def _draft_hash(draft: str) -> str:
        return hashlib.sha256(draft.encode()).hexdigest()

    def _elapsed(self, started: float) -> float:
        return max(0.0, self._clock() - started)

    def _persist_iteration(self, result: IterationResult, persistence_token: str) -> None:
        if self._artifact_writer is None:
            return
        run_dir = self._artifact_writer.runs_dir / f"{persistence_token}_optimizer"
        run_dir.mkdir(parents=True, exist_ok=True)
        path = run_dir / f"iteration-{result.iteration}.json"
        path.write_text(result.model_dump_json(indent=2), encoding="utf-8")

    def _degraded(
        self,
        standard: OptimizedArtifactRef,
        iterations: list[IterationResult],
        budgets: OptimizerBudgets,
        calls: int,
        note: str,
        started: float,
    ) -> OptimizerOutcome:
        return OptimizerOutcome(
            status=OptimizerStatus.DEGRADED,
            iterations=iterations,
            final_artifact_ref=standard,
            degradation_note=note,
            budgets_used=self._budgets_used(budgets, calls, started),
        )

    def _budgets_used(
        self, budgets: OptimizerBudgets, calls: int, started: float
    ) -> dict[str, int | float | str]:
        return {
            "max_iterations": budgets.max_iterations,
            "time_budget_s": budgets.time_budget_s,
            "role_mode": budgets.role_mode,
            "llm_calls": calls,
            "elapsed_s": self._elapsed(started),
        }
