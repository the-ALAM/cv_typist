"""Cover letter domain models.

Dependency rule: stdlib + pydantic only. No imports from acte.*.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class CoverLetterContent(BaseModel):
    """Structured cover letter content.

    ``body`` holds the prose without salutation or sign-off — the opening,
    body paragraphs, motivation, and closing joined with blank lines. It is
    the reviewer-editable field and the renderer's source of truth, so
    reviewer Part A edits to the body are reflected in the final PDF.

    The remaining fields carry the structure the CoverLetterAgent produces as
    JSON and the metadata the renderer needs (language, salutation, sign-off).
    """

    body: str
    company: str | None = None
    role: str | None = None
    language: str = "en"
    addressee: str | None = None
    salutation: str = ""
    sign_off: str = ""
    author_name: str | None = None
    opening: str = ""
    body_paragraphs: list[str] = Field(default_factory=list)
    motivation: str = ""
    closing: str = ""
