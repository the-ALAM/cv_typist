"""ConsolidatedDrafter — one structured LLM call for the whole draft (CVT-20 B).

Returns the complete standard draft — ordered experience IDs, optional
rephrased bullets, optional summary, optional cover-letter body — from ONE
completion. Deterministic validation enforces the trust boundary:

- unknown experience IDs are dropped (with a warning), never guessed;
- rephrased bullets that fail the grounding guard keep the original
  bullet (with a warning);
- summary/cover-letter fields failing basic checks are dropped;
- unparseable JSON retries once, then raises SelectionError → the Pipeline
  falls back to the specialist path.

Dependency rule: application/ports + domain only (plus this module's own
skill file for the system prompt).
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field

from ..application.ports import LLMClientPort
from ..domain.exceptions import SelectionError
from ..domain.models import (
    CoverLetterContent,
    MasterExperience,
    ParsedJD,
    ResolvedContent,
    TailoredConfig,
)
from ..domain.timeline import DerivedExperienceFact
from .cover_letter import _clean_json_response, build_salutation, build_sign_off
from .grounding import GroundingGuard
from .skill_loader import load_skill_prompt_or_default
from .summary_writer import clamp_summary

logger = logging.getLogger(__name__)

_FALLBACK_PROMPT = """You are an expert CV and cover-letter drafter. Given a \
candidate's master profile and a job description, return ONE JSON object with \
the complete draft. Use only provided experience IDs. Rephrase bullets only \
when asked, preserving every company, role, technology, date, and metric. \
Write a summary and/or cover letter only when asked, without em-dashes or \
cliches. Response shape: {"selected_experience_ids": [...], \
"rephrased_bullets": {"<id>": [...]}, "summary": "...", "cover_letter": \
{"opening": "...", "body_paragraphs": [...], "motivation": "...", \
"closing": "..."}}. Return only the JSON object."""

SYSTEM_PROMPT = load_skill_prompt_or_default("consolidated_drafter", _FALLBACK_PROMPT)


class _NoLLM:
    """Deterministic stub for GroundingGuard: regex-only entity extraction."""

    def complete(self, system: str, user: str) -> str:
        raise RuntimeError("consolidated drafter validates offline")


class _GuardForDrafter(GroundingGuard):
    def __init__(self) -> None:
        super().__init__(llm=_NoLLM())


_EM_DASH_RE = re.compile("[\u2014\u2013]")


@dataclass
class ConsolidatedDraft:
    """Validated output of the consolidated call."""

    resolved: ResolvedContent
    warnings: list[str] = field(default_factory=list)
    cover_letter: CoverLetterContent | None = None


