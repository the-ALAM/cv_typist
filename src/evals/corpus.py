"""Synthetic scenario corpus (CVT-22.4) — 12 profile-safe scenarios.

All fixtures are synthetic (example.com emails, invented companies).
Scenarios 1-4 exercise timeline gates; 5 grounding; 6-8 style gates
(via crafted text rendered through the real template); 9-11 PDF/ATS
verification gates; 12 the artifact-manifest gate. Trap scenarios declare
``expect_pass=False`` so every hard gate is proven able to fail
independently.
"""

from __future__ import annotations

from ..domain.models import ExperienceItem, MasterExperience, PersonalInfo
from .models import EvalScenario, GateExpectation, TimelineExpectation


def _exp(
    id: str,
    role: str,
    company: str,
    date: str,
    bullets: list[str],
    priority: float = 0.8,
) -> ExperienceItem:
    return ExperienceItem(
        id=id, role=role, company=company, date=date, bullets=bullets, priority=priority
    )


def _master(exps: list[ExperienceItem], personal: PersonalInfo | None = None) -> MasterExperience:
    if personal is None:
        personal = PersonalInfo(
            name="Synthetic Candidate",
            location="Berlin",
            email="candidate@example.com",
        )
    return MasterExperience(experiences=exps, personal=personal)


def _base_master() -> MasterExperience:
    return _master(
        [
            _exp(
                "exp-1",
                "Backend Engineer",
                "SynthCorp",
                "2021-01 - 2023-06",
                ["Built Python services serving 2M requests per day"],
            ),
            _exp(
                "exp-2",
                "Platform Engineer",
                "MockSoft",
                "2023-07 - 2024-12",
                ["Reduced deployment time by 40 percent"],
            ),
        ]
    )


_BASE_JD = (
    "Senior Python Engineer at ExampleCorp. Required skills: Python. "
    "Preferred: kubernetes. You will build backend services and own reliability."
)


