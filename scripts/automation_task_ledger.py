from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JSON = PROJECT_ROOT / "outputs" / "automation_task_ledger.json"
DEFAULT_MARKDOWN = PROJECT_ROOT / "outputs" / "automation_task_ledger.md"

LEDGER_VERSION = 1
FORCED_STEP_UPDATES: dict[str, dict[str, Any]] = {
    "collect_temu_pages": {
        "owner_current": "Chrome CDP",
        "next_action": "Strengthen Chrome CDP search, See more loading, security-verification stop logic, and DOM/HTML export before considering Playwright migration.",
    }
}

INITIAL_STEPS: list[dict[str, Any]] = [
    {
        "id": "collect_temu_pages",
        "name": "Collect Temu search and listing pages",
        "owner_current": "Chrome CDP",
        "replacement_target": "code",
        "status": "active",
        "evidence": [
            "Phase 1 decision: use Chrome CDP to control the user's logged-in Chrome profile with the Temu selection assistant extension.",
            "Sales data collection must stay on search-result cards and Temu selection assistant panels; do not open product detail pages.",
            "browser_extension/temu_frontend_collector is used for frontend capture.",
            "scripts/temu_load_more_from_chrome.py supports Chrome-driven page expansion.",
        ],
        "next_action": "Strengthen Chrome CDP search, See more loading, security-verification stop logic, and DOM/HTML export before considering Playwright migration.",
    },
    {
        "id": "normalize_raw_product_data",
        "name": "Normalize raw product data",
        "owner_current": "code",
        "replacement_target": "code",
        "status": "active",
        "evidence": [
            "scripts/normalize_1688_supply_pool.py normalizes supplier-side inputs.",
            "temu_visual_potential_model/data_io.py provides reusable product table loading.",
        ],
        "next_action": "Keep normalization rules versioned and add validation samples for newly captured fields.",
    },
    {
        "id": "codex_label_chunks",
        "name": "Prepare product chunks for Codex labeling",
        "owner_current": "code",
        "replacement_target": "code",
        "status": "active",
        "evidence": [
            "scripts/export_codex_label_chunks.py exports chunk files and a manifest.",
            "scripts/validate_codex_labels.py validates generated label JSONL files.",
        ],
        "next_action": "Record which label fields still require human policy decisions before batch expansion.",
    },
    {
        "id": "opportunity_judgment",
        "name": "Judge product opportunity potential",
        "owner_current": "Codex",
        "replacement_target": "model",
        "status": "active",
        "evidence": [
            "OPPORTUNITY_JUDGMENT_LOGIC.md documents current judgment logic.",
            "train_from_codex_labels.py indicates Codex labels are intended to train a model.",
        ],
        "next_action": "Promote stable judgment rules into labeled examples and regression checks.",
    },
    {
        "id": "visual_potential_prediction",
        "name": "Predict visual potential from product features",
        "owner_current": "code",
        "replacement_target": "model",
        "status": "active",
        "evidence": [
            "predict.py is the current prediction entry point.",
            "models/ stores trained artifacts used by the local pipeline.",
        ],
        "next_action": "Compare prediction output against recent Codex-reviewed examples and log drift cases.",
    },
    {
        "id": "review_and_override",
        "name": "Review results and override risky decisions",
        "owner_current": "human",
        "replacement_target": "Codex",
        "status": "manual",
        "evidence": [
            "Human review remains the fallback for ambiguous opportunity and quality-risk decisions.",
            "Current docs describe judgment criteria but not all replacement thresholds.",
        ],
        "next_action": "Define override triggers that Codex can pre-classify before human approval.",
    },
    {
        "id": "automation_task_ledger",
        "name": "Track ownership and replacement opportunities",
        "owner_current": "Codex",
        "replacement_target": "code",
        "status": "new",
        "evidence": [
            "This script writes outputs/automation_task_ledger.json and outputs/automation_task_ledger.md.",
            "Each step records owner_current, replacement_target, status, evidence, and next_action.",
        ],
        "next_action": "Review the initial ledger after each pipeline change and update changed ownership.",
    },
]


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_existing(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return data


def merge_steps(existing_steps: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    by_id = {step["id"]: dict(step) for step in INITIAL_STEPS}
    if existing_steps:
        for step in existing_steps:
            step_id = step.get("id")
            if not step_id:
                continue
            merged = dict(by_id.get(step_id, {}))
            merged.update(step)
            by_id[step_id] = merged
    for step_id, forced_fields in FORCED_STEP_UPDATES.items():
        if step_id in by_id:
            by_id[step_id].update(forced_fields)
    return list(by_id.values())


def build_ledger(existing: dict[str, Any] | None) -> dict[str, Any]:
    existing_steps = existing.get("steps") if existing else None
    if existing_steps is not None and not isinstance(existing_steps, list):
        raise ValueError("Existing ledger field 'steps' must be a list")

    created_at = existing.get("created_at") if existing else utc_now()
    return {
        "ledger_version": LEDGER_VERSION,
        "created_at": created_at,
        "updated_at": utc_now(),
        "description": (
            "Task ownership ledger for the Temu visual potential automation loop. "
            "It records who performs each step today and what should replace that owner next."
        ),
        "steps": merge_steps(existing_steps),
    }


def render_markdown(ledger: dict[str, Any]) -> str:
    lines = [
        "# Automation Task Ledger",
        "",
        ledger["description"],
        "",
        f"- Ledger version: {ledger['ledger_version']}",
        f"- Created at: {ledger['created_at']}",
        f"- Updated at: {ledger['updated_at']}",
        "",
        "| Step | Current owner | Replacement target | Status | Evidence | Next action |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for step in ledger["steps"]:
        evidence = "<br>".join(str(item) for item in step.get("evidence", []))
        lines.append(
            "| {name} | {owner} | {target} | {status} | {evidence} | {next_action} |".format(
                name=escape_table_text(step.get("name", step.get("id", ""))),
                owner=escape_table_text(step.get("owner_current", "")),
                target=escape_table_text(step.get("replacement_target", "")),
                status=escape_table_text(step.get("status", "")),
                evidence=escape_table_text(evidence),
                next_action=escape_table_text(step.get("next_action", "")),
            )
        )
    lines.append("")
    return "\n".join(lines)


def escape_table_text(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", "<br>")


def write_outputs(ledger: dict[str, Any], json_path: Path, markdown_path: Path) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(ledger), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate or update the automation task ownership ledger.",
    )
    parser.add_argument("--json-output", default=str(DEFAULT_JSON), help="Path to the JSON ledger output.")
    parser.add_argument("--md-output", default=str(DEFAULT_MARKDOWN), help="Path to the Markdown ledger output.")
    args = parser.parse_args()

    json_path = Path(args.json_output)
    markdown_path = Path(args.md_output)
    existing = load_existing(json_path)
    ledger = build_ledger(existing)
    write_outputs(ledger, json_path, markdown_path)

    print(
        json.dumps(
            {
                "steps": len(ledger["steps"]),
                "json_output": str(json_path),
                "markdown_output": str(markdown_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
