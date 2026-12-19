"""Unit tests for master profile service."""

from __future__ import annotations

import pytest

from src.domain.models import (
    EditOperation,
    EducationItem,
    ExperienceItem,
    MasterExperience,
    PersonalInfo,
    ProjectItem,
)
from src.domain.services.master_profile_service import MasterProfileService


@pytest.fixture
def service() -> MasterProfileService:
    """Create a service instance."""
    return MasterProfileService()


@pytest.fixture
def sample_master() -> MasterExperience:
    """Create a sample master experience."""
    return MasterExperience(
        experiences=[
            ExperienceItem(
                id="google",
                role="Software Engineer",
                company="Google",
                date="2020 - 2022",
                bullets=["Built search features"],
                keywords=["python", "java"],
                priority=0.8,
            )
        ],
        personal=PersonalInfo(
            name="John Doe",
            email="john@example.com",
            phone="+1234567890",
        ),
        skills={"programming": ["python", "java"], "tools": ["git", "docker"]},
    )


class TestMasterProfileService:
    def test_parse_add_experience(self, service: MasterProfileService) -> None:
        """Test parsing add experience command."""
        ops = service.parse_update_command(
            "Add experience at Microsoft as Product Manager from 2022 to 2024"
        )
        assert len(ops) == 1
        op = ops[0]
        assert op.operation == "add"
        assert op.target == "experience"
        assert op.value["company"] == "Microsoft"
        assert op.value["role"] == "Product Manager"
        assert op.value["date"] == "2022 - 2024"

    def test_parse_add_skill(self, service: MasterProfileService) -> None:
        """Test parsing add skill command."""
        ops = service.parse_update_command("Add skill React to frontend")
        assert len(ops) == 1
        op = ops[0]
        assert op.operation == "add"
        assert op.target == "skill"
        assert op.value["category"] == "frontend"
        assert op.value["skills"] == ["React"]

    def test_parse_remove_specific_skill(self, service: MasterProfileService) -> None:
        ops = service.parse_update_command("Remove skill Rust from programming")
        assert len(ops) == 1
        assert ops[0].operation == "remove"
        assert ops[0].target == "skill"
        assert ops[0].target_id == "programming"
        assert ops[0].value == "Rust"

    def test_parse_remove_experience(self, service: MasterProfileService) -> None:
        """Test parsing remove experience command."""
        ops = service.parse_update_command("Remove experience at Google")
        assert len(ops) == 1
        op = ops[0]
        assert op.operation == "remove"
        assert op.target == "experience"
        assert op.target_id == "google"

    def test_parse_modify_personal(self, service: MasterProfileService) -> None:
        """Test parsing modify personal info command."""
        ops = service.parse_update_command("Update email to john.doe@example.com")
        assert len(ops) == 1
        op = ops[0]
        assert op.operation == "modify"
        assert op.target == "personal"
        assert op.field == "email"
        assert op.value == "john.doe@example.com"

    def test_apply_add_experience(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test applying add experience operation."""
        op = EditOperation(
            operation="add",
            target="experience",
            value={
                "id": "microsoft",
                "role": "Product Manager",
                "company": "Microsoft",
                "date": "2022 - 2024",
                "bullets": [],
                "keywords": [],
                "priority": 0.7,
            },
        )
        updated = service.apply_operations(sample_master, [op])
        assert len(updated.experiences) == 2
        assert updated.experiences[1].company == "Microsoft"

    def test_apply_remove_experience(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test applying remove experience operation."""
        op = EditOperation(
            operation="remove",
            target="experience",
            target_id="google",
        )
        updated = service.apply_operations(sample_master, [op])
        assert len(updated.experiences) == 0

    def test_apply_modify_experience(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test applying modify experience operation."""
        op = EditOperation(
            operation="modify",
            target="experience",
            target_id="google",
            field="role",
            value="Senior Software Engineer",
        )
        updated = service.apply_operations(sample_master, [op])
        assert updated.experiences[0].role == "Senior Software Engineer"

    def test_apply_add_skill(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test applying add skill operation."""
        op = EditOperation(
            operation="add",
            target="skill",
            value={"category": "frontend", "skills": ["React", "Vue"]},
        )
        updated = service.apply_operations(sample_master, [op])
        assert "frontend" in updated.skills
        assert updated.skills["frontend"] == ["React", "Vue"]

    def test_apply_remove_skill(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test applying remove skill operation."""
        op = EditOperation(
            operation="remove",
            target="skill",
            target_id="programming",
        )
        updated = service.apply_operations(sample_master, [op])
        assert "programming" not in updated.skills

    def test_apply_remove_specific_skill(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        op = EditOperation(
            operation="remove",
            target="skill",
            target_id="programming",
            value="PYTHON",
        )
        updated = service.apply_operations(sample_master, [op])
        assert updated.skills == {"programming": ["java"], "tools": ["git", "docker"]}
        assert sample_master.skills == {
            "programming": ["python", "java"],
            "tools": ["git", "docker"],
        }

    def test_apply_remove_last_skill_removes_category(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        op = EditOperation(
            operation="remove",
            target="skill",
            target_id="programming",
            value="python",
        )
        updated = service.apply_operations(
            sample_master,
            [
                op,
                EditOperation(
                    operation="remove",
                    target="skill",
                    target_id="programming",
                    value="java",
                ),
            ],
        )
        assert "programming" not in updated.skills

    def test_apply_modify_personal(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test applying modify personal info operation."""
        op = EditOperation(
            operation="modify",
            target="personal",
            field="email",
            value="newemail@example.com",
        )
        updated = service.apply_operations(sample_master, [op])
        assert updated.personal.email == "newemail@example.com"

    def test_invalid_operation(self, service: MasterProfileService) -> None:
        """Test invalid operation raises error."""
        with pytest.raises(ValueError, match="Invalid operation"):
            EditOperation(operation="invalid", target="experience")

    def test_invalid_target(self, service: MasterProfileService) -> None:
        """Test invalid target raises error."""
        with pytest.raises(ValueError, match="Invalid target"):
            EditOperation(operation="add", target="invalid")

    def test_add_requires_target_id_for_remove(self, service: MasterProfileService) -> None:
        """Test remove operation requires target_id."""
        with pytest.raises(ValueError, match="requires target_id"):
            EditOperation(operation="remove", target="experience")

    def test_modify_requires_field(self, service: MasterProfileService) -> None:
        """Test modify operation requires field."""
        with pytest.raises(ValueError, match="requires field"):
            EditOperation(operation="modify", target="experience", target_id="test")

    def test_infer_intent_add_experience(self, service: MasterProfileService) -> None:
        """Test intent inference for add experience."""
        ops = service.parse_update_command("I want to add a new job experience")
        assert len(ops) == 1
        assert ops[0].operation == "add"
        assert ops[0].target == "experience"

    def test_infer_intent_add_skill(self, service: MasterProfileService) -> None:
        """Test intent inference for add skill."""
        ops = service.parse_update_command("Add a new skill")
        assert len(ops) == 1
        assert ops[0].operation == "add"
        assert ops[0].target == "skill"

    def test_cannot_infer_intent(self, service: MasterProfileService) -> None:
        """Test cannot infer intent raises error."""
        with pytest.raises(ValueError, match="Could not parse command"):
            service.parse_update_command("This is a random sentence")

    def test_parse_empty_string_raises(self, service: MasterProfileService) -> None:
        """Test empty string raises ValueError."""
        with pytest.raises(ValueError):
            service.parse_update_command("")

    def test_parse_add_project(self, service: MasterProfileService) -> None:
        """Test parsing add project command."""
        ops = service.parse_update_command("Add new project Portfolio Website with React and Node")
        assert len(ops) == 1
        assert ops[0].operation == "add"
        assert ops[0].target == "project"
        assert ops[0].value["name"] == "Portfolio Website"

    def test_parse_remove_project(self, service: MasterProfileService) -> None:
        """Test parsing remove project command."""
        ops = service.parse_update_command("Remove project Portfolio Website")
        assert len(ops) == 1
        assert ops[0].operation == "remove"
        assert ops[0].target == "project"
        assert ops[0].target_id == "Portfolio Website"

    def test_parse_add_education(self, service: MasterProfileService) -> None:
        """Test parsing add education command."""
        ops = service.parse_update_command(
            "Add education MSc Computer Science at MIT from 2018 to 2020"
        )
        assert len(ops) == 1
        assert ops[0].operation == "add"
        assert ops[0].target == "education"
        assert ops[0].value["degree"] == "MSc Computer Science"

    def test_parse_remove_education(self, service: MasterProfileService) -> None:
        """Test parsing remove education command."""
        ops = service.parse_update_command("Remove education at MIT")
        assert len(ops) == 1
        assert ops[0].operation == "remove"
        assert ops[0].target == "education"

    def test_infer_intent_add_project(self, service: MasterProfileService) -> None:
        """Test intent inference for add project."""
        ops = service.parse_update_command("I want to add a new project")
        assert len(ops) == 1
        assert ops[0].operation == "add"
        assert ops[0].target == "project"

    def test_infer_intent_add_education(self, service: MasterProfileService) -> None:
        """Test intent inference for add education."""
        ops = service.parse_update_command("Add education entry")
        assert len(ops) == 1
        assert ops[0].operation == "add"
        assert ops[0].target == "education"

    def test_apply_add_project(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test applying add project operation."""
        op = EditOperation(
            operation="add",
            target="project",
            value={"name": "Test Project", "date": "2023-01", "bullets": ["Did stuff"]},
        )
        updated = service.apply_operations(sample_master, [op])
        assert len(updated.projects) == 1
        assert updated.projects[0].name == "Test Project"

    def test_apply_remove_project(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test applying remove project operation."""
        master = sample_master.model_copy(deep=True)
        master.projects = [ProjectItem(name="Old", date="2022-01", bullets=[])]
        op = EditOperation(operation="remove", target="project", target_id="Old")
        updated = service.apply_operations(master, [op])
        assert len(updated.projects) == 0

    def test_apply_add_education(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test applying add education operation."""
        op = EditOperation(
            operation="add",
            target="education",
            value={
                "institution": "MIT",
                "location": "Cambridge",
                "degree": "PhD",
                "date": "2020-2024",
            },
        )
        updated = service.apply_operations(sample_master, [op])
        assert len(updated.education) == 1
        assert updated.education[0].institution == "MIT"

    def test_apply_remove_education(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test applying remove education operation."""
        master = sample_master.model_copy(deep=True)
        master.education = [
            EducationItem(institution="MIT", location="Cambridge", degree="PhD", date="2020-2024")
        ]
        op = EditOperation(operation="remove", target="education", target_id="MIT")
        updated = service.apply_operations(master, [op])
        assert len(updated.education) == 0

    def test_apply_unknown_target_raises(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test applying operation with unknown target raises ValueError."""
        op = EditOperation(
            operation="add",
            target="experience",
            value={
                "id": "test",
                "role": "X",
                "company": "Y",
                "date": "Z",
                "bullets": [],
                "keywords": [],
                "priority": 0.5,
            },
        )
        op = op.model_copy(update={"target": "nonexistent"})
        with pytest.raises(ValueError, match="Unknown target"):
            service.apply_operations(sample_master, [op])

    def test_apply_modify_experience_not_found(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test modify experience with non-existent ID raises ValueError."""
        op = EditOperation(
            operation="modify",
            target="experience",
            target_id="nonexistent",
            field="role",
            value="New Role",
        )
        with pytest.raises(ValueError, match="not found"):
            service.apply_operations(sample_master, [op])

    def test_add_experience_minimal_input(self, service: MasterProfileService) -> None:
        """Test parsing minimal add experience command."""
        ops = service.parse_update_command("Add experience at Amazon")
        assert len(ops) == 1
        assert ops[0].operation == "add"
        assert ops[0].target == "experience"
        assert "Amazon" in str(ops[0].value.get("company", ""))
