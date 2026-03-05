# Phase 2 — Constraint Engine: Copilot CLI Implementation Guide

> Feed these prompts **in order** to GitHub Copilot CLI.
> Never skip a prompt. Run the validation command after each one.

---

## Context anchoring (run this first, every session)

```
gh copilot explain "Read docs/ACTE_implementation_artifact.md Section 2 (Phase 2) and confirm:
1. The exact loop step order: Step A (spacing) → Step B (font binary search) → Step C (pruning) → Step D (warning)
2. The four action types in src/domain/actions.py: SpacingAction, FontAction, PruneAction, NoOpAction
3. That HeuristicLoop.run() signature is (content: ResolvedContent, config: TailoredConfig, tmp_dir: Path) -> GenerationArtifact
4. That loop.py must NOT import from infra/, selection.py, grounding.py, or litellm
Do not write any code yet."
```

---

## Prompt 1 — Add `PruneSection` and `PruneBullet` action types

The template (`templates/resume.typ.j2`) has five named sections: `experiences`, `projects`, `education`, `skills`, and `personal`. The heuristic loop must be able to prune **whole sections** (e.g. drop entire projects or ) and **individual bullets** within an experience, in addition to pruning whole experience items.

Add two new frozen dataclasses to `src/domain/actions.py`. Do NOT change or remove the existing four action types.

```
gh copilot suggest "Add two new frozen dataclasses to src/domain/actions.py.
Do not change the existing SpacingAction, FontAction, PruneAction, NoOpAction.

New types to add (append after NoOpAction):

@dataclass(frozen=True)
class PruneSectionAction:
    'Prune an entire named template section (experiences, projects, education, skills).'
    kind: Literal['prune_section'] = 'prune_section'
    section: str = ''           # one of: 'projects', 'education', 'skills', 'experiences'
    pruning_score: float = 0.0

@dataclass(frozen=True)
class PruneBulletAction:
    'Prune a single bullet from an ExperienceItem.'
    kind: Literal['prune_bullet'] = 'prune_bullet'
    experience_id: str = ''
    bullet_index: int = 0
    reason: str = ''

Update the Action union to include both new types:
Action = Union[SpacingAction, FontAction, PruneAction, NoOpAction, PruneSectionAction, PruneBulletAction]

Preserve all existing docstrings and the module docstring."
```

**Validate:**
```bash
uv run python -c "from src.domain.actions import PruneSectionAction, PruneBulletAction, Action; print('OK')"
```

---

## Prompt 2 — Extend `GenerationState._apply_layout` for new actions

`src/domain/state.py` — `_apply_layout` currently handles `SpacingAction` and `FontAction`. Add import for the two new types and ensure `PruneSectionAction` and `PruneBulletAction` fall through to the `return self.layout` branch (no layout change, content change is handled by the caller).

```
gh copilot suggest "In src/domain/state.py, update the import line that reads:
  from .actions import Action, FontAction, SpacingAction
to also import PruneSectionAction and PruneBulletAction.
Do not change _apply_layout logic — both new action types should fall through to 'return self.layout'.
Do not change any other part of the file."
```

**Validate:**
```bash
uv run python -c "from src.domain.state import GenerationState; print('OK')"
```

---

## Prompt 3 — Add section-pruning helpers to `ResolvedContent`

The loop needs to strip whole sections and individual bullets from `ResolvedContent` without mutating it. Add two pure methods to `ResolvedContent` in `src/domain/models.py`. These return NEW `ResolvedContent` instances (immutable pattern, matching `GenerationState.apply_action`).

```
gh copilot suggest "Add two methods to the ResolvedContent class in src/domain/models.py.

Method 1:
    def without_section(self, section: str) -> 'ResolvedContent':
        '''Return a copy with the named section cleared.
        section must be one of: projects, education, skills, experiences.
        Raises ValueError for unknown section names.
        Uses model_copy(update={...}) for immutability.
        '''

Method 2:
    def without_bullet(self, experience_id: str, bullet_index: int) -> 'ResolvedContent':
        '''Return a copy with bullet_index removed from the named experience.
        Raises ValueError if experience_id not found or bullet_index out of range.
        Each ExperienceItem is also immutable (Pydantic), so rebuild via model_copy.
        '''

Do not change any existing fields, validators, or other models.
Dependency rule: stdlib + pydantic only — no imports from src.*"
```

