# Human RPA Module

This module provides a Hermes-friendly, visible browser automation layer.

Safety boundary:

- It does not implement fingerprint spoofing, stealth bypass, CAPTCHA bypass, or account-risk evasion.
- It is intended for user-supervised automation, QA, and permitted data collection.
- If a human verification or CAPTCHA page is detected, the run stops and reports `human_verification_required`.

## Structure

```text
rpa/
  configs/
    example_job.json
  human_rpa/
    __init__.py
    config.py
    exceptions.py
    human_rpa.py
    logger.py
    mouse.py
    runner.py
    status.py
```

## Install

```bash
pip install -r requirements.txt
python -m playwright install chromium
```

## Run

```bash
python -m rpa.human_rpa.runner --config rpa/configs/example_job.json
```

Hermes can call the same command with a generated JSON config, then read:

- status: `rpa/output/status.json`
- logs: `rpa/logs/*.jsonl`
- extracted data: configured `output_path`

## Supported Actions

- `goto`
- `idle`
- `click`
- `type`
- `scroll`
- `extract_text`
- `extract_attr`
- `screenshot`

All clicks and scrolls use the visible mouse surface through Playwright.
Typing is streamed character by character with configurable delay.
