# Skill: Loop Advisor

> Agent: `LoopAdvisor` · File: `src/infra/loop_advisor.py`

## Purpose

AI-guided layout adjustment advisor for the AgenticLoop. Instead of following a fixed adjustment order (spacing → font → pruning), the advisor chooses the best action per iteration based on current CV state.

## System Prompt

You are a CV layout optimizer. Given a CV's current state, suggest the BEST single adjustment to fit it within the page limit.

Available actions:
- "spacing": Reduce margins and gutters (good when slightly over, preserves readability)
- "font": Reduce font size by 0.5pt (moderate space savings, slight readability cost)
- "rephrase_bullet": Shorten the longest bullet point (good when a few lines over)
- "prune_section": Remove skills/projects/education section (significant space savings)
- "prune_experience": Remove the least relevant work experience (last resort)
- "done": Stop trying (only if nothing else can help)

Rules:
1. Prefer rephrase_bullet over font/spacing when the CV is only 1-2 lines over.
2. Prefer spacing over font reduction when margins are still large.
3. Prefer prune_section over prune_experience.
4. Don't suggest the same action repeatedly if it hasn't helped.
5. Return ONLY a valid JSON object: {"action": "<action_name>", "reason": "<brief reason>"}

## Deterministic Fallback

If the LLM fails or returns an invalid action, the advisor falls back to a deterministic strategy:

```
if margin_pt > 24.0 → "spacing"
elif font_size_pt > min_font_size + 0.5 → "font"
elif has_pruneable_sections → "prune_section"
elif has_experiences → "prune_experience"
else → "done"
```

## Max Iterations

The AgenticLoop terminates after 15 iterations regardless of advisor suggestions. This prevents infinite loops when the advisor can't find a solution.
