"""CoverLetterAgent + CoverLetterRenderer — tailored cover letters.

Dependency rule: domain/ + application/ports + infra/llm.

The agent produces structured JSON (opening / body_paragraphs / motivation /
closing) written in the job posting's detected language, with forward-looking
framing, no em-dashes or clichés, and bracketed ``[Company claim: verify
independently]`` notes on any company-specific statement that is not evidenced
in the provided data (independent verification is a follow-up capability).

The renderer turns that structured content into a 1-page PDF via the
``templates/cover_letter/`` Typst template, then verifies page limit + style.
"""

from __future__ import annotations

import io
import json
import logging
import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateNotFound
from pypdf import PdfReader

from ..application.ports import LLMClientPort
from ..domain.cover_letter import CoverLetterContent
from ..domain.exceptions import RenderError, SelectionError, TemplateNotFoundError
from ..domain.models import GroundingFailure, ParsedJD, ResolvedContent
from ..domain.template import TemplateManifest, load_template_manifest
from ..domain.verification import VerificationResult
from .company_researcher import CompanyResearcher, CompanyResearchReport
from .grounding import GroundingGuard
from .renderer import _typst_escape
from .skill_loader import load_skill_prompt_or_default
from .telemetry import log_event, log_file_loaded
from .template_registry import run_compile
from .verifier import verify_pdf_output

logger = logging.getLogger(__name__)

_EM_DASH = "\u2014"
_EN_DASH = "\u2013"

_TYPST_PARAGRAPH_ESCAPE: dict[str, str] = {
    "\\": "\\\\",
    "#": "\\#",
    "$": "\\$",
    "@": "\\@",
    "<": "\\<",
    ">": "\\>",
    "*": "\\*",
    "_": "\\_",
    "`": "\\`",
}


def _escape_paragraph(value: str) -> str:
    """Jinja2 `te_par` filter: escape a paragraph for Typst block markup.

    Unlike `te` (string-literal escaping), paragraph text is rendered as raw
    Typst markup, so only the markup-significant characters need escaping:
    backslash, ``#`` (code marker) and ``$`` (math marker). Quotes and braces
    are literal in Typst block text.
    """
    for char, replacement in _TYPST_PARAGRAPH_ESCAPE.items():
        value = value.replace(char, replacement)
    return value


# Company-specific statements that are not backed by the provided data carry
# this literal marker until a CompanyResearcher agent can verify them.
COMPANY_CLAIM_PLACEHOLDER = "[Company claim: verify independently]"


# ── localization ───────────────────────────────────────────────────────────────


_LANGUAGE_SALUTATIONS: dict[str, dict[str, str]] = {
    "en": {"named": "Dear {name},", "team": "Dear Hiring Team,"},
    "de": {"named": "Sehr geehrte:r {name},", "team": "Sehr geehrtes Team,"},
    "fr": {"named": "Madame, Monsieur {name},", "team": "Madame, Monsieur,"},
    "es": {"named": "Estimado/a {name},", "team": "Estimado equipo de selección,"},
    "pt": {"named": "Prezado/a {name},", "team": "Prezado time de recrutamento,"},
    "it": {"named": "Gentile {name},", "team": "Gentile team di selezione,"},
    "nl": {"named": "Geachte {name},", "team": "Geachte recruiter,"},
    "pl": {"named": "Szanowna/Szanowny {name},", "team": "Szanowni Państwo,"},
    "ru": {"named": "Уважаемый(ая) {name},", "team": "Уважаемые коллеги,"},
    "ja": {"named": "{name} 様", "team": "採用ご担当者様"},
    "zh": {"named": "尊敬的{name}：", "team": "尊敬的招聘团队："},
    "ko": {"named": "{name} 님께", "team": "채용 담당자님께"},
    "ar": {"named": "عزيزي {name}،", "team": "عزيزي فريق التوظيف،"},
}