class ConsolidatedDrafter:
    """One-call application drafter with deterministic validation."""

    def __init__(self, llm: LLMClientPort) -> None:
        self._llm = llm
        self._guard = _GuardForDrafter()

    # ── public API ────────────────────────────────────────────────────────

    def draft(
        self,
        master: MasterExperience,
        parsed_jd: ParsedJD | None,
        job_description: str,
        config: TailoredConfig,
        experience_fact: DerivedExperienceFact | None = None,
    ) -> ConsolidatedDraft:
        """Return the validated consolidated draft.

        Raises:
            SelectionError: unparseable after retry, or nothing survived
                validation. The caller falls back to the specialist path.
        """
        request = self._build_request(master, parsed_jd, job_description, config, experience_fact)
        data = self._complete_json(request)

        warnings: list[str] = []
        resolved, id_warnings = self._apply_selection(master, data)
        warnings.extend(id_warnings)

        rephrased = data.get("rephrased_bullets")
        if isinstance(rephrased, dict) and config.allow_rephrasing:
            resolved, rephrase_warnings = self._apply_rephrasing(master, resolved, rephrased)
            warnings.extend(rephrase_warnings)

        draft = ConsolidatedDraft(resolved=resolved, warnings=warnings)

        if config.generate_summary:
            summary = data.get("summary")
            if isinstance(summary, str) and summary.strip():
                summary = clamp_summary(summary)
                if _EM_DASH_RE.search(summary):
                    warnings.append("Consolidated summary dropped: contains em/en-dash")
                elif summary:
                    draft.resolved = draft.resolved.model_copy(update={"summary": summary})
            else:
                warnings.append("Consolidated summary missing: falling back to specialist path")

        if config.generate_cover_letter:
            cl = data.get("cover_letter")
            if isinstance(cl, dict) and self._cover_letter_ok(cl):
                draft.cover_letter = self._build_cover_letter(cl, resolved, parsed_jd)
            else:
                warnings.append(
                    "Consolidated cover letter missing/invalid: falling back to specialist path"
                )

        if not draft.resolved.experiences:
            raise SelectionError("Consolidated draft selected no known experiences")

        # Requested-but-missing companions are not fatal: the Pipeline can
        # fill them from specialists. Only a fully unusable draft raises.
        return draft

    # ── request/response ──────────────────────────────────────────────────

    def _build_request(
        self,
        master: MasterExperience,
        parsed_jd: ParsedJD | None,
        job_description: str,
        config: TailoredConfig,
        experience_fact: DerivedExperienceFact | None,
    ) -> str:
        exps = [
            {
                "id": exp.id,
                "role": exp.role,
                "company": exp.company,
                "date": exp.date,
                "priority": exp.priority,
                "bullets": exp.bullets,
            }
            for exp in master.experiences
        ]
        request = {
            "rephrase": config.allow_rephrasing,
            "summary_requested": config.generate_summary,
            "summary_constraints": "at most 2 lines, 20-30 words, <=170 chars, integer years rounded up",
            "cover_letter_requested": config.generate_cover_letter,
            "language": parsed_jd.language if parsed_jd is not None else "en",
            "experience_ids": [exp.id for exp in master.experiences],
            "experiences": exps,
            "skills": master.skills or {},
            "projects": [p.model_dump() for p in (master.projects or [])],
            "education": [e.model_dump() for e in (master.education or [])],
            "personal": master.personal.model_dump() if master.personal else None,
            "job_description": job_description,
        }
        if experience_fact is not None:
            request["experience_fact_line"] = experience_fact.summary_line()
        if parsed_jd is not None:
            request["job_title"] = parsed_jd.title
            request["company"] = parsed_jd.company
            request["contact_name"] = parsed_jd.contact_name
        return json.dumps(request, indent=2)

    def _complete_json(self, user_request: str) -> dict:
        """One completion + one retry; then SelectionError."""
        last_exc: Exception | None = None
        for attempt in range(2):
            try:
                response = self._llm.complete(system=SYSTEM_PROMPT, user=user_request)
                cleaned = _clean_json_response(response)
                data = json.loads(cleaned)
                if not isinstance(data, dict):
                    raise ValueError(f"Expected JSON object, got {type(data).__name__}")
                return data
            except Exception as exc:
                last_exc = exc
                if attempt == 0:
                    logger.warning("Consolidated draft parse failed, retrying: %s", exc)
                    continue
                logger.warning("Consolidated draft failed after retry: %s", exc)
        raise SelectionError(f"Consolidated draft failed after retry: {last_exc}")

    # ── deterministic validation ──────────────────────────────────────────

    def _apply_selection(
        self, master: MasterExperience, data: dict
    ) -> tuple[ResolvedContent, list[str]]:
        """Order experiences by returned IDs; drop unknown IDs with warnings."""
        by_id = {exp.id: exp for exp in master.experiences}
        raw_ids = data.get("selected_experience_ids")
        if not isinstance(raw_ids, list) or not raw_ids:
            raise SelectionError("Consolidated draft has no selected_experience_ids")

        warnings: list[str] = []
        ordered: list = []
        seen: set[str] = set()
        for raw in raw_ids:
            exp_id = str(raw)
            if exp_id not in by_id:
                warnings.append(f"Consolidated draft dropped unknown experience id: {exp_id}")
                continue
            if exp_id in seen:
                continue
            seen.add(exp_id)
            ordered.append(by_id[exp_id])
        if not ordered:
            raise SelectionError("Consolidated draft selected no known experiences")

        resolved = ResolvedContent(
            summary=master.summary,
            experiences=ordered,
            personal=master.personal,
            skills=master.skills,
            projects=master.projects,
            education=master.education,
        )
        return resolved, warnings

    def _apply_rephrasing(
        self,
        master: MasterExperience,
        resolved: ResolvedContent,
        rephrased: dict,
    ) -> tuple[ResolvedContent, list[str]]:
        """Keep a rephrased bullet only when the grounding guard passes."""
        warnings: list[str] = []
        source_map = {exp.id: exp for exp in master.experiences}
        new_exps = []
        for exp in resolved.experiences:
            bullets = list(exp.bullets)
            candidate_bullets = rephrased.get(exp.id)
            if isinstance(candidate_bullets, list):
                if len(candidate_bullets) != len(exp.bullets):
                    warnings.append(
                        f"Consolidated rephrase for {exp.id} dropped: bullet count mismatch"
                    )
                else:
                    candidate = exp.model_copy(
                        update={"bullets": [str(b) for b in candidate_bullets]}
                    )
                    source = MasterExperience(experiences=[source_map[exp.id]])
                    check = ResolvedContent(experiences=[candidate])
                    failures = self._guard.verify_collecting(check, source)
                    if failures:
                        warnings.append(
                            f"Consolidated rephrase for {exp.id} rejected by grounding: "
                            + "; ".join(f.text for f in failures)
                        )
                    else:
                        bullets = [str(b) for b in candidate_bullets]
            new_exps.append(exp.model_copy(update={"bullets": bullets}))
        return resolved.model_copy(update={"experiences": new_exps}), warnings

    @staticmethod
    def _cover_letter_ok(cl: dict) -> bool:
        body = cl.get("body_paragraphs")
        if not isinstance(body, list) or not body:
            return False
        text = " ".join(
            [
                str(cl.get("opening") or ""),
                *body,
                str(cl.get("motivation") or ""),
                str(cl.get("closing") or ""),
            ]
        )
        if _EM_DASH_RE.search(text):
            return False
        return len(text) >= 180

    def _build_cover_letter(
        self, cl: dict, resolved: ResolvedContent, parsed_jd: ParsedJD | None
    ) -> CoverLetterContent:
        language = parsed_jd.language if parsed_jd is not None else "en"
        addressee = parsed_jd.contact_name if parsed_jd is not None else None
        body = "\n\n".join(
            part
            for part in (
                str(cl.get("opening") or ""),
                *cl["body_paragraphs"],
                str(cl.get("motivation") or ""),
                str(cl.get("closing") or ""),
            )
            if part
        )
        return CoverLetterContent(
            body=body,
            company=parsed_jd.company if parsed_jd is not None else None,
            role=parsed_jd.title if parsed_jd is not None else None,
            language=language,
            addressee=addressee,
            salutation=build_salutation(language, addressee),
            sign_off=build_sign_off(language),
            author_name=resolved.personal.name if resolved.personal else None,
        )
