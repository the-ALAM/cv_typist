---
labels:
  - template
  - process
  - backlog
  - standard
id: doc-001
title: Task Template — Standard Structure (AOS)
type: guide
created_date: '2026-06-16 12:07'
updated_date: '2026-06-16 12:33'
---
# Task Template — Standard Structure (AOS)

> **STANDARD — NO EXCEPTIONS.** Every task created after 2026-06-16 uses this template.
> Every task is a **work order for a stranger** — a human or agent with no memory of prior sessions.
> Flow: Why → Architecture → What → Guard → Risk → Test Data → ACs → Verify → Handoff → [execution] → Insights → Proof → Decision Log → Commits → Summary

---

## Frontmatter Schema

```yaml
---
id: AOS-NNN
title: "<type>(<scope>): <imperative verb> — <what changes>"
# type: feat | fix | refactor | test | docs | chore
# scope: eval | db | tools | agent | cli | retrieval | sdk | schema | hitl | obs
status: To Do          # To Do | In Progress | Done | Draft
priority: medium       # low | medium | high | critical
effort: M              # S (<2h) | M (half-day) | L (1 day) | XL (2+ days)
labels:
  - <domain>           # tof | att | hrc | pay | prf | khb | xmd | ood | cross | eval
  - <layer>            # layer-b | layer-a | db | schema | agent | retrieval | cli | hitl | obs
  - <type>             # feat | fix | refactor | test | docs | chore
  - <flag>             # foundation | write-tool | eval-quality | perf | deferred  (optional)
milestone: m-NN
epic: <short epic name or AOS-NNN>  # parent initiative this task belongs to
dependencies:
  - AOS-XXX  # provides: <exact artifact — e.g. "hitl.py: ApprovalRequest, ApprovalDecision, auto_approve_callback">
related:
  - AOS-YYY  # reason: <why read it — e.g. "sibling write tool, copy pattern">
references:
  - src/core/agents/react.py:1020-1060  # pre-read: gate insertion point
  - src/core/tools/timeoff/get_leave_balance.py  # pre-read: Layer B pattern source
documentation:
  - docs/v0-design.md#section-9        # design authority for HITL
  - docs/fixture-masking-taxonomy.md   # if masking involved
commits:
  - abc1234  # feat(agent): add HITL gate (this task's output commit)
  - def5678  # fix(agent): dependency that unblocked this
modified_files: []  # filled at Done — repo-relative paths changed by this task
---
```

### Label Taxonomy

| Axis | Values |
|------|--------|
| Domain | `tof` `att` `hrc` `pay` `prf` `khb` `xmd` `ood` `cross` `eval` |
| Layer | `layer-b` `layer-a` `db` `schema` `agent` `retrieval` `cli` `hitl` `obs` |
| Type | `feat` `fix` `refactor` `test` `docs` `chore` |
| Flag | `foundation` `write-tool` `eval-quality` `perf` `deferred` |

**Rule:** ≥2 labels always — one domain or `eval`, one layer or type.

---

## Body Sections

Sections marked **(creation)** are filled when task is created.
Sections marked **(execution)** are filled while working.
Sections marked **(done)** are filled when closing.

---

### § Why — Motivation *(creation)*
*Root cause or signal that triggered this task.* 1–3 sentences. Never omit.
For eval fixes: state which golden record IDs fail and what the observed vs expected behavior is.
For new features: state the capability gap or user story.

```
The precursor gate used tool-identity checks (was tool X called?) instead of
data-availability checks (is field F present in results?). This caused silent failures
when list_employees_by_department provided employee_id instead of resolve_employee
(xmd-104 cluster, F1 0.59 → target 0.89).
```

---

### § Architecture Snapshot *(creation)*
*Orient the agent before they read any code.* One glance = full context.

```
Layer: B (capability tool) + agent (react.py Step 4 gate)
ReAct step: 4 — per-dispatch, after precursor gate, before tool call
DB tables: tool_dependency (RELATE edges), agent_tools (precursor_tools FK)
Key entry point: react.py:_build_precursor_map() ~line 820
Pattern source: src/core/tools/timeoff/get_leave_balance.py (read before writing)
Design authority: docs/v0-design.md §9 (HITL flow)
```

---

