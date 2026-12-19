"""JSON Lines logging for the QuickBasket Support Copilot."""

import json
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
    every depth; every text is cut to 500 characters, except the text of a
    `guardrail_blocked` event, which is cut to 200. For `message_in`, `chars`
    is the length of the customer text as received, before masking or cutting.
    """
    path = Path(path)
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
            line["thread_id"] = _clean_value(thread_id, 500)

    for key, value in details.items():
        limit = 200 if event == "guardrail_blocked" and key == "text" else 500
        line[key] = _clean_value(value, limit)

    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    return line
