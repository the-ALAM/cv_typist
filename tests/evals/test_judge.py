from __future__ import annotations

import json
import random

import pytest

from src.domain.exceptions import SelectionError
from src.evals.judge import PairwiseJudge, assert_distinct_judge
from src.evals.live_models import RUBRIC_DIMENSIONS


class FakeJudgeLLM:
    def __init__(self, response: str) -> None:
        self.response = response
        self.system = ""
        self.user = ""

    def complete(self, system: str, user: str) -> str:
        self.system = system
        self.user = user
        return self.response


def _valid_response() -> str:
    return json.dumps(
        {
            "dimensions": [
                {"dimension": dimension, "winner": "A", "evidence": ["A: quoted evidence"]}
                for dimension in RUBRIC_DIMENSIONS
            ],
            "overall_winner": "A",
        }
    )


def test_judge_prompt_is_blinded() -> None:
    llm = FakeJudgeLLM(_valid_response())
    judge = PairwiseJudge(llm, "independent-judge", random.Random(1))
    result = judge.compare("scenario", "secret-model-a", "secret-model-b", "alpha", "beta")
    assert result.valid
    assert "secret-model-a" not in llm.user
    assert "secret-model-b" not in llm.user


def test_randomized_order_uses_both_assignments() -> None:
    assignments = {
        PairwiseJudge(FakeJudgeLLM(_valid_response()), "judge", random.Random(seed)).compare(
            "scenario", "model-a", "model-b", "alpha", "beta"
        ).side_a
        for seed in range(20)
    }
    assert assignments == {"model-a", "model-b"}


def test_missing_dimension_evidence_rejects_verdict() -> None:
    payload = json.loads(_valid_response())
    payload["dimensions"][0]["evidence"] = []
    result = PairwiseJudge(FakeJudgeLLM(json.dumps(payload)), "judge").compare(
        "scenario", "model-a", "model-b", "alpha", "beta"
    )
    assert not result.valid
    assert result.rejection_reason


def test_invalid_schema_is_rejected_without_crash() -> None:
    result = PairwiseJudge(FakeJudgeLLM("not-json"), "judge").compare(
        "scenario", "model-a", "model-b", "alpha", "beta"
    )
    assert not result.valid
    assert result.dimensions == []


def test_same_model_guard_refuses_sole_generator() -> None:
    with pytest.raises(SelectionError, match="distinct"):
        assert_distinct_judge({"same-model"}, "same-model")
    assert_distinct_judge({"same-model", "other-model"}, "same-model")
