from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel


router = APIRouter(prefix="/api/rpa", tags=["rpa-control"])

STORAGE_DIR = Path(__file__).resolve().parents[3] / "storage"
PROJECT_ROOT = Path(__file__).resolve().parents[4]
CONTROL_STATE_PATH = STORAGE_DIR / "rpa_control_state.json"
ANALYSIS_STATE_PATH = STORAGE_DIR / "temu_analysis_job_state.json"
ANALYSIS_STDOUT_PATH = STORAGE_DIR / "temu_analysis_stdout.log"
ANALYSIS_STDERR_PATH = STORAGE_DIR / "temu_analysis_stderr.log"
DEFAULT_CANDIDATES_PATH = PROJECT_ROOT / "outputs" / "1688_temu_validation_tasks_with_terms_workbench_latest.xlsx"
TEMU_ANALYSIS_SCRIPT = PROJECT_ROOT / "scripts" / "temu_frontend_competition.py"


class RpaControlUpdate(BaseModel):
    status: Literal["running", "paused"]
    source: str = "frontend"


class TemuAnalysisStartRequest(BaseModel):
    limit: int = 7
    terms_per_product: int = 1
    clicks: int = 1
    html_scrolls: int = 5
    visual_human: bool = True


def _default_state() -> dict[str, str]:
    now = datetime.now().isoformat(timespec="seconds")
    return {
        "status": "running",
        "source": "system",
        "updated_at": now,
        "note": "RPA reads this file before browser actions. Set paused to stop at the next checkpoint.",
    }


def _read_state() -> dict[str, str]:
    if not CONTROL_STATE_PATH.exists():
        return _default_state()
    try:
        data = json.loads(CONTROL_STATE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return _default_state()
    state = _default_state()
    state.update({key: str(value) for key, value in data.items() if value is not None})
    if state["status"] not in {"running", "paused"}:
        state["status"] = "running"
    return state


def _write_state(status: str, source: str) -> dict[str, str]:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    state = {
        "status": status,
        "source": source,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "note": "RPA reads this file before browser actions. Set paused to stop at the next checkpoint.",
    }
    CONTROL_STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return state


def _read_analysis_state() -> dict[str, object]:
    state = {
        "status": "idle",
        "pid": None,
        "started_at": "",
        "finished_at": "",
        "output_prefix": "",
        "candidates_path": str(DEFAULT_CANDIDATES_PATH),
        "latest_output": str(PROJECT_ROOT / "outputs" / "temu_competitor_validation_latest.xlsx"),
        "message": "Temu analysis has not started.",
    }
    if ANALYSIS_STATE_PATH.exists():
        try:
            loaded = json.loads(ANALYSIS_STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                state.update(loaded)
        except json.JSONDecodeError:
            pass

    pid = state.get("pid")
    if state.get("status") == "running" and isinstance(pid, int) and not _is_process_running(pid):
        state["status"] = "finished"
        state["finished_at"] = datetime.now().isoformat(timespec="seconds")
        state["message"] = "Temu analysis process finished. Refresh products to read latest output."
        _write_analysis_state(state)
    return state


def _write_analysis_state(state: dict[str, object]) -> dict[str, object]:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    ANALYSIS_STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return state


def _is_process_running(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        result = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}"],
            capture_output=True,
            check=False,
            text=True,
            timeout=3,
        )
    except Exception:  # noqa: BLE001
        return False
    return str(pid) in result.stdout


def _start_temu_analysis(payload: TemuAnalysisStartRequest) -> dict[str, object]:
    if not TEMU_ANALYSIS_SCRIPT.exists():
        raise HTTPException(status_code=500, detail=f"Temu analysis script not found: {TEMU_ANALYSIS_SCRIPT}")
    if not DEFAULT_CANDIDATES_PATH.exists():
        raise HTTPException(status_code=400, detail=f"请先导入或生成 1688 验证任务表：{DEFAULT_CANDIDATES_PATH}")

    current = _read_analysis_state()
    current_pid = current.get("pid")
    if current.get("status") == "running" and isinstance(current_pid, int) and _is_process_running(current_pid):
        return current

    _write_state("running", "temu-analysis-start")
    started_at = datetime.now().isoformat(timespec="seconds")
    output_prefix = f"temu_competitor_validation_workbench_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    command = [
        sys.executable,
        str(TEMU_ANALYSIS_SCRIPT),
        "--candidates",
        str(DEFAULT_CANDIDATES_PATH),
        "--limit",
        str(max(1, min(payload.limit, 50))),
        "--terms-per-product",
        str(max(1, min(payload.terms_per_product, 8))),
        "--clicks",
        str(max(0, min(payload.clicks, 5))),
        "--html-scrolls",
        str(max(1, min(payload.html_scrolls, 20))),
        "--wait-min",
        "2",
        "--wait-max",
        "3",
        "--output-prefix",
        output_prefix,
    ]
    if payload.visual_human:
        command.append("--visual-human")

    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    stdout = ANALYSIS_STDOUT_PATH.open("a", encoding="utf-8")
    stderr = ANALYSIS_STDERR_PATH.open("a", encoding="utf-8")
    try:
        process = subprocess.Popen(  # noqa: S603 - controlled local script and fixed args.
            command,
            cwd=str(PROJECT_ROOT),
            stdout=stdout,
            stderr=stderr,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW,
        )
    finally:
        stdout.close()
        stderr.close()
    state = {
        "status": "running",
        "pid": process.pid,
        "started_at": started_at,
        "finished_at": "",
        "output_prefix": output_prefix,
        "candidates_path": str(DEFAULT_CANDIDATES_PATH),
        "latest_output": str(PROJECT_ROOT / "outputs" / "temu_competitor_validation_latest.xlsx"),
        "message": "Temu frontend analysis started. Keep Chrome open; handle security verification manually if it appears.",
    }
    return _write_analysis_state(state)


@router.get("/control")
def get_rpa_control_state():
    return _read_state()


@router.post("/control")
def update_rpa_control_state(payload: RpaControlUpdate):
    return _write_state(payload.status, payload.source)


@router.get("/temu-analysis")
def get_temu_analysis_state():
    return _read_analysis_state()


@router.post("/temu-analysis/start")
def start_temu_analysis(payload: TemuAnalysisStartRequest):
    return _start_temu_analysis(payload)