### § What to Build *(creation)*
*Outcome-focused — what changes and what the new behavior is.*
Include: new file paths, class/fn signatures, module-level constants, key logic.
Do **NOT** include implementation steps (those go in `§ Implementation Plan`, added during execution).

```
New file: src/core/agents/hitl.py

@dataclass class ApprovalRequest:
    trace_id: str; acting_user_id: str; operation: str; entity_id: str
    entity_summary: str; risk_level: str; reversible: bool; args: dict

@dataclass class ApprovalDecision:
    approved: bool; reason: str | None = None; modified_args: dict | None = None

Functions:
- build_approval_request(tool_name, args, risk_level, reversible, trace_id, acting_user_id) -> ApprovalRequest
- stdin_approval_callback(req) -> ApprovalDecision   # interactive y/n/abort
- auto_approve_callback(req) -> ApprovalDecision     # eval-mode, no stdin
- _log_approval(req, decision) -> None               # tmp/approvals.jsonl
```

---

### § Out of Scope *(creation)*
*Guard against drift.* List what a reasonable agent might attempt but MUST NOT do in this task.
Reference the task ID that owns each deferred concern.

```
- Do NOT write to DB — hitl.py is a pure module (no SurrealDB calls)
- Do NOT wire gate into react.py — owned by AOS-120
- Do NOT add retry logic or timeout — callbacks must be synchronous
- Do NOT add pagination to list tools — deferred (DRAFT-001)
- Do NOT make live API calls — BAYZAT_WRITES_LIVE=0 is the default; never override in tests
```

---

### § Known Risks / Gotchas *(creation)*
*Traps specific to this area.* Reference `debugging.md` root cause numbers or prior commits.

```
- SurrealDB datetime: datetime.now(UTC) only — never datetime.utcnow() or naive strings
  (SurrealDB rejects naive UTC — debugging.md root cause #7)
- resolve_employee import: core.tools.cross.resolve_employee NOT core.tools.timeoff
  (wrong path → ModuleNotFoundError at registry load — AOS-027 root cause)
- BAYZAT_WRITES_LIVE: unset = "0" = dry-run. Never default to live in any code path.
- tool_choice="any": step 0 ONLY. Passing it on steps 1+ burns context and causes loops.
  (AOS-108 root cause — see commit 533e711)
- SurrealDB RELATE edges: always use record ID strings, not raw table names, as endpoints
```

---

### § Test Data *(creation)*
*Which fixtures, golden records, or employee IDs are needed to verify this task.*
Prevents the verifier from having to guess what to run against.

```
Golden records exercised: tof-003, xmd-104, xmd-105
Fixture employees: emp-001 (Ahmed), emp-002 (Sara), emp-mgr-01 (Layla — manager scope)
Fixture leave requests: LR-001 (pending), LR-002 (approved)
Company: cmp-001 (sandbox tenant only — NEVER use cmp-002 or live IDs)
```

---

## Acceptance Criteria *(creation)*

Each item: specific, testable, independently verifiable. Include negative / edge cases.
Format: `- [ ] #N <observable outcome>` — never describe implementation steps.

```
- [ ] #1 stdin_approval_callback blocks on input(); 'y'/'yes' → approved=True
- [ ] #2 auto_approve_callback returns immediately without stdin
- [ ] #3 'abort'/'cancel'/'stop' (case-insensitive) → approved=False, reason='abort'
- [ ] #4 _log_approval appends valid JSONL row to tmp/approvals.jsonl
- [ ] #5 build_approval_request is deterministic (same inputs → same output)
- [ ] #6 module imports cleanly: python -c "from src.core.agents.hitl import auto_approve_callback"
- [ ] #7 entity_summary template covers approve/reject/cancel/create operations
- [ ] #8 golden_mini pass rate unchanged (no regression)
```

---

### § Verification Commands *(creation)*
*Exact commands.* No paraphrasing — copy-paste ready. Include: smoke test, feature test, regression.

```bash
# 1. smoke: module imports cleanly
uv run python -c "from src.core.agents.hitl import auto_approve_callback; print(auto_approve_callback(None))"

# 2. feature: agent dispatches write tool with HITL
uv run bayzat-harness "Approve Ahmed's leave request LR-001"

# 3. regression: read-only eval must not change
uv run python scripts/eval_run.py \
  --golden resources/eval/golden_mini.jsonl \
  --react-model gpt-4o --guardrail-model gpt-4o-mini --judge-model gpt-4o-mini \
  2>&1 | tail -5
# expected: pass rate ≥ prior baseline (check tmp/eval-*.md for last known)
```