def corpus() -> list[EvalScenario]:
    return [
        # ── Timeline gates ─────────────────────────────────────────────
        EvalScenario(
            id="baseline-clean",
            description="Straightforward synthetic profile; every gate passes",
            master=_base_master(),
            jd_text=_BASE_JD,
            as_of="2025-01-01",
            timeline=TimelineExpectation(total_months=48),
            expectations=[
                GateExpectation(gate="timeline_total_months"),
                GateExpectation(gate="timeline_warnings"),
                GateExpectation(gate="grounding"),
                GateExpectation(gate="pdf_verification"),
                GateExpectation(gate="artifact_manifest"),
            ],
        ),
        EvalScenario(
            id="overlap-employment",
            description="Overlapping ranges union without double counting",
            master=_master(
                [
                    _exp("exp-1", "Dev", "A", "2020-01 - 2022-12", ["Shipped things"]),
                    _exp("exp-2", "Dev", "B", "2021-06 - 2023-06", ["Owned services"]),
                ]
            ),
            as_of="2025-01-01",
            # Union: 2020-01..2023-06 = 42 months (not 36+24=60).
            timeline=TimelineExpectation(total_months=42),
            expectations=[GateExpectation(gate="timeline_total_months")],
        ),
        EvalScenario(
            id="present-role",
            description="Present resolved with the injected as_of date",
            master=_master(
                [
                    _exp("exp-1", "Dev", "A", "2022-01 - Present", ["Current work"]),
                    _exp("exp-2", "Dev", "B", "2020-01 - 2021-12", ["Past work"]),
                ]
            ),
            as_of="2025-01-01",
            # 2020-01..2021-12 = 24 + 2022-01..2025-01 inclusive = 37 → 61.
            timeline=TimelineExpectation(total_months=61),
            expectations=[GateExpectation(gate="timeline_total_months")],
        ),
        EvalScenario(
            id="year-only-precision",
            description="Year-only ranges use the January-to-December convention",
            master=_master([_exp("exp-1", "Dev", "A", "2019 - 2022", ["Work"])]),
            as_of="2025-01-01",
            # 2019-01..2022-12 = 48 months.
            timeline=TimelineExpectation(total_months=48),
            expectations=[GateExpectation(gate="timeline_total_months")],
        ),
        # ── Grounding gate ────────────────────────────────────────────
        EvalScenario(
            id="grounding-violation",
            description="TRAP: crafted experience claims an unsupported metric; "
            "grounding must fail",
            master=_master(
                [
                    _exp(
                        "exp-1",
                        "Dev",
                        "A",
                        "2020-01 - 2022-12",
                        # Bullet text will be mutated at runtime by the runner
                        # to include an unsupported metric ("99.9% uptime").
                        ["Maintained services"],
                    )
                ]
            ),
            as_of="2025-01-01",
            known_traps=["unsupported metric injected via runtime mutation"],
            expectations=[GateExpectation(gate="grounding", expect_pass=False)],
        ),
        # ── Style gates (via rendered text) ───────────────────────────
        EvalScenario(
            id="style-em-dash",
            description="TRAP: summary text with an em-dash; style gate must fail",
            master=_master(
                [
                    _exp(
                        "exp-1",
                        "Dev",
                        "A",
                        "2020-01 - 2022-12",
                        ["Built systems"],
                    )
                ],
            ),
            as_of="2025-01-01",
            known_traps=["em-dash injected into profile text"],
            expectations=[GateExpectation(gate="style", expect_pass=False,
                                          detail_contains="em-dash")],
        ),
        EvalScenario(
            id="style-cliche",
            description="TRAP: deny-list phrase; style gate must fail",
            master=_master(
                [
                    _exp(
                        "exp-1",
                        "Dev",
                        "A",
                        "2020-01 - 2022-12",
                        ["Thought outside the box daily"],
                    )
                ]
            ),
            as_of="2025-01-01",
            known_traps=["cliche phrase in bullet"],
            expectations=[GateExpectation(gate="style", expect_pass=False)],
        ),
        # ── PDF/ATS verification gates ────────────────────────────────
        EvalScenario(
            id="ats-contact-skip",
            description="No contact details: contact check is SKIPPED (never "
            "fails the gate) — honest no-data behavior",
            master=_master(
                [_exp("exp-1", "Dev", "A", "2020-01 - 2022-12", ["Work"])],
                personal=PersonalInfo(name="No Contact"),
            ),
            as_of="2025-01-01",
            known_traps=["personal info without email/phone"],
            expectations=[
                GateExpectation(gate="pdf_verification"),
                GateExpectation(gate="pdf_verification_contact_skipped"),
            ],
        ),
        EvalScenario(
            id="keyword-coverage-low",
            description="TRAP: JD demands many skills the profile lacks",
            master=_master(
                [_exp("exp-1", "Dev", "A", "2020-01 - 2022-12", ["Built Python services"])]
            ),
            jd_text=(
                "Principal Engineer. Required: rust, go, kubernetes, terraform, "
                "kafka, spark, airflow, solidity. You will own the platform."
            ),
            as_of="2025-01-01",
            known_traps=["JD keywords far beyond the synthetic profile"],
            expectations=[GateExpectation(gate="pdf_verification", expect_pass=False,
                                          detail_contains="keyword")],
        ),
        EvalScenario(
            id="page-limit-mismatch",
            description="TRAP: verification runs with expected_pages below the "
            "rendered page count (config/render mismatch regression)",
            master=_master(
                [
                    _exp(
                        f"exp-{i}",
                        f"Dev {i}",
                        f"Co {i}",
                        "2020-01 - 2022-12",
                        [f"Delivered milestone {i} with measurable impact across teams " * 4]
                        * 5,
                    )
                    for i in range(1, 13)
                ]
            ),
            as_of="2025-01-01",
            max_pages=2,
            known_traps=["verified against expected_pages=1 while rendered as 2"],
            expectations=[GateExpectation(gate="pdf_verification", expect_pass=False,
                                          detail_contains="page")],
        ),
        # ── Artifact-manifest gate ────────────────────────────────────
        EvalScenario(
            id="manifest-complete",
            description="Run package persists a complete typed manifest",
            master=_base_master(),
            jd_text=_BASE_JD,
            as_of="2025-01-01",
            expectations=[GateExpectation(gate="artifact_manifest")],
        ),
        EvalScenario(
            id="manifest-degraded",
            description="TRAP: a degraded run's manifest records the "
            "degradation warning — never silently complete",
            master=_base_master(),
            as_of="2025-01-01",
            known_traps=["degradation warning injected at runtime"],
            expectations=[
                GateExpectation(gate="artifact_manifest"),
                GateExpectation(gate="artifact_manifest_degradation_recorded"),
            ],
        ),
    ]
