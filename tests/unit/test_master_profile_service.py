"""Unit tests for master profile service."""

from __future__ import annotations

import pytest
from pathlib import Path

from src.domain.models import (
    EditOperation,
    MasterExperience,
    ExperienceItem,
    PersonalInfo,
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