---

### § Handoff to Next Task *(creation — fill if dependents exist)*
*What exact artifact does the next task consume?* Symbol name, file path, callable signature.

```
AOS-120 (Wire HITL gate) depends on:
  - File: src/core/agents/hitl.py
  - Imports: ApprovalRequest, ApprovalDecision, auto_approve_callback, build_approval_request
  - Signature: auto_approve_callback(req: ApprovalRequest) -> ApprovalDecision
  - Signature: build_approval_request(tool_name, args, risk_level, reversible, trace_id, acting_user_id) -> ApprovalRequest

AOS-129 (eval --auto-approve) depends on:
  - auto_approve_callback callable (pass as hitl_callback kwarg to harness.run)
```

---

### § Implementation Plan *(execution — added when starting)*
Short tasks: 3–5 inline bullet steps.
Complex tasks: see `.claude/plans/<slug>.md` (generated by Plan agent).

```
1. Create src/core/agents/hitl.py — dataclasses first, then build_approval_request
2. Implement stdin_approval_callback with y/n/abort loop
3. Implement auto_approve_callback (one-liner)
4. Implement _log_approval → tmp/approvals.jsonl (mkdir exist_ok)
5. Smoke test import; run AC #6 first
```

---

### § Key Insights *(execution/done — fill as discovered)*
*Non-obvious learnings found DURING implementation.* Anything that would surprise a future agent.
These do NOT go in code comments — they go here, and in `debugging.md` if reusable.

```
- entity_summary needs a per-tool dispatch map, not a generic template — each operation
  (approve/reject/cancel/create) has a different natural language shape. Tried f-string
  template first; broke on cancel (no leave_request_id in args). Switched to dict lookup.
- tmp/ must mkdir(exist_ok=True) in _log_approval, not in the caller — hitl.py is
  imported by eval harness which may run before tmp/ exists.
- ApprovalDecision.modified_args is intentionally dict | None (not BaseModel) — kept
  flexible for future use; avoids premature schema lock-in.
```

---

### § Proof of Work *(done — paste actual terminal output)*
*Actual run output showing the feature works.* Not a description — paste the real output.
Trim to the relevant lines; include the command that produced it.

```
$ uv run python -c "from src.core.agents.hitl import auto_approve_callback, ApprovalRequest; \
  req = ApprovalRequest('t-001','cli-user','approve_leave_request','LR-001','Approve LR-001 for Ahmed','medium',True,{}); \
  print(auto_approve_callback(req))"
ApprovalDecision(approved=True, reason='auto-approved (eval mode)', modified_args=None)

$ cat tmp/approvals.jsonl | tail -1
{"ts":"2026-06-16T12:41:00Z","trace_id":"t-001","operation":"approve_leave_request","entity_id":"LR-001","risk_level":"medium","approved":true,"reason":"auto-approved (eval mode)","acting_user_id":"cli-user"}

$ uv run python scripts/eval_run.py --golden resources/eval/golden_mini.jsonl ... 2>&1 | tail -3
pass=38/39  fail=1  skip=0
F1: 0.89  (unchanged from baseline)
```

---

### § Decision Log *(execution/done — fill when spec deviated or tradeoff made)*
*Design choices made during implementation that differ from the original spec or represent real tradeoffs.*
Include: what was considered, what was chosen, why. Future agents must not undo these silently.

```
Decision 1: entity_summary as per-tool dict, not generic f-string template
  Considered: single f-string with {operation}/{entity_id} placeholders
  Chose: per-operation dispatch dict with tailored strings
  Why: cancel/reset operations don't always have leave_request_id; generic template
       produced confusing summaries like "cancel unknown for unknown"

Decision 2: _log_approval writes to tmp/approvals.jsonl (not SurrealDB)
  Considered: writing approval events to request_traces table
  Chose: local JSONL file in tmp/
  Why: hitl.py must be a pure module (no DB deps); audit integration is AOS-130 scope
```

