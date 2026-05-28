from __future__ import annotations

import argparse
import asyncio
import json

from .config import load_config
from .exceptions import HumanVerificationRequired
from .human_rpa import HumanRPA


async def run_config(config_path: str) -> dict:
    config = load_config(config_path)
    async with HumanRPA(config) as rpa:
        return await rpa.run()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a Hermes-compatible visible HumanRPA job.")
    parser.add_argument("--config", required=True, help="Path to JSON job config.")
    args = parser.parse_args()
    try:
        result = asyncio.run(run_config(args.config))
        print(json.dumps({"ok": True, "data": result}, ensure_ascii=False, indent=2))
    except HumanVerificationRequired as exc:
        print(json.dumps({"ok": False, "status": "human_verification_required", "message": str(exc)}, ensure_ascii=False, indent=2))
        raise SystemExit(2)


if __name__ == "__main__":
    main()
