"""Master profile service — business logic for editing master profiles."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from ..feedback import AuditMetadata, CandidateCorrection
from ..models import (
    EditOperation,
    EducationItem,
    ExperienceItem,
    MasterEnvelope,
    MasterEnvelopeMeta,
    MasterExperience,
    PersonalInfo,
    ProjectItem,
)


class MasterProfileService:
    """Service for editing master profiles via natural language commands."""

    def __init__(self) -> None:
        """Initialize the service with NLU patterns."""
        self._patterns = self._build_patterns()

    def parse_update_command(self, text: str) -> list[EditOperation]:
        """Parse natural language update command into edit operations.

        Args:
            text: Natural language command (e.g., "Add new experience at Google as Software Engineer")

        Returns:
            List of edit operations to apply

        Raises:
            ValueError: If command cannot be parsed
        """
        text = text.strip()

        # Try to match patterns
        for pattern_info in self._patterns:
            match = re.search(pattern_info["pattern"], text, re.IGNORECASE)
            if match:
                return pattern_info["handler"](match, text)

        # If no pattern matches, try to infer intent
        return self._infer_intent(text)

    def apply_operations(
        self, master: MasterExperience, ops: list[EditOperation]
    ) -> MasterExperience:
        """Apply edit operations to master profile.

        Args:
            master: Original master profile
            ops: List of edit operations

        Returns:
            Updated master profile

        Raises:
            ValueError: If operation cannot be applied
        """
        # Create a copy of the master profile
        updated = master.model_copy(deep=True)

        for op in ops:
            if op.target == "experience":
                updated = self._apply_experience_operation(updated, op)
            elif op.target == "skill":
                updated = self._apply_skill_operation(updated, op)
            elif op.target == "project":
                updated = self._apply_project_operation(updated, op)
            elif op.target == "education":
                updated = self._apply_education_operation(updated, op)
            elif op.target == "personal":
                updated = self._apply_personal_operation(updated, op)
            else:
                raise ValueError(f"Unknown target: {op.target}")

        return updated

    def apply_candidate_correction(
        self,
        envelope: MasterEnvelope,
        correction: CandidateCorrection,
        *,
        actor: str,
        audit: AuditMetadata,
    ) -> MasterEnvelope:
        """Return a validated envelope with one confirmed fact correction applied.

        ``actor`` and ``audit`` are required so callers cannot bypass the audit
        contract. Their durable record is the linked immutable feedback event.
        """
        if not actor.strip() or not audit.get("feedback_event_id"):
            raise ValueError("Candidate correction requires actor and feedback event audit data")
        master = envelope.master_experience.model_copy(deep=True)
        current = self._read_fact(master, correction.fact_path)
        if current != correction.current_value:
            raise ValueError(
                f"Correction current value mismatch at {correction.fact_path!r}: {current!r}"
            )
        updated_master = self._write_fact(master, correction)
        provenance = dict(envelope.provenance)
        provenance[self._provenance_path(correction.fact_path)] = "user_confirmed"
        metadata = envelope.metadata.model_copy(
            update={"updated": datetime.now(UTC).isoformat(timespec="seconds")}
        )
        return envelope.model_copy(
            update={
                "master_experience": MasterExperience.model_validate(updated_master.model_dump()),
                "metadata": MasterEnvelopeMeta.model_validate(metadata.model_dump()),
                "provenance": provenance,
            },
            deep=True,
        )

    @staticmethod
    def _read_fact(master: MasterExperience, fact_path: str) -> Any:
        parts = fact_path.split(".")
        if len(parts) == 2 and parts[0] in {"identity", "personal"} and master.personal is not None:
            return getattr(master.personal, parts[1])
        if len(parts) == 3 and parts[0] == "experience":
            experience = next((item for item in master.experiences if item.id == parts[1]), None)
            if experience is not None:
                return getattr(experience, parts[2])
        if len(parts) == 4 and parts[0] == "experience" and parts[2] == "bullets":
            experience = next((item for item in master.experiences if item.id == parts[1]), None)
            if experience is not None:
                return experience.bullets[int(parts[3])]
        raise ValueError(f"Unsupported or missing candidate fact path: {fact_path!r}")

    @classmethod
    def _write_fact(
        cls, master: MasterExperience, correction: CandidateCorrection
    ) -> MasterExperience:
        parts = correction.fact_path.split(".")
        if len(parts) == 2 and parts[0] in {"identity", "personal"} and master.personal is not None:
            setattr(master.personal, parts[1], correction.proposed_value)
            return master
        if len(parts) == 3 and parts[0] == "experience":
            experience = next((item for item in master.experiences if item.id == parts[1]), None)
            if experience is not None:
                setattr(experience, parts[2], correction.proposed_value)
                return master
        if len(parts) == 4 and parts[0] == "experience" and parts[2] == "bullets":
            experience = next((item for item in master.experiences if item.id == parts[1]), None)
            if experience is not None:
                experience.bullets[int(parts[3])] = str(correction.proposed_value)
                return master
        raise ValueError(f"Unsupported or missing candidate fact path: {correction.fact_path!r}")

    @staticmethod
    def _provenance_path(fact_path: str) -> str:
        parts = fact_path.split(".")
        if len(parts) == 2 and parts[0] in {"identity", "personal"}:
            return f"identity:{parts[1]}"
        if len(parts) == 4 and parts[0] == "experience" and parts[2] == "bullets":
            return f"experience:{parts[1]}:bullet:{parts[3]}"
        return ":".join(parts)

    def _apply_experience_operation(
        self, master: MasterExperience, op: EditOperation
    ) -> MasterExperience:
        """Apply experience operation."""
        if op.operation == "add":
            if not isinstance(op.value, dict):
                raise ValueError("Add experience requires dict value")
            exp = ExperienceItem(**op.value)
            master.experiences.append(exp)
        elif op.operation == "remove":
            master.experiences = [e for e in master.experiences if e.id != op.target_id]
        elif op.operation == "modify":
            for exp in master.experiences:
                if exp.id == op.target_id:
                    if op.field and op.value is not None:
                        setattr(exp, op.field, op.value)
                    break
            else:
                raise ValueError(f"Experience {op.target_id} not found")

        return master

    def _apply_skill_operation(
        self, master: MasterExperience, op: EditOperation
    ) -> MasterExperience:
        """Apply skill operation."""
        if not master.skills:
            master.skills = {}

        if op.operation == "add":
            if not isinstance(op.value, dict):
                raise ValueError("Add skill requires dict value")
            category = op.value.get("category")
            skills = op.value.get("skills", [])
            if not category or not skills:
                raise ValueError("Add skill requires 'category' and 'skills' keys")
            if category not in master.skills:
                master.skills[category] = []
            master.skills[category].extend(skills)
        elif op.operation == "remove":
            if not op.target_id:
                raise ValueError("Remove skill requires target_id (category)")
            if op.target_id in master.skills:
                if isinstance(op.value, str):
                    remaining = [
                        skill
                        for skill in master.skills[op.target_id]
                        if skill.casefold() != op.value.strip().casefold()
                    ]
                    if remaining:
                        master.skills[op.target_id] = remaining
                    else:
                        del master.skills[op.target_id]
                else:
                    del master.skills[op.target_id]
        elif op.operation == "modify":
            if not op.target_id:
                raise ValueError("Modify skill requires target_id (category)")
            if op.target_id in master.skills:
                master.skills[op.target_id] = op.value

        return master

    def _apply_project_operation(
        self, master: MasterExperience, op: EditOperation
    ) -> MasterExperience:
        """Apply project operation."""
        if not master.projects:
            master.projects = []

        if op.operation == "add":
            if not isinstance(op.value, dict):
                raise ValueError("Add project requires dict value")
            project = ProjectItem(**op.value)
            master.projects.append(project)
        elif op.operation == "remove":
            master.projects = [p for p in master.projects if p.name != op.target_id]
        elif op.operation == "modify":
            for project in master.projects:
                if project.name == op.target_id:
                    if op.field and op.value is not None:
                        setattr(project, op.field, op.value)
                    break
            else:
                raise ValueError(f"Project {op.target_id} not found")

        return master

    def _apply_education_operation(
        self, master: MasterExperience, op: EditOperation
    ) -> MasterExperience:
        """Apply education operation."""
        if not master.education:
            master.education = []

        if op.operation == "add":
            if not isinstance(op.value, dict):
                raise ValueError("Add education requires dict value")
            education = EducationItem(**op.value)
            master.education.append(education)
        elif op.operation == "remove":
            master.education = [e for e in master.education if e.institution != op.target_id]
        elif op.operation == "modify":
            for education in master.education:
                if education.institution == op.target_id:
                    if op.field and op.value is not None:
                        setattr(education, op.field, op.value)
                    break
            else:
                raise ValueError(f"Education {op.target_id} not found")

        return master

    def _apply_personal_operation(
        self, master: MasterExperience, op: EditOperation
    ) -> MasterExperience:
        """Apply personal info operation."""
        if not master.personal:
            master.personal = PersonalInfo(name="")

        if op.operation == "modify":
            if op.field and op.value is not None:
                setattr(master.personal, op.field, op.value)
        elif op.operation == "add" and isinstance(op.value, dict):
            for key, value in op.value.items():
                if hasattr(master.personal, key):
                    setattr(master.personal, key, value)

        return master

    def _build_patterns(self) -> list[dict[str, Any]]:
        """Build regex patterns for common update commands."""
        patterns = [
            # Add experience
            {
                "pattern": r"add\s+(?:new\s+)?experience\s+(?:at\s+)?(.+?)(?:\s+as\s+(.+?))?(?:\s+from\s+(.+?))?(?:\s+to\s+(.+?))?$",
                "handler": self._parse_add_experience,
            },
            # Remove experience
            {
                "pattern": r"remove\s+experience\s+(?:at\s+)?(.+?)(?:\s+with\s+id\s+(.+?))?$",
                "handler": self._parse_remove_experience,
            },
            # Add skill
            {
                "pattern": r"add\s+(?:new\s+)?skill\s+(.+?)(?:\s+to\s+(.+?))?$",
                "handler": self._parse_add_skill,
            },
            # Remove skill
            {
                "pattern": r"remove\s+skill\s+(.+?)(?:\s+from\s+(.+?))?$",
                "handler": self._parse_remove_skill,
            },
            # Add project
            {
                "pattern": r"add\s+(?:new\s+)?project\s+(.+?)(?:\s+with\s+(.+?))?$",
                "handler": self._parse_add_project,
            },
            # Remove project
            {
                "pattern": r"remove\s+project\s+(.+?)(?:\s+with\s+(.+?))?$",
                "handler": self._parse_remove_project,
            },
            # Add education
            {
                "pattern": r"add\s+(?:new\s+)?education\s+(.+?)(?:\s+at\s+(.+?))?(?:\s+from\s+(.+?))?(?:\s+to\s+(.+?))?$",
                "handler": self._parse_add_education,
            },
            # Remove education
            {
                "pattern": r"remove\s+education\s+(?:at\s+)?(.+?)(?:\s+with\s+(.+?))?$",
                "handler": self._parse_remove_education,
            },
            # Modify personal info
            {
                "pattern": r"update\s+(?:my\s+)?(.+?)\s+to\s+(.+?)(?:\s+from\s+(.+?))?$",
                "handler": self._parse_modify_personal,
            },
        ]
        return patterns

    def _parse_add_experience(self, match: re.Match, text: str) -> list[EditOperation]:
        """Parse add experience command."""
        company = match.group(1).strip().title()  # Preserve case
        role = match.group(2).strip() if match.group(2) else "Unknown Role"
        start_date = match.group(3).strip() if match.group(3) else "Unknown"
        end_date = match.group(4).strip() if match.group(4) else "Present"

        # Generate ID from company name
        exp_id = re.sub(r"[^a-z0-9]", "_", company.lower()).strip("_")

        return [
            EditOperation(
                operation="add",
                target="experience",
                value={
                    "id": exp_id,
                    "role": role,
                    "company": company,
                    "date": f"{start_date} - {end_date}",
                    "bullets": [],
                    "keywords": [],
                    "priority": 0.5,
                },
            )
        ]

    def _parse_remove_experience(self, match: re.Match, text: str) -> list[EditOperation]:
        """Parse remove experience command."""
        company = match.group(1).strip()
        exp_id = match.group(2).strip() if match.group(2) else None

        if not exp_id:
            # Try to generate ID from company name
            exp_id = re.sub(r"[^a-z0-9]", "_", company.lower()).strip("_")

        return [
            EditOperation(
                operation="remove",
                target="experience",
                target_id=exp_id,
            )
        ]

    def _parse_add_skill(self, match: re.Match, text: str) -> list[EditOperation]:
        """Parse add skill command."""
        skill = match.group(1).strip()  # Preserve case
        category = match.group(2).strip() if match.group(2) else "general"

        return [
            EditOperation(
                operation="add",
                target="skill",
                value={"category": category, "skills": [skill]},
            )
        ]

    def _parse_remove_skill(self, match: re.Match, text: str) -> list[EditOperation]:
        """Parse remove skill command."""
        skill = match.group(1).strip()
        category = match.group(2).strip() if match.group(2) else "general"

        return [
            EditOperation(
                operation="remove",
                target="skill",
                target_id=category,
                value=skill,
            )
        ]

    def _parse_add_project(self, match: re.Match, text: str) -> list[EditOperation]:
        """Parse add project command."""
        name = match.group(1).strip()
        details = match.group(2).strip() if match.group(2) else ""

        return [
            EditOperation(
                operation="add",
                target="project",
                value={
                    "name": name,
                    "date": "Unknown",
                    "bullets": [],
                    "tech_used": details if details else None,
                },
            )
        ]

    def _parse_remove_project(self, match: re.Match, text: str) -> list[EditOperation]:
        """Parse remove project command."""
        name = match.group(1).strip()

        return [
            EditOperation(
                operation="remove",
                target="project",
                target_id=name,
            )
        ]

    def _parse_add_education(self, match: re.Match, text: str) -> list[EditOperation]:
        """Parse add education command."""
        degree = match.group(1).strip()
        institution = match.group(2).strip() if match.group(2) else "Unknown Institution"
        start_date = match.group(3).strip() if match.group(3) else "Unknown"
        end_date = match.group(4).strip() if match.group(4) else "Unknown"

        return [
            EditOperation(
                operation="add",
                target="education",
                value={
                    "institution": institution,
                    "location": "Unknown",
                    "degree": degree,
                    "date": f"{start_date} - {end_date}",
                },
            )
        ]

    def _parse_remove_education(self, match: re.Match, text: str) -> list[EditOperation]:
        """Parse remove education command."""
        institution = match.group(1).strip()

        return [
            EditOperation(
                operation="remove",
                target="education",
                target_id=institution,
            )
        ]

    def _parse_modify_personal(self, match: re.Match, text: str) -> list[EditOperation]:
        """Parse modify personal info command."""
        field = match.group(1).strip()
        value = match.group(2).strip()

        # Map common field names to model fields
        field_map = {
            "name": "name",
            "email": "email",
            "phone": "phone",
            "location": "location",
            "linkedin": "linkedin",
            "github": "github",
            "portfolio": "portfolio",
        }

        model_field = field_map.get(field.lower(), field.lower())

        return [
            EditOperation(
                operation="modify",
                target="personal",
                field=model_field,
                value=value,
            )
        ]

    def _infer_intent(self, text: str) -> list[EditOperation]:
        """Infer intent from text when no pattern matches."""
        # Simple keyword-based inference (case-insensitive)
        text_lower = text.lower()
        if "add" in text_lower:
            # Try to extract what to add
            if "experience" in text_lower or "job" in text_lower:
                return [
                    EditOperation(
                        operation="add",
                        target="experience",
                        value={
                            "id": "unknown",
                            "role": "Unknown Role",
                            "company": "Unknown Company",
                            "date": "Unknown",
                            "bullets": [],
                            "keywords": [],
                            "priority": 0.5,
                        },
                    )
                ]
            elif "skill" in text_lower:
                return [
                    EditOperation(
                        operation="add",
                        target="skill",
                        value={"category": "general", "skills": ["unknown"]},
                    )
                ]
            elif "project" in text_lower:
                return [
                    EditOperation(
                        operation="add",
                        target="project",
                        value={
                            "name": "Unknown Project",
                            "date": "Unknown",
                            "bullets": [],
                        },
                    )
                ]
            elif "education" in text_lower:
                return [
                    EditOperation(
                        operation="add",
                        target="education",
                        value={
                            "institution": "Unknown Institution",
                            "location": "Unknown",
                            "degree": "Unknown Degree",
                            "date": "Unknown",
                        },
                    )
                ]

        # If we can't infer, raise an error
        raise ValueError(f"Could not parse command: {text}")
