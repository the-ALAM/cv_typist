"""Integration tests for master profile service."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from src.domain.models import MasterExperience
from src.domain.services.master_profile_service import MasterProfileService
from src.infra.loader import load_master, save_master


@pytest.fixture
def service() -> MasterProfileService:
    """Create a service instance."""
    return MasterProfileService()


@pytest.fixture
def sample_master() -> MasterExperience:
    """Create a sample master experience."""
    return MasterExperience(
        experiences=[],
        personal={"name": "Test User"},
        skills={},
    )


class TestMasterProfileServiceIntegration:
    def test_save_and_load_master(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test saving and loading master profile."""
        with tempfile.TemporaryDirectory() as temp_dir:
            # Save master
            path = Path(temp_dir) / "master.yaml"
            save_master(sample_master, path)

            # Load master
            loaded = load_master(path)

            # Verify
            assert loaded.personal.name == "Test User"
            assert loaded.experiences == []
            assert loaded.skills == {}

    def test_edit_and_save_master(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test editing master profile and saving."""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.yaml"

            # Save initial master
            save_master(sample_master, path)

            # Load master
            loaded = load_master(path)

            # Edit master
            from src.domain.models import EditOperation

            op = EditOperation(
                operation="add",
                target="experience",
                value={
                    "id": "test",
                    "role": "Test Role",
                    "company": "Test Company",
                    "date": "2020 - 2022",
                    "bullets": ["Test bullet"],
                    "keywords": ["test"],
                    "priority": 0.5,
                },
            )
            updated = service.apply_operations(loaded, [op])

            # Save updated master
            save_master(updated, path)

            # Load and verify
            final = load_master(path)
            assert len(final.experiences) == 1
            assert final.experiences[0].company == "Test Company"

    def test_parse_and_apply(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test parsing natural language and applying operations."""
        # Parse command
        ops = service.parse_update_command(
            "Add experience at TestCorp as Developer from 2020 to 2022"
        )

        # Apply operations
        updated = service.apply_operations(sample_master, ops)

        # Verify
        assert len(updated.experiences) == 1
        assert updated.experiences[0].company == "Testcorp"
        assert updated.experiences[0].role == "Developer"

    def test_full_edit_cycle(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test complete edit cycle: NL -> parse -> apply -> save -> reload -> verify."""
        ops = service.parse_update_command(
            "Add experience at Google as Software Engineer from 2020 to 2022"
        )
        updated = service.apply_operations(sample_master, ops)

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "master.yaml"
            save_master(updated, path)
            reloaded = load_master(path)

            assert len(reloaded.experiences) == 1
            assert reloaded.experiences[0].company == "Google"
            assert reloaded.experiences[0].role == "Software Engineer"

    def test_full_edit_cycle_multiple_ops(
        self, service: MasterProfileService, sample_master: MasterExperience
    ) -> None:
        """Test multiple operations in sequence: add skill, then add experience."""
        ops1 = service.parse_update_command("Add skill Python to Languages")
        updated = service.apply_operations(sample_master, ops1)
        assert "Languages" in updated.skills
        assert "Python" in updated.skills["Languages"]

        ops2 = service.parse_update_command(
            "Add experience at Google as Engineer from 2020 to 2022"
        )
        updated2 = service.apply_operations(updated, ops2)
        assert len(updated2.experiences) == 1
        assert updated2.experiences[0].company == "Google"
        assert "Languages" in updated2.skills