_LANGUAGE_SIGN_OFFS: dict[str, str] = {
    "en": "Best regards,",
    "de": "Mit freundlichen Grüßen,",
    "fr": "Cordialement,",
    "es": "Atentamente,",
    "pt": "Atenciosamente,",
    "it": "Cordiali saluti,",
    "nl": "Met vriendelijke groet,",
    "pl": "Z poważaniem,",
    "ru": "С уважением,",
    "ja": "敬具",
    "zh": "此致敬礼",
    "ko": "감사합니다,",
    "ar": "مع خالص الشكر،",
}


def build_salutation(language: str, addressee: str | None) -> str:
    """Return a localized salutation for the named addressee or hiring team."""
    table = _LANGUAGE_SALUTATIONS.get(language, _LANGUAGE_SALUTATIONS["en"])
    if addressee and addressee.strip():
        return table["named"].format(name=addressee.strip())
    return table["team"]


def build_sign_off(language: str) -> str:
    """Return a localized sign-off for the given language."""
    return _LANGUAGE_SIGN_OFFS.get(language, _LANGUAGE_SIGN_OFFS["en"])


def _normalise_dashes(text: str) -> str:
    """Replace em-dashes and word-range en-dashes (the style guardrails)."""
    if not text:
        return text
    text = re.sub(rf"\s*{_EM_DASH}\s*", ", ", text)
    text = re.sub(rf"([A-Za-z]){_EN_DASH}([A-Za-z])", r"\1-\2", text)
    return text


def _clean_json_response(response: str) -> str:
    """Strip markdown code fences if present."""
    text = response.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*\n?", "", text)
        text = re.sub(r"\n?```\s*$", "", text)
    return text.strip()


# ── agent prompt ───────────────────────────────────────────────────────────────


_FALLBACK_COVER_LETTER_PROMPT = (
    "You are a professional cover letter writer. You will receive a candidate's "
    "key experiences and a job description.\n"
    "Write a tailored cover letter body in the language requested by the user.\n\n"
    "Return ONLY valid JSON with this schema:\n"
    "{\n"
    '  "opening": "1-2 sentences expressing interest in the role and company. '
    'Hook with the task you can solve or a concrete connection, never a cliché.",\n'
    '  "body_paragraphs": [\n'
    '    "3-5 short paragraphs, each task-solving: a specific problem this role '
    "faces plus the concrete evidence you bring, framed forward-looking (what you "
    'will do here, not a history of duties)."\n'
    "  ],\n"
    '  "motivation": "1-2 sentences on why this company, tied to signals in the '
    'posting (product, domain, stack, team focus).",\n'
    '  "closing": "Short call to action, e.g. welcoming the chance to discuss how '
    'you can contribute."\n'
    "}\n\n"
    "Rules:\n"
    "1. Do NOT invent achievements, metrics, or experiences not in the provided "
    "data.\n"
    "2. Write the ENTIRE letter (all JSON values) in the language requested by the "
    "user. Do not mix languages.\n"
    "3. Forward-looking framing: focus on tasks you will solve at this company, "
    "using past results as evidence of readiness.\n"
    f"4. No em-dashes ({_EM_DASH}) and no en-dashes between words. No clichés "
    "(banned: passionate about, leverage, hit the ground running, drive results, "
    "synergies, team player, think outside the box, go the extra mile).\n"
    "5. Interview backtrack test: read every claim aloud. If you could not back it "
    "with a concrete example in an interview, reword or drop it.\n"
    f"6. Company-specific facts (products, market position, reputation) that are "
    f"NOT evidenced in the provided data must carry the literal bracketed note "
    f"'{COMPANY_CLAIM_PLACEHOLDER}' appended to that sentence. Do not invent facts "
    "about the company.\n"
    "7. Return ONLY valid JSON, no markdown, no prose outside the JSON."
)

COVER_LETTER_SYSTEM_PROMPT = load_skill_prompt_or_default(
    "cover_letter", _FALLBACK_COVER_LETTER_PROMPT
)