**Validate:**
```bash
uv run pytest tests/domain/ -v
```

---

## Prompt 4 — Implement `HeuristicLoop.run()` — Steps A, B, C, D

This is the core implementation. The full stub is in `src/application/loop.py`. Replace `raise NotImplementedError` with the complete method body.

**Critical constraints (quote these verbatim to Copilot):**

```
gh copilot suggest "Implement HeuristicLoop.run() in src/application/loop.py.
Replace ONLY the 'raise NotImplementedError' line. Do not change the class constants, __init__, or docstring.

Import at the top of the method body (not at module level — keep the module imports unchanged):
  from ..domain.actions import SpacingAction, FontAction, PruneAction, NoOpAction, PruneSectionAction, PruneBulletAction
  import dataclasses

Implement exactly this step order — do not reorder:

─── INITIAL RENDER ───────────────────────────────────────────────
  pdf_bytes, page_count = self._renderer.render(content, LayoutParams(), tmp_dir)
  state = GenerationState(
      layout=LayoutParams(), content=content, page_count=page_count, actions=(), warnings=()
  )
  if state.page_count <= config.max_pages:
      return self._make_artifact(state, pdf_bytes)

─── STEP A: SPACING (up to SPACING_MAX_ITERATIONS=3) ─────────────
  recent_pages = []
  for _ in range(self.SPACING_MAX_ITERATIONS):
      action = SpacingAction(
          delta_margin_pt=self.SPACING_MARGIN_DELTA_PT,   # already -4.0
          delta_gutter_pt=self.SPACING_GUTTER_DELTA_PT,   # already -1.0
      )
      candidate_layout = state._apply_layout(action)
      pdf_bytes, page_count = self._renderer.render(state.content, candidate_layout, tmp_dir)
      state = state.apply_action(action, page_count)
      if state.page_count <= config.max_pages:
          return self._make_artifact(state, pdf_bytes)
      recent_pages.append(page_count)
      # Stall detection: if last STALL_DETECTION_WINDOW renders unchanged, fast-forward
      if (len(recent_pages) >= self.STALL_DETECTION_WINDOW and
              len(set(recent_pages[-self.STALL_DETECTION_WINDOW:])) == 1):
          noop = NoOpAction(reason='spacing-stall')
          state = state.apply_action(noop, state.page_count)
          logger.debug('Spacing stall detected, fast-forwarding to Step B')
          break

─── STEP B: FONT BINARY SEARCH ───────────────────────────────────
  low = config.min_font_size_pt
  high = state.layout.font_size_pt
  use_linear = False   # flipped to True if monotone guard fires
  for _ in range(self.FONT_BINARY_SEARCH_MAX_ITER):
      if high - low < 0.1:
          break
      if use_linear:
          mid = max(low, high - 0.5)
      else:
          mid = round((low + high) / 2, 2)

      # Monotone guard (binary search only)
      if not use_linear:
          probe = max(low, mid - 0.1)
          _, probe_pages = self._renderer.render(
              state.content,
              state.layout.model_copy(update={'font_size_pt': probe}),
              tmp_dir,
          )
          _, mid_pages = self._renderer.render(
              state.content,
              state.layout.model_copy(update={'font_size_pt': mid}),
              tmp_dir,
          )
          if probe_pages < mid_pages:   # smaller font → fewer pages: violated monotone
              state = state.add_warning(
                  f'Monotone guard violated at font {mid:.2f}pt; switching to linear descent'
              )
              use_linear = True
          pdf_bytes, page_count = mid_pages, mid_pages   # already rendered above
          # Re-use mid render result:
          pdf_bytes_mid = pdf_bytes   # placeholder — see note below
          pdf_bytes, page_count = self._renderer.render(
              state.content,
              state.layout.model_copy(update={'font_size_pt': mid}),
              tmp_dir,
          )
      else:
          pdf_bytes, page_count = self._renderer.render(
              state.content,
              state.layout.model_copy(update={'font_size_pt': mid}),
              tmp_dir,
          )

      font_action = FontAction(new_font_size_pt=mid)
      state = state.apply_action(font_action, page_count)
      if page_count <= config.max_pages:
          return self._make_artifact(state, pdf_bytes)
      if mid <= low:
          break
      high = mid   # page still overflows: try smaller font

─── STEP C: SECTION PRUNING (before item pruning) ────────────────
  # Priority order for section removal: skills → projects → education
  # Never prune 'experiences' in this step (that is Step C-item below)
  SECTION_PRUNE_ORDER = ['skills', 'projects', 'education']
  for section in SECTION_PRUNE_ORDER:
      # Only prune if section is non-empty in current content
      section_data = getattr(state.content, section, None)
      if not section_data:
          continue
      section_score = 0.3   # fixed low score — sections are always lower priority than items
      action = PruneSectionAction(section=section, pruning_score=section_score)
      new_content = state.content.without_section(section)
      pdf_bytes, page_count = self._renderer.render(new_content, state.layout, tmp_dir)
      state = state.apply_action(action, page_count, new_content)
      if state.page_count <= config.max_pages:
          return self._make_artifact(state, pdf_bytes)

─── STEP C-item: EXPERIENCE ITEM PRUNING ─────────────────────────
  while state.page_count > config.max_pages and len(state.content.experiences) > 1:
      scores = {
          exp.id: state.pruning_score(exp.id, config.alpha)
          for exp in state.content.experiences
      }
      worst_id = min(scores, key=scores.__getitem__)
      prune_action = PruneAction(
          pruned_experience_id=worst_id,
          pruning_score=scores[worst_id],
      )
      new_experiences = [e for e in state.content.experiences if e.id != worst_id]
      new_content = state.content.model_copy(update={'experiences': new_experiences})
      pdf_bytes, page_count = self._renderer.render(new_content, state.layout, tmp_dir)
      state = state.apply_action(prune_action, page_count, new_content)
      if state.page_count <= config.max_pages:
          return self._make_artifact(state, pdf_bytes)

─── STEP D: OVERSIZED WARNING ────────────────────────────────────
  if state.page_count > config.max_pages:
      state = state.add_warning(
          'Cannot fit within max_pages; emitting oversized PDF'
      )
      logger.warning('HeuristicLoop: emitting oversized PDF (%d pages)', state.page_count)

  return self._make_artifact(state, pdf_bytes)

─── PRIVATE HELPER ───────────────────────────────────────────────
Add this private method to the class (after run()):

  def _make_artifact(self, state: GenerationState, pdf_bytes: bytes) -> GenerationArtifact:
      return GenerationArtifact(
          pdf_bytes=pdf_bytes,
          final_page_count=state.page_count,
          final_layout=state.layout,
          action_log=[dataclasses.asdict(a) for a in state.actions],
          warnings=list(state.warnings),
      )

Dependency rule: ONLY import from ..domain.* and ..application.ports — never from infra/.
The module-level imports must stay as they are. Add PruneSectionAction and PruneBulletAction
to the existing import line from ..domain.actions."
```

