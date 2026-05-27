# Automation Agent Loop

This note defines the lightweight closed loop for tracking who performs each pipeline step today and what should replace that owner next.

## Phase 1 Browser Decision

Use **Chrome CDP** for Temu search and capture in the first phase.

Rationale:

- It controls the user's already logged-in Chrome profile.
- It can reuse the installed Temu selection assistant extension without rebuilding the browser environment.
- It lets the user visually supervise the page while code handles mechanical actions.
- It is the fastest path for validating the end-to-end workflow before migrating stable pieces to Playwright/RPA.

Playwright remains a later-stage option for standardized unattended runs after selectors, page-state checks, and anti-verification boundaries are stable.

## Temu Collection Constraint

For sales data, do **not** enter product detail pages. First-phase validation uses only:

- Temu search-result product cards
- Temu selection assistant panels shown on those cards
- HTML/DOM extracted from the listing page

If a field is missing on the listing page, leave it missing rather than opening the detail page.

## Ledger Files

Run `scripts/automation_task_ledger.py` to generate or refresh:

- `outputs/automation_task_ledger.json`
- `outputs/automation_task_ledger.md`

The script starts from a built-in step list and merges any existing JSON ledger by `id`, so manual updates to step status, evidence, owner, or next action are preserved on the next run.

## Ownership Fields

Each step records:

- `owner_current`: who executes the step today, such as `Codex`, `code`, `Chrome CDP`, `RPA`, or `human`.
- `replacement_target`: the desired future executor, such as `code`, `model`, or `Codex`.
- `status`: current state of the step.
- `evidence`: concrete references that justify the current owner.
- `next_action`: the next replacement or stabilization move.

## Operating Loop

1. Run the ledger script after pipeline changes.
2. Review `outputs/automation_task_ledger.md`.
3. Update ownership, status, evidence, and next action in `outputs/automation_task_ledger.json` when reality changes.
4. Re-run the script to regenerate the Markdown view.
