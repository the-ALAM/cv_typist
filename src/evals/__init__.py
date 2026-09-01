"""Deterministic evaluation — synthetic scenario corpus + hard-gate runner.

First shippable slice of the CV generation quality system (CVT-22.4):
- typed scenario schema and versioned in-code corpus (all fixtures synthetic)
- deterministic gate runner — timeline facts, grounding, style, PDF/ATS,
  artifact manifest — no live LLM, no network, never reads the real
  candidate master file
- machine-readable JSON + concise Markdown reports

This package deliberately contains no live judging, feedback memory, or
prompt promotion.
"""