**Validate syntax only (no Typst needed):**
```bash
uv run python -c "from src.application.loop import HeuristicLoop; print('import OK')"
```

---

## Prompt 5 — Rewrite `tests/application/test_loop.py` with all 8 Phase 2 unit tests

All tests use `mock_renderer` (already in `conftest.py`). No Typst binary. Use `unittest.mock.patch` and `side_effect` lists to feed controlled page-count sequences.

```
gh copilot suggest "Rewrite tests/application/test_loop.py with exactly these 8 test classes/functions.
Keep the existing TestHeuristicLoopInterface class at the top (do not delete it).
Add all new tests below it.

Use only: pytest, unittest.mock (MagicMock, patch), functools.reduce, and src.* imports.

─── Test 1 ───────────────────────────────────────────────────────
class TestLoopFitsImmediately:
    def test_already_fits_returns_no_actions(self, mock_renderer, sample_resolved, tmp_work_dir):
        'If initial render is 1 page and max_pages=1, action log must be empty.'
        mock_renderer.render.return_value = (b'%PDF', 1)
        config = TailoredConfig(max_pages=1)
        artifact = HeuristicLoop(renderer=mock_renderer).run(sample_resolved, config, tmp_work_dir)
        assert artifact.final_page_count == 1
        assert artifact.action_log == []

─── Test 2 ───────────────────────────────────────────────────────
class TestStepOrdering:
    def test_spacing_actions_precede_font_actions(self, mock_renderer, sample_resolved, tmp_work_dir):
        'All SpacingActions in the log must appear before any FontAction.'
        # Renderer: first 3 calls return 2 pages (spacing doesn't help), then converges on font
        side_effects = [(b'%PDF', 2)] * 4 + [(b'%PDF', 1)]
        mock_renderer.render.side_effect = side_effects
        config = TailoredConfig(max_pages=1, min_font_size_pt=8.5)
        artifact = HeuristicLoop(renderer=mock_renderer).run(sample_resolved, config, tmp_work_dir)
        kinds = [a['kind'] for a in artifact.action_log]
        spacing_indices = [i for i, k in enumerate(kinds) if k == 'spacing']
        font_indices    = [i for i, k in enumerate(kinds) if k == 'font']
        if spacing_indices and font_indices:
            assert max(spacing_indices) < min(font_indices)

    def test_font_actions_precede_prune_actions(self, mock_renderer, tmp_work_dir):
        'All FontActions must appear before any PruneAction.'
        from src.domain.models import ExperienceItem
        exp1 = ExperienceItem(id='a', role='R', company='C', date='2024', bullets=['b'], priority=0.9)
        exp2 = ExperienceItem(id='b', role='R', company='C', date='2024', bullets=['b'], priority=0.1)
        content = ResolvedContent(experiences=[exp1, exp2])
        # stays at 2 pages through all spacing + font steps, only resolves after prune
        side_effects = [(b'%PDF', 2)] * 20 + [(b'%PDF', 1)]
        mock_renderer.render.side_effect = side_effects
        config = TailoredConfig(max_pages=1, min_font_size_pt=8.5)
        artifact = HeuristicLoop(renderer=mock_renderer).run(content, config, tmp_work_dir)
        kinds = [a['kind'] for a in artifact.action_log]
        font_indices  = [i for i, k in enumerate(kinds) if k == 'font']
        prune_indices = [i for i, k in enumerate(kinds) if k == 'prune']
        if font_indices and prune_indices:
            assert max(font_indices) < min(prune_indices)

─── Test 3 ───────────────────────────────────────────────────────
class TestPruning:
    def test_lowest_priority_pruned_first_alpha_zero(self, tmp_work_dir):
        'With alpha=0.0 and no match_scores, the experience with lowest priority is pruned.'
        from src.domain.models import ExperienceItem
        from unittest.mock import MagicMock
        from src.application.ports import RendererPort
        exp_hi = ExperienceItem(id='hi', role='R', company='C', date='2024', bullets=['b'], priority=0.9)
        exp_lo = ExperienceItem(id='lo', role='R', company='C', date='2024', bullets=['b'], priority=0.1)
        content = ResolvedContent(experiences=[exp_hi, exp_lo])
        renderer = MagicMock(spec=RendererPort)
        # overflows until low-priority item is pruned, then fits
        def side_effect(c, layout, tmp):
            if any(e.id == 'lo' for e in c.experiences):
                return (b'%PDF', 2)
            return (b'%PDF', 1)
        renderer.render.side_effect = side_effect
        config = TailoredConfig(max_pages=1, alpha=0.0)
        artifact = HeuristicLoop(renderer=renderer).run(content, config, tmp_work_dir)
        prune_actions = [a for a in artifact.action_log if a['kind'] == 'prune']
        assert len(prune_actions) >= 1
        assert prune_actions[0]['pruned_experience_id'] == 'lo'

─── Test 4 ───────────────────────────────────────────────────────
class TestStallDetection:
    def test_stall_fast_forwards_to_font_step(self, mock_renderer, sample_resolved, tmp_work_dir):
        'If spacing does not improve page count for STALL_DETECTION_WINDOW iterations, a NoOpAction is emitted.'
        # All spacing calls return 2 pages (no improvement), then one font call returns 1
        calls = [(b'%PDF', 2)] * 5 + [(b'%PDF', 1)]
        mock_renderer.render.side_effect = calls
        config = TailoredConfig(max_pages=1)
        artifact = HeuristicLoop(renderer=mock_renderer).run(sample_resolved, config, tmp_work_dir)
        noop_actions = [a for a in artifact.action_log if a['kind'] == 'noop']
        assert len(noop_actions) >= 1
        assert 'stall' in noop_actions[0]['reason']

─── Test 5 ───────────────────────────────────────────────────────
class TestStepDWarning:
    def test_oversized_warning_when_one_item_remains(self, tmp_work_dir):
        'When only 1 experience remains and still overflows, a warning is emitted and no exception raised.'
        from src.domain.models import ExperienceItem
        from unittest.mock import MagicMock
        from src.application.ports import RendererPort
        exp = ExperienceItem(id='only', role='R', company='C', date='2024', bullets=['b'], priority=1.0)
        content = ResolvedContent(experiences=[exp])
        renderer = MagicMock(spec=RendererPort)
        renderer.render.return_value = (b'%PDF', 3)   # always 3 pages, impossible to fix
        config = TailoredConfig(max_pages=1)
        artifact = HeuristicLoop(renderer=renderer).run(content, config, tmp_work_dir)
        assert any('Cannot fit' in w for w in artifact.warnings)
        assert artifact.final_page_count == 3

─── Test 6 ───────────────────────────────────────────────────────
class TestActionLogReproducibility:
    def test_reduce_reproduces_final_layout(self, mock_renderer, tmp_work_dir):
        'reduce(apply_action, initial_state, action_log) must reproduce final_layout.'
        import functools, dataclasses
        from src.domain.models import ExperienceItem
        from unittest.mock import MagicMock
        from src.application.ports import RendererPort
        exp = ExperienceItem(id='x', role='R', company='C', date='2024', bullets=['b'], priority=0.5)
        content = ResolvedContent(experiences=[exp])
        renderer = MagicMock(spec=RendererPort)
        renderer.render.side_effect = [(b'%PDF', 2), (b'%PDF', 2), (b'%PDF', 1)]
        config = TailoredConfig(max_pages=1)
        artifact = HeuristicLoop(renderer=renderer).run(content, config, tmp_work_dir)
        # Reconstruct action objects from log dicts
        from src.domain.actions import SpacingAction, FontAction, PruneAction, NoOpAction, PruneSectionAction, PruneBulletAction
        KIND_MAP = {
            'spacing': SpacingAction, 'font': FontAction, 'prune': PruneAction,
            'noop': NoOpAction, 'prune_section': PruneSectionAction, 'prune_bullet': PruneBulletAction,
        }
        actions = [KIND_MAP[d['kind']](**{k: v for k, v in d.items() if k != 'kind'}) for d in artifact.action_log]
        initial_layout = LayoutParams()
        # replay layout-mutating actions only
        final_layout = functools.reduce(
            lambda layout, act: GenerationState(
                layout=layout, content=content, page_count=0
            )._apply_layout(act),
            actions,
            initial_layout,
        )
        assert final_layout == artifact.final_layout

─── Test 7 ───────────────────────────────────────────────────────
class TestMonotoneGuardFallback:
    def test_non_monotone_emits_warning_and_continues(self, tmp_work_dir):
        'If probe_pages < mid_pages (non-monotone), a warning is emitted and loop continues without raising.'
        from src.domain.models import ExperienceItem
        from unittest.mock import MagicMock
        from src.application.ports import RendererPort
        exp = ExperienceItem(id='x', role='R', company='C', date='2024', bullets=['b'], priority=0.5)
        content = ResolvedContent(experiences=[exp])
        renderer = MagicMock(spec=RendererPort)
        call_count = {'n': 0}
        def side_effect(c, layout, tmp):
            call_count['n'] += 1
            # Simulate non-monotone: probe (smaller font) returns FEWER pages than mid
            # call 1: initial render (2 pages, triggers loop)
            # call 2: spacing attempt (still 2 pages)
            # call 3: spacing stall noop -> step B probe -> return 1 (probe: smaller font, 1 page)
            # call 4: step B mid -> return 2 (mid font: 2 pages — non-monotone!)
            # call 5+: fallback linear renders -> 1 page
            n = call_count['n']
            if n == 1: return (b'%PDF', 2)
            if n <= 4: return (b'%PDF', 2)
            if n == 5: return (b'%PDF', 1)   # probe in binary search
            if n == 6: return (b'%PDF', 2)   # mid in binary search (non-monotone violation)
            return (b'%PDF', 1)              # linear fallback resolves
        renderer.render.side_effect = side_effect
        config = TailoredConfig(max_pages=1)
        artifact = HeuristicLoop(renderer=renderer).run(content, config, tmp_work_dir)
        assert any('Monotone' in w or 'monotone' in w for w in artifact.warnings)

─── Test 8 ───────────────────────────────────────────────────────
class TestSectionPruning:
    def test_section_pruned_before_experience_items(self, tmp_work_dir):
        'Skills/projects sections are pruned before individual experience items are dropped.'
        from src.domain.models import ExperienceItem, ProjectItem
        from unittest.mock import MagicMock
        from src.application.ports import RendererPort
        exp = ExperienceItem(id='e1', role='R', company='C', date='2024', bullets=['b'], priority=0.9)
        proj = ProjectItem(name='P', date='2024', bullets=['built x'])
        content = ResolvedContent(experiences=[exp], projects=[proj])
        renderer = MagicMock(spec=RendererPort)
        def side_effect(c, layout, tmp):
            # Fits once projects section is removed
            if not c.projects:
                return (b'%PDF', 1)
            return (b'%PDF', 2)
        renderer.render.side_effect = side_effect
        config = TailoredConfig(max_pages=1)
        artifact = HeuristicLoop(renderer=renderer).run(content, config, tmp_work_dir)
        kinds = [a['kind'] for a in artifact.action_log]
        assert 'prune_section' in kinds
        # No experience items should have been pruned
        assert 'prune' not in kinds

Use these imports at the top of the file:
from src.application.loop import HeuristicLoop
from src.domain.models import LayoutParams, ResolvedContent, TailoredConfig
from src.domain.state import GenerationState"
```