class CoverLetterAgent:
    """Generates a tailored cover letter from CV content and JD context.

    Validates candidate claim-bearing structured fields (opening, body_paragraphs,
    motivation, closing) against canonical evidence. Ungrounded content is
    omitted or replaced with a conservative grounded statement. Company-fact
    verification remains separate (handled by the COMPANY_CLAIM_PLACEHOLDER).

    When a :class:`CompanyResearcher` is injected, official-source researched
    company facts are supplied to the prompt as quoted, URL-attributed
    evidence (CVT-35 AC #7). Company claims must then either cite that
    evidence, derive from the JD, or carry the unverified placeholder.

    Example::

        agent = CoverLetterAgent(llm=llm_client)
        cover = agent.generate(resolved_content, parsed_jd)
        failures = agent.grounding_failures  # structured failure data
    """

    def __init__(self, llm: LLMClientPort, researcher: CompanyResearcher | None = None) -> None:
        self._llm = llm
        self._guard = GroundingGuard(llm=llm)
        self._researcher = researcher
        self._grounding_failures: list[GroundingFailure] = []
        self._research_report: CompanyResearchReport | None = None

    @property
    def grounding_failures(self) -> list[GroundingFailure]:
        """Return grounding failures collected during the last generate() call."""
        return list(self._grounding_failures)

    @property
    def research_report(self) -> CompanyResearchReport | None:
        """Return the company research report from the last generate() call."""
        return self._research_report

    def generate(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None = None,
    ) -> CoverLetterContent:
        """Return generated cover letter content.

        The letter is written in ``parsed_jd.language`` (default ``en``) and
        addressed to ``parsed_jd.contact_name`` when present.

        Candidate claim-bearing fields (opening, body_paragraphs, motivation,
        closing) are validated against canonical evidence. Ungrounded claims
        are omitted and recorded as structured failures.

        Raises:
            SelectionError: on LLM failure.
        """
        self._grounding_failures = []
        self._research_report = None
        language = parsed_jd.language if parsed_jd else "en"
        addressee = parsed_jd.contact_name if parsed_jd else None

        # CVT-35 AC #7: bounded official-source company research. Failures
        # degrade to no evidence (the placeholder path applies); research is
        # never allowed to invent or assert company facts on its own.
        research_evidence = ""
        if self._researcher is not None and parsed_jd is not None and parsed_jd.company:
            try:
                domain = self._researcher.derive_official_domain(parsed_jd)
                self._research_report = self._researcher.research(
                    company=parsed_jd.company,
                    official_domain=domain,
                    keywords=[parsed_jd.company, *(parsed_jd.industry_keywords or [])][:5],
                )
                research_evidence = self._research_report.evidence_block()
            except Exception as exc:
                logger.warning("Company research failed; using placeholder path: %s", exc)
                self._research_report = None

        user_msg = self._build_user_message(content, parsed_jd, language, research_evidence)

        for attempt in range(2):
            try:
                response = self._llm.complete(
                    system=COVER_LETTER_SYSTEM_PROMPT,
                    user=user_msg,
                )
                if not response or not response.strip():
                    raise SelectionError("LLM returned empty cover letter")
                data = self._parse_response(response)
                cl_content = self._build_content(data, content, parsed_jd, language, addressee)
                # Validate candidate claims in structured fields
                cl_content = self._validate_claims(cl_content, content, parsed_jd)
                return cl_content
            except SelectionError:
                raise
            except Exception as exc:
                if attempt == 0:
                    logger.warning("Cover letter parse failed, retrying: %s", exc)
                    continue
                raise SelectionError(f"Cover letter generation failed: {exc}") from exc

        raise SelectionError("Cover letter generation failed")  # pragma: no cover

    def _validate_claims(
        self,
        cl: CoverLetterContent,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None = None,
    ) -> CoverLetterContent:
        """Validate candidate claim-bearing fields against canonical evidence.

        For each structured field (opening, body_paragraphs, motivation, closing),
        check that protected entities (metrics, technologies, companies, roles,
        dates) are grounded in the source content. Ungrounded fields are omitted
        and recorded as grounding failures.
        """
        # Build canonical text from source content
        canonical_parts: list[str] = []
        for exp in content.experiences:
            canonical_parts.append(exp.role)
            canonical_parts.append(exp.company)
            canonical_parts.extend(exp.bullets)
            canonical_parts.extend(exp.keywords)
        if content.skills:
            for items in content.skills.values():
                canonical_parts.extend(items)
        if content.projects:
            for proj in content.projects:
                canonical_parts.append(proj.name)
                canonical_parts.extend(proj.bullets)
                if proj.tech_used:
                    canonical_parts.append(proj.tech_used)
        candidate_entities = self._guard._extract_entities(" ".join(canonical_parts))
        allowed_by_cat: dict[str, set[str]] = {}
        for text, cat in candidate_entities:
            allowed_by_cat.setdefault(cat, set()).add(text.lower())

        # The JD is evidence for statements about the advertised company, role,
        # product, and stack. It is not candidate evidence and is therefore kept
        # as a separate validation source.
        if parsed_jd is not None:
            jd_parts = [parsed_jd.title or "", parsed_jd.company or "", parsed_jd.raw_text]
            jd_parts.extend(skill.name for skill in parsed_jd.required_skills)
            jd_parts.extend(skill.name for skill in parsed_jd.preferred_skills)
            jd_parts.extend(parsed_jd.industry_keywords)
            for text, cat in self._guard._extract_entities(" ".join(jd_parts)):
                allowed_by_cat.setdefault(cat, set()).add(text.lower())

        fields_to_check = [
            ("opening", cl.opening),
            ("motivation", cl.motivation),
            ("closing", cl.closing),
        ]
        for i, para in enumerate(cl.body_paragraphs):
            fields_to_check.append((f"body_paragraphs[{i}]", para))

        filtered_paras: list[str] = []
        for label, text in fields_to_check:
            if not text or not text.strip():
                continue
            entities = self._guard._extract_entities(text)
            ungrounded: list[GroundingFailure] = []
            for entity_text, cat in entities:
                allowed = allowed_by_cat.get(cat, set())
                if entity_text.lower() not in allowed:
                    ungrounded.append(
                        GroundingFailure(
                            kind=f"invented_{cat.lower()}",
                            category=cat,
                            text=entity_text,
                            source_bullet=text,
                            message=f"Cover letter {label} contains ungrounded {cat}: {entity_text!r}",
                        )
                    )
            if ungrounded:
                self._grounding_failures.extend(ungrounded)
                logger.warning("Cover letter field '%s' has ungrounded claims; omitting", label)
                # Skip body_paragraphs items; clear opening/motivation/closing
                if label.startswith("body_paragraphs"):
                    continue  # skip this paragraph
                if label == "opening":
                    cl = cl.model_copy(update={"opening": ""})
                elif label == "motivation":
                    cl = cl.model_copy(update={"motivation": ""})
                elif label == "closing":
                    cl = cl.model_copy(update={"closing": ""})
            else:
                if label.startswith("body_paragraphs"):
                    filtered_paras.append(text)

        # Update body_paragraphs to only include validated ones
        cl = cl.model_copy(update={"body_paragraphs": filtered_paras})

        # Rebuild body from validated fields
        parts = [
            p for p in (cl.opening, *filtered_paras, cl.motivation, cl.closing) if p and p.strip()
        ]
        if parts:
            cl = cl.model_copy(update={"body": "\n\n".join(parts)})

        return cl

    def _parse_response(self, response: str) -> dict:
        """Parse the LLM response as JSON; fall back to plain prose.

        Raises:
            SelectionError: the response is empty after stripping.
        """
        cleaned = _clean_json_response(response)
        try:
            data = json.loads(cleaned)
        except Exception as json_exc:
            paragraphs = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
            if not paragraphs:
                raise SelectionError("LLM returned empty cover letter") from json_exc
            if len(paragraphs) == 1:
                return {"opening": paragraphs[0]}
            return {"opening": paragraphs[0], "body_paragraphs": paragraphs[1:]}
        if not isinstance(data, dict):
            raise SelectionError(f"Expected JSON object, got {type(data).__name__}")
        return data

    def _build_content(
        self,
        data: dict,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None,
        language: str,
        addressee: str | None,
    ) -> CoverLetterContent:
        """Assemble a CoverLetterContent from the structured JSON response."""
        opening = _normalise_dashes(str(data.get("opening") or "")).strip()
        body_paras = [
            _normalise_dashes(str(p)).strip()
            for p in data.get("body_paragraphs") or []
            if str(p).strip()
        ]
        motivation = _normalise_dashes(str(data.get("motivation") or "")).strip()
        closing = _normalise_dashes(str(data.get("closing") or "")).strip()

        parts = [p for p in (opening, *body_paras, motivation, closing) if p]
        if not parts:
            raise SelectionError("LLM returned empty cover letter body")

        return CoverLetterContent(
            body="\n\n".join(parts),
            company=parsed_jd.company if parsed_jd else None,
            role=parsed_jd.title if parsed_jd else None,
            language=language,
            addressee=addressee,
            salutation=build_salutation(language, addressee),
            sign_off=build_sign_off(language),
            author_name=content.personal.name if content.personal else None,
            opening=opening,
            body_paragraphs=body_paras,
            motivation=motivation,
            closing=closing,
        )

    def _build_user_message(
        self,
        content: ResolvedContent,
        parsed_jd: ParsedJD | None,
        language: str,
        research_evidence: str = "",
    ) -> str:
        """Build user prompt from content, JD, and optional research evidence."""
        parts: list[str] = []

        if research_evidence:
            parts.append(
                "Researched official-source evidence about the company. Company-"
                "specific statements may use ONLY these quotes (attribute the "
                "source URL) or facts from the job description; anything else "
                "must carry the unverified-company placeholder.\n" + research_evidence
            )

        # Candidate info
        if content.personal:
            parts.append(f"Candidate: {content.personal.name}")

        # Job context
        if parsed_jd:
            jd_parts = []
            if parsed_jd.title:
                jd_parts.append(f"Role: {parsed_jd.title}")
            if parsed_jd.company:
                jd_parts.append(f"Company: {parsed_jd.company}")
            if parsed_jd.contact_name:
                jd_parts.append(f"Addressee: {parsed_jd.contact_name}")
            required = [s.name for s in parsed_jd.required_skills[:10]]
            if required:
                jd_parts.append(f"Key Requirements: {', '.join(required)}")
            if parsed_jd.industry_keywords:
                jd_parts.append(f"Industry: {', '.join(parsed_jd.industry_keywords[:5])}")
            if jd_parts:
                parts.append("Job:\n" + "\n".join(jd_parts))
        elif content.job_description:
            parts.append(f"Job Description:\n{content.job_description[:500]}")

        # Key experiences
        exp_summaries = []
        for exp in content.experiences[:4]:
            bullets_str = "; ".join(exp.bullets[:2])
            exp_summaries.append(f"- {exp.role} at {exp.company}: {bullets_str}")
        if exp_summaries:
            parts.append("Key Experiences:\n" + "\n".join(exp_summaries))

        # Skills
        if content.skills:
            all_skills = []
            for skills_list in content.skills.values():
                all_skills.extend(skills_list)
            if all_skills:
                parts.append(f"Skills: {', '.join(all_skills[:15])}")

        parts.append(f"Write the cover letter in this language: {language}.")
        return "\n\n".join(parts)


