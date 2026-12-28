"""JSON Lines logging for the QuickBasket Support Copilot."""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from copilot.safety import mask_pii


def _clean_value(value: Any, limit: int) -> Any:
    """Mask personal data and cut every string inside a log field value."""
    if isinstance(value, str):
        return mask_pii(value)[:limit]
    if isinstance(value, dict):
        return {
            key: _clean_value(item, limit)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_clean_value(item, limit) for item in value]
    if isinstance(value, tuple):
        return [_clean_value(item, limit) for item in value]
    return value


def log_event(
    path: str | Path,
    event: str,
    level: str = "INFO",
    **fields: Any,
) -> dict[str, Any]:
    """Append one masked JSON log line and return the written dict.

    Makes the file's folder when it is missing. Personal data is masked at
    every depth except `thread_id`, which is never masked; every text is cut
    to 500 characters, except the text of a `guardrail_blocked` event, which
    is cut to 200. For `message_in`, `chars` is the length of the customer
    text as received, before masking or cutting.
    """
    path = Path(path)
    if os.getenv("VERCEL"):
        if not (path.is_absolute() and path.parts[:2] == ("/", "tmp")):
            path = Path("/tmp") / path.name
    path.parent.mkdir(parents=True, exist_ok=True)

    details = dict(fields)
    if event == "message_in" and isinstance(details.get("text"), str):
        details["chars"] = len(details["text"])

    line: dict[str, Any] = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "level": level,
        "event": event,
    }
    if "thread_id" in details:
        thread_id = details.pop("thread_id")
        if thread_id is not None:
            line["thread_id"] = (
                thread_id if isinstance(thread_id, str) else str(thread_id)
            )

    for key, value in details.items():
        limit = 200 if event == "guardrail_blocked" and key == "text" else 500
        line[key] = _clean_value(value, limit)

    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    return line


def summarize_logs(path: str | Path) -> dict[str, int]:
    """Count the eight documented figures from one JSON Lines log file.

    A missing or empty file gives all zeros. Blank lines and lines that are not
    valid JSON objects are skipped without stopping the count.
    """
    summary = {
        "messages_in": 0,
        "messages_out": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "blocked": 0,
        "refunds_approved": 0,
        "refunds_rejected": 0,
        "errors": 0,
    }
    path = Path(path)
    try:
        handle = path.open("r", encoding="utf-8")
    except FileNotFoundError:
        return summary

    with handle:
        for raw in handle:
            raw = raw.strip()
            if not raw:
                continue
            try:
                line = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if not isinstance(line, dict):
                continue

            event = line.get("event")
            if event == "message_in":
                summary["messages_in"] += 1
            elif event == "message_out":
                summary["messages_out"] += 1
            elif event == "tool_call":
                summary["tool_calls"] += 1
                if line.get("ok") is False:
                    summary["tool_errors"] += 1
            elif event in ("guardrail_blocked", "prompt_leak_blocked"):
                summary["blocked"] += 1
            elif event == "approval" and line.get("tool") == "issue_refund":
                decision = line.get("decision")
                if decision in ("approve", "auto"):
                    summary["refunds_approved"] += 1
                elif decision == "reject":
                    summary["refunds_rejected"] += 1

            if line.get("level") == "ERROR":
                summary["errors"] += 1

    return summary