**Validate:**
```bash
uv run pytest tests/application/test_loop.py -v
```

---

## Prompt 6 — Unskip `tests/e2e/test_phase2.py`

```
gh copilot suggest "Replace all three pytest.skip() calls in tests/e2e/test_phase2.py with real implementations.
Do not change the class name, method names, or @pytest.mark.e2e decorator.

test_loop_fits_content_already_one_page:
  Use mock_renderer (returns 1 page). Assert artifact.action_log == [] and artifact.final_page_count == 1.

test_loop_reduces_spacing_before_font:
  Use mock_renderer_2pages fixture for first 4 calls then return 1 page.
  Configure via: mock_renderer_2pages.render.side_effect = [(b'%PDF',2)]*4 + [(b'%PDF',1)]
  Assert all spacing-kind log entries precede any font-kind entry.

test_loop_raises_layout_error_when_exhausted:
  NOTE: The spec says emit a warning (Step D), NOT raise LayoutError, when 1 item remains.
  Correct this test to match the spec: assert the artifact has a warning containing 'Cannot fit'
  and assert artifact.final_page_count > config.max_pages.
  (Remove the pytest.raises(LayoutError) expectation — it contradicts the spec.)"
```

**Validate:**
```bash
uv run pytest tests/e2e/test_phase2.py -v
```