---

### § Relevant Commits *(done — fill with git hashes)*
*Commits that created, fixed, or are closely related to this task.*
Format: `hash — subject (relationship: this-task | dependency | regression-fix)`

```
abc1234 — feat(agent): HITL contracts + callbacks (this task)
def5678 — feat(db): semantic data-dependency in tool_dependency (AOS-114 — enabled data-driven gate this builds on)
5a22e89 — refactor(rules): generalize rules, fix priorities (context: rule priority affects HITL routing)
```

---

### § Final Summary *(done)*
*One paragraph.* What changed, key decisions, any deviation from spec, metrics if applicable.

```
New 129-line src/core/agents/hitl.py — ApprovalRequest/ApprovalDecision dataclasses,
build_approval_request (deterministic, per-tool entity_summary), stdin_approval_callback
(interactive y/n/abort), auto_approve_callback (eval-mode), _log_approval → tmp/approvals.jsonl.
Pure module, no DB/network deps. entity_summary uses per-operation dispatch dict (not f-string
template — see Decision Log). golden_mini unchanged at 38/39. AOS-120 (gate wiring) unblocked.
```

---

## Minimal Viable Task (quick fixes only)

For single-file, <2h changes where most sections are obvious. Must still include Why + Verify.

```yaml
---
id: AOS-NNN
title: "fix(agent): <what>"
status: To Do
priority: medium
effort: S
labels: [agent, fix]
references:
  - src/core/agents/react.py:LINE-LINE
---
```

**§ Why** — one sentence root cause + which golden record(s) fail.

**§ What to Build** — exact fn name, line, old behavior → new behavior.

**§ Out of Scope** — what NOT to fix here.

**Acceptance Criteria**
- [ ] #1 specific testable outcome
- [ ] #2 golden_mini pass rate unchanged or improved

**Verification**
```bash
uv run bayzat-harness "<the failing query>"
uv run python scripts/eval_run.py --golden resources/eval/golden_mini.jsonl ... 2>&1 | tail -3
```

**§ Proof of Work** *(done)*
```
# paste terminal output here
```

---

## Section Quick Reference

| Section | When | Required? |
|---------|------|-----------|
| § Why | creation | **always** |
| § Architecture Snapshot | creation | **always** |
| § What to Build | creation | **always** |
| § Out of Scope | creation | **always** |
| § Known Risks / Gotchas | creation | **always** |
| § Test Data | creation | when testable |
| Acceptance Criteria | creation | **always** |
| § Verification Commands | creation | **always** |
| § Handoff to Next Task | creation | when dependents exist |
| § Implementation Plan | execution | **always** |
| § Key Insights | execution/done | when non-obvious discoveries |
| § Proof of Work | done | **always** |
| § Decision Log | done | when spec deviated |
| § Relevant Commits | done | **always** |
| § Final Summary | done | **always** |

---

## Audit Log — Gaps This Template Fixes (2026-06-16)

130-task retrospective findings:

| Gap | Root impact |
|-----|-------------|
| No § Why | Agent can't triage; no signal on which eval records fail |
| Dependencies with no description of what they provide | Agent must look up each dep cold |
| No related/epic links | Sibling write tools (AOS-121–125) invisible to each other |
| No § Out of Scope | Agents drift into pagination, live API calls, DB writes |
| No § Gotchas | SurrealDB datetime, import path, tool_choice traps hit every session |
| No § Verification Commands | Agent invents how to confirm; often wrong or incomplete |
| No § Handoff | Next-task artifact buried in description prose |
| `references` underused | File:line granularity present in ~20% of tasks |
| No § Architecture Snapshot | Layer/ReAct-step orientation missing in ~90% of tasks |
| No § Key Insights | Non-obvious discoveries lost in agent context, not persisted |
| No § Proof of Work | "Done" with no evidence; regressions caught only in next eval run |
| No § Decision Log | Mid-task spec deviations undone by next agent touching same code |
| No § Relevant Commits | No cross-reference between task and the actual code change |
| No § Test Data | Verifier guesses what query/fixture to use |
| No effort estimate | Parallelism planning blind; XL tasks scheduled same as S |
| Label taxonomy inconsistent | `foundation`/`layer-b`/`hitl` mixed; no axis discipline |
