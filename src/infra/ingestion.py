"""IngestionAgent — parses PDF/text into MasterExperience YAML.

Extracts personal info, work experiences, education, skills, and projects
from unstructured text (PDF or plain text) using LLM.

Dependency rule: domain/ + application/ports + infra/llm.
"""

from __future__ import annotations

import json
import logging
import re

from ..application.ports import LLMClientPort
from ..domain.exceptions import IngestionError
from ..domain.models import (
    EducationItem,
    ExperienceItem,
    MasterExperience,
    PersonalInfo,
    ProjectItem,
)
from .skill_loader import load_skill_prompt_or_default

logger = logging.getLogger(__name__)

_FALLBACK_INGESTION_PROMPT = (
    "You are a professional resume parser. You will receive raw text extracted "
    "from a resume or CV document.\n"
    "Parse it into a structured JSON object with the following schema:\n"
    "{\n"
    '  "personal": {\n'
    '    "name": "string",\n'
    '    "location": "string or null",\n'
    '    "email": "string or null",\n'
    '    "phone": "string or null",\n'
    '    "linkedin": "string or null",\n'
    '    "github": "string or null",\n'
    '    "portfolio": "string or null"\n'
    "  },\n"
    '  "skills": {"Category Name": ["skill1", "skill2"]},\n'
    '  "experiences": [\n'
    "    {\n"
    '      "id": "exp-001",\n'
    '      "role": "Job Title",\n'
    '      "company": "Company Name",\n'
    '      "date": "Start – End",\n'
    '      "bullets": ["Achievement 1", "Achievement 2"],\n'
    '      "keywords": ["tech1", "tech2"],\n'
    '      "priority": 0.8\n'
    "    }\n"
    "  ],\n"
    '  "projects": [\n'
    "    {\n"
    '      "name": "Project Name",\n'
    '      "date": "Date Range",\n'
    '      "bullets": ["Description"],\n'
    '      "tech_used": "Technologies used",\n'
    '      "url": "URL or null"\n'
    "    }\n"
    "  ],\n"
    '  "education": [\n'
    "    {\n"
    '      "institution": "University Name",\n'
    '      "location": "City, Country",\n'
    '      "degree": "Degree Title",\n'
    '      "date": "Start – End"\n'
    "    }\n"
    "  ]\n"
    "}\n\n"
    "Rules:\n"
    "1. Generate sequential IDs: exp-001, exp-002, etc.\n"
    "2. Assign priority based on recency and seniority (0.0–1.0). "
    "Most recent senior roles get highest priority.\n"
    "3. Extract keywords (technologies, tools, languages) from each experience.\n"
    "4. Group skills by category (Languages, Frameworks, Cloud, etc.).\n"
    "5. Keep bullets concise and factual — do not invent information.\n"
    "6. Return ONLY valid JSON. No explanation, no markdown."
)

INGESTION_SYSTEM_PROMPT = load_skill_prompt_or_default(
    "ingestion", _FALLBACK_INGESTION_PROMPT
)


def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract text from a PDF file using pypdf."""
    try:
        from pypdf import PdfReader

        reader = PdfReader(pdf_path)
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages)
    except Exception as exc:
        raise IngestionError(f"Failed to extract text from PDF: {exc}") from exc


class IngestionAgent:
    """Parses unstructured resume text into a validated MasterExperience.

    Example::

        agent = IngestionAgent(llm=llm_client)
        master = agent.ingest(raw_text)
    """

    def __init__(self, llm: LLMClientPort) -> None:
        self._llm = llm

    def ingest(self, text: str) -> MasterExperience:
        """Parse raw text into a validated MasterExperience.

        Raises:
            IngestionError: if parsing or validation fails.
        """
        if not text or not text.strip():
            raise IngestionError("Empty input text")

        for attempt in range(2):
            try:
                response = self._llm.complete(
                    system=INGESTION_SYSTEM_PROMPT,
                    user=text.strip(),
                )
                cleaned = self._clean_json_response(response)
                data = json.loads(cleaned)
                return self._validate_and_build(data)
            except IngestionError:
                raise
            except Exception as exc:
                if attempt == 0:
                    logger.warning("Ingestion parse failed, retrying: %s", exc)
                    continue
                raise IngestionError(
                    f"Failed to parse resume text after retry: {exc}"
                ) from exc

        raise IngestionError("Ingestion failed after all attempts")  # unreachable

    def _clean_json_response(self, response: str) -> str:
        """Strip markdown code fences if present."""
        text = response.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*\n?", "", text)
            text = re.sub(r"\n?```\s*$", "", text)
        return text.strip()

    def _validate_and_build(self, data: dict) -> MasterExperience:
        """Build and validate MasterExperience from parsed JSON."""
        try:
            personal = None
            if "personal" in data and data["personal"]:
                personal = PersonalInfo.model_validate(data["personal"])

            experiences = []
            for i, exp_data in enumerate(data.get("experiences", [])):
                if "id" not in exp_data:
                    exp_data["id"] = f"exp-{i + 1:03d}"
                if "priority" not in exp_data:
                    exp_data["priority"] = max(0.1, 1.0 - (i * 0.15))
                exp_data["priority"] = max(0.0, min(1.0, float(exp_data["priority"])))
                experiences.append(ExperienceItem.model_validate(exp_data))

            if not experiences:
                raise IngestionError("No experiences found in input text")

            projects = None
            if "projects" in data and data["projects"]:
                projects = [ProjectItem.model_validate(p) for p in data["projects"]]

            education = None
            if "education" in data and data["education"]:
                education = [EducationItem.model_validate(e) for e in data["education"]]

            skills = data.get("skills")
            if isinstance(skills, dict):
                skills = {k: [str(s) for s in v] for k, v in skills.items() if v}
            else:
                skills = None

            return MasterExperience(
                experiences=experiences,
                personal=personal,
                skills=skills,
                projects=projects,
                education=education,
            )
        except IngestionError:
            raise
        except Exception as exc:
            raise IngestionError(f"Validation failed: {exc}") from exc