---

## Final phase gate

```bash
uv run pytest tests/application/test_loop.py tests/e2e/test_phase2.py tests/domain/ -v
```

All tests must pass before opening Phase 3.

---

## Drift-prevention self-check prompt

Run after every prompt above:

```
gh copilot suggest "Review src/application/loop.py against docs/ACTE_implementation_artifact.md Section 2.3.
List any deviations from:
1. Step order (A→B→C→D)
2. HeuristicLoop.run() signature: (content: ResolvedContent, config: TailoredConfig, tmp_dir: Path) -> GenerationArtifact
3. Class constants: SPACING_MAX_ITERATIONS=3, SPACING_MARGIN_DELTA_PT=-4.0, SPACING_GUTTER_DELTA_PT=-1.0, FONT_BINARY_SEARCH_MAX_ITER=8, STALL_DETECTION_WINDOW=2
4. Import rule: no infra/, no litellm, no selection, no grounding
Do not change anything. Just list deviations."
```

---

## Anti-patterns to avoid

| Situation | Wrong | Right |
|---|---|---|
| Passing JD to loop | `loop.run(master, jd, config)` | `loop.run(resolved, config, tmp_dir)` |
| Importing renderer | `from ..infra.renderer import Renderer` | Inject via `RendererPort` |
| LLM inside loop | Any `litellm.*` call | Never — LLM lives in `infra/selection.py` only |
| Mutable state | `state.layout = ...` | `state = state.apply_action(...)` |
| Raising on oversized | `raise LayoutError(...)` after all steps | `state.add_warning(...)` + return oversized artifact |
