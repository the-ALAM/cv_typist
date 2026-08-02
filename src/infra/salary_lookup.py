"""SalaryLookup — optional salary benchmark from a user-provided dataset.

Reads a BYO ``salary_data.json`` (union stats, Glassdoor exports, personal
research) in the same format as ai-job-search's salary tool:

    {
      "metadata": {
        "source": "...", "index_baseline": 100,
        "index_label": "Index", "baseline_description": "..."
      },
      "companies": [
        {"company": "Acme Corp", "city": "Berlin",
         "categories": {"all_employees": {"count": 500, "index": 108.5}}}
      ]
    }

The lookup is fully optional: a missing file, invalid shape, or no match yields
``SalaryBenchmark(found=False)`` — never an exception. Company names are matched
fuzzily (legal suffixes, Nordic characters, anglicized spellings).

Dependency rule: domain/ + stdlib.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from ..domain.evaluation import SalaryBenchmark

logger = logging.getLogger(__name__)

_SPELLING_VARIANTS = {
    "ø": "o",
    "æ": "ae",
    "å": "aa",
    "ö": "o",
    "ä": "ae",
    "ü": "u",
}

_STRIP_PATTERNS = [
    r"\ba/s\b",
    r"\baps\b",
    r"\bi/s\b",
    r"\bp/s\b",
    r"\bk/s\b",
    r"\bivs\b",
    r"\bamba\b",
    r"\ba\.m\.b\.a\.\b",
    r"\(.*?\)",
    r"\bgroup\b",
    r"\bholding\b",
    r",\s*.*$",
]

_MIN_MATCH_SCORE = 30


class SalaryLookup:
    """Loads BYO salary data and benchmarks a company against it."""

    def __init__(self, data_path: Path | str | None = None) -> None:
        self._path = Path(data_path) if data_path else None
        self._data: dict | None = None

    def lookup(self, company: str, city: str | None = None) -> SalaryBenchmark:
        """Benchmark *company* against the dataset.

        Returns ``SalaryBenchmark(found=False)`` when the data file is missing,
        invalid, or no company matches — the caller skips the section silently.
        """
        if not company or not company.strip():
            return SalaryBenchmark()

        data = self._load()
        if data is None:
            return SalaryBenchmark()

        results = self._search(data, company, city)
        if not results:
            return SalaryBenchmark()

        best = results[0]
        metadata = data.get("metadata") or {}
        categories = best.get("categories") or {}

        return SalaryBenchmark(
            found=True,
            company=best.get("company"),
            city=best.get("city"),
            source=metadata.get("source"),
            index_label=metadata.get("index_label"),
            index_baseline=metadata.get("index_baseline"),
            baseline_description=metadata.get("baseline_description"),
            categories=categories,
            summary=self._summarize(best, metadata),
        )

    # ── loading ──────────────────────────────────────────────────────────────

    def _load(self) -> dict | None:
        if self._data is not None:
            return self._data

        path = self._path
        if path is None:
            default = Path("salary_data.json")
            path = default if default.exists() else None
        if path is None or not path.exists():
            logger.info("No salary data file configured — salary benchmark skipped")
            self._data = False
            return None

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not self._validate(data):
                logger.warning("salary_data.json is invalid — salary benchmark skipped")
                self._data = False
                return None
            self._data = data
            return data
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Failed to load salary data %s: %s — skipped", path, exc)
            self._data = False
            return None

    @staticmethod
    def _validate(data: object) -> bool:
        """Validate the shape; returns False (graceful skip) on any hard error."""
        if not isinstance(data, dict):
            return False
        if data.get("metadata") is not None and not isinstance(data["metadata"], dict):
            return False
        companies = data.get("companies")
        if not isinstance(companies, list):
            return False
        for entry in companies:
            if not isinstance(entry, dict):
                return False
            if not isinstance(entry.get("company"), str) or not entry["company"].strip():
                return False
        return True

    # ── matching ─────────────────────────────────────────────────────────────

    def _search(self, data: dict, query: str, city: str | None) -> list[dict]:
        companies = data.get("companies", [])
        scored: list[tuple[int, dict]] = []
        for entry in companies:
            if city:
                entry_city = (entry.get("city") or "").lower()
                if city.lower() not in entry_city and self._anglicize(city.lower()) not in (
                    self._anglicize(entry_city)
                ):
                    continue
            score = self._match_score(query, entry["company"])
            if score >= _MIN_MATCH_SCORE:
                scored.append((score, entry))
        scored.sort(key=lambda pair: (-pair[0], pair[1].get("company", "")))
        return [entry for _, entry in scored]

    def _normalize(self, value: str) -> str:
        value = value.lower().strip()
        for pattern in _STRIP_PATTERNS:
            value = re.sub(pattern, "", value)
        value = re.sub(r"[^a-zæøåöäü0-9]", "", value)
        return value.strip()

    @staticmethod
    def _anglicize(value: str) -> str:
        value = value.lower()
        for nordic, english in _SPELLING_VARIANTS.items():
            value = value.replace(nordic, english)
        return value

    @staticmethod
    def _core_words(value: str) -> list[str]:
        value = value.lower()
        for pattern in _STRIP_PATTERNS:
            value = re.sub(pattern, "", value)
        words = re.findall(r"[a-zæøåöäü0-9]+", value)
        return [w for w in words if len(w) > 1]

    def _match_score(self, query: str, entry_name: str) -> int:
        """Fuzzy company-name match score (0-100), ported from ai-job-search."""
        query_norm = self._normalize(query)
        name_norm = self._normalize(entry_name)
        if not query_norm or not name_norm:
            return 0

        if query_norm == name_norm:
            return 100
        if query_norm in name_norm:
            ratio = len(query_norm) / len(name_norm)
            if (
                len(query_norm) <= 4
                and ratio < 0.5
                and not (set(self._core_words(query)) & set(self._core_words(entry_name)))
            ):
                return 0
            return 80 + int(ratio * 10)
        if name_norm in query_norm:
            ratio = len(name_norm) / len(query_norm)
            if len(name_norm) <= 4 and ratio < 0.5:
                return 0
            return 80 + int(ratio * 10)

        query_ang = self._anglicize(query_norm)
        name_ang = self._anglicize(name_norm)
        if query_ang == name_ang:
            return 85
        if query_ang in name_ang or name_ang in query_ang:
            shorter = min(len(query_ang), len(name_ang))
            longer = max(len(query_ang), len(name_ang))
            if shorter <= 4 and shorter / longer < 0.5:
                query_words = {self._anglicize(w) for w in self._core_words(query)}
                name_words = {self._anglicize(w) for w in self._core_words(entry_name)}
                if not query_words & name_words:
                    return 0
            return 75

        query_words = set(self._core_words(query))
        name_words = set(self._core_words(entry_name))
        if not query_words or not name_words:
            return 0
        overlap = query_words & name_words
        if not overlap:
            overlap = {self._anglicize(w) for w in query_words} & {
                self._anglicize(w) for w in name_words
            }
        if not overlap:
            return 0
        if len(query_words) == 1:
            word = next(iter(query_words))
            if word in name_words or self._anglicize(word) in {
                self._anglicize(w) for w in name_words
            }:
                return 70
            return 0
        return int(30 + (len(overlap) / len(query_words)) * 40)

    # ── display ──────────────────────────────────────────────────────────────

    @staticmethod
    def _summarize(entry: dict, metadata: dict) -> str:
        """One-line summary of the best match for CLI display."""
        categories = entry.get("categories") or {}
        parts: list[str] = []
        for label, data in categories.items():
            index = data.get("index")
            if isinstance(index, (int, float)):
                parts.append(f"{label.replace('_', ' ').title()}: {index:.1f}")
        if not parts:
            return entry.get("company", "")
        return f"{entry.get('company', '')} — " + ", ".join(parts)