# ── renderer ───────────────────────────────────────────────────────────────────


_DEFAULT_COVER_LETTER_MANIFEST = TemplateManifest(name="cover_letter", page_limit=1)


def _count_pdf_pages(pdf_bytes: bytes) -> int:
    return len(PdfReader(io.BytesIO(pdf_bytes)).pages)


class CoverLetterRenderer:
    """Renders CoverLetterContent to a 1-page PDF via templates/cover_letter/.

    The renderer is independent of the CV Renderer: it renders the cover
    letter template with Jinja2, compiles it with the template manifest's
    compile command, counts pages, and can verify the result (page limit +
    style checks).
    """

    def __init__(
        self,
        templates_dir: Path | str = Path("templates"),
        manifest: TemplateManifest | None = None,
    ) -> None:
        self._templates_dir = Path(templates_dir)
        self._manifest = manifest or self._load_manifest()
        self._template_logged = False
        self._env = Environment(
            loader=FileSystemLoader(str(self._templates_dir)),
            undefined=StrictUndefined,
            autoescape=False,
        )
        self._env.filters["te"] = _typst_escape
        self._env.filters["te_par"] = _escape_paragraph

    def _load_manifest(self) -> TemplateManifest:
        manifest_path = self._templates_dir / "cover_letter" / "manifest.toml"
        try:
            manifest = load_template_manifest(manifest_path)
            log_file_loaded(
                logger,
                "cover_letter_manifest",
                manifest_path,
                template_name=manifest.name,
                compile_cmd=manifest.compile_cmd,
            )
            return manifest
        except Exception as exc:
            logger.warning("Cover letter manifest unavailable (%s); using defaults", exc)
            return _DEFAULT_COVER_LETTER_MANIFEST

    @property
    def manifest(self) -> TemplateManifest:
        return self._manifest

    @property
    def page_limit(self) -> int:
        return self._manifest.page_limit

    def render(self, content: CoverLetterContent, tmp_dir: Path) -> tuple[bytes, int]:
        """Render cover letter content to (pdf_bytes, page_count).

        Raises:
            TemplateNotFoundError: cover letter template cannot be found.
            RenderError: Jinja2 or Typst compilation fails.
        """
        typ_source = self._render_template(content)
        source_path = tmp_dir / f"cover_letter{self._manifest.source_ext}"
        source_path.write_text(typ_source, encoding="utf-8")
        try:
            pdf_path = run_compile(self._manifest.compile_cmd, source_path, tmp_dir)
        except Exception as exc:
            raise RenderError(f"Cover letter compile failed: {exc}") from exc
        pdf_bytes = pdf_path.read_bytes()
        page_count = _count_pdf_pages(pdf_bytes)
        log_event(
            logger,
            logging.INFO,
            "render_completed",
            "Cover letter PDF rendered",
            template="cover_letter/main.typ",
            compiler=f"manifest:{self._manifest.compile_cmd}",
            pages=page_count,
            pdf_bytes=len(pdf_bytes),
            source_chars=len(typ_source),
        )
        return pdf_bytes, page_count

    def _render_template(self, content: CoverLetterContent) -> str:
        """Return the rendered .typ string. Independently testable without Typst."""
        try:
            template = self._env.get_template("cover_letter/main.typ")
        except TemplateNotFound as exc:
            raise TemplateNotFoundError(
                f"Template 'cover_letter/main.typ' not found in {self._templates_dir}"
            ) from exc
        if not self._template_logged:
            template_path = Path(
                getattr(template, "filename", None)
                or (self._templates_dir / "cover_letter" / "main.typ")
            )
            log_file_loaded(
                logger,
                "cover_letter_template",
                template_path,
                template_name="cover_letter/main.typ",
            )
            self._template_logged = True
        paragraphs = [p.strip() for p in content.body.split("\n\n") if p.strip()]
        if not paragraphs and content.body.strip():
            paragraphs = [content.body.strip()]
        try:
            return template.render(
                language=content.language,
                salutation=content.salutation,
                paragraphs=paragraphs,
                sign_off=content.sign_off,
                author=content.author_name or "",
            )
        except Exception as exc:
            raise RenderError(f"Cover letter Jinja2 rendering failed: {exc}") from exc

    def verify(
        self,
        pdf_bytes: bytes,
        expected_pages: int | None = None,
    ) -> VerificationResult:
        """Verify the rendered PDF: page limit + template rules + style checks."""
        return verify_pdf_output(
            pdf_bytes,
            expected_pages or self.page_limit,
            template_manifest=self._manifest.to_verifier_dict(),
        )
