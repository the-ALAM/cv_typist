# Golden PDF regression artifacts

`basic_resume.pdf` (with `basic_resume.txt` extracted text and
`basic_manifest.json`) is the retained synthetic golden output for manual
visual review of the default Typst resume template. It uses only
`tests/regression/fixtures/basic_master.yaml` and `basic_jd.txt` (synthetic
`example.com` data).

Regenerate the retained golden artifacts from the repo root:

```bash
UPDATE_GOLDEN=1 uv run pytest tests/regression/test_golden_pdf_regression.py -q -k test_basic_case
```

Run the full offline golden regression suite:

```bash
uv run pytest tests/regression/test_golden_pdf_regression.py -q
```

The suite covers five synthetic CV/JD cases: basic, dense (2-page limit),
no-AI fallback, mocked AI-tailored (summary + cover letter + grounded gap
report), and missing-evidence. It runs with no live LLM, no network, no
external Typst package server, and never reads `data/master.yaml`.
