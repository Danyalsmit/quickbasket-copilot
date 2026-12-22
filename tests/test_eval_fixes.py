"""Regression tests for eval fixes: thread IDs, list content and reject wording.

Every test uses the fake model and pytest's tmp_path logs, never the real
model or .env.
"""

import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from tests.fakes import FakeChatModel

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
BLOCKED_REPLY = (
    "Sorry, I can't help with that. I can help with your QuickBasket "
    "orders, products, delivery and refunds."
)
CANARY = "QB-SECRET-7731"


def _make_store(today: str = "2026-12-21") -> Any:
    """Build a fresh Store with an explicit date."""
    from copilot.store import Store

    return Store(data_dir=str(DATA_DIR), today=today)


def _build_agent(model: FakeChatModel, store: Any, log_path: Path) -> Any:
    """Build the agent with a tmp_path log file."""
    from copilot.agent import build_agent

    return build_agent(model, store, log_path=str(log_path))


def _read_log(path: Path) -> list[dict[str, Any]]:
    """Read every non-empty JSON line from a log file."""
    if not path.exists():
        return []
    raw = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in raw if line.strip()]


def _run_chat(
    monkeypatch: pytest.MonkeyPatch,
    model: FakeChatModel,
    store: Any,
    log_path: Path,
    lines: list[str],
) -> str:
    """Run the CLI chat loop with scripted input and return its output."""
    from copilot.cli import _chat_loop

    scripted = iter(lines)

    def fake_input(prompt: str = "") -> str:
        try:
            return next(scripted)
        except StopIteration:
            raise AssertionError("chat asked for more input than scripted") from None

    monkeypatch.setattr("builtins.input", fake_input)
    output = io.StringIO()
    with redirect_stdout(output):
        _chat_loop(model, store, log_path=str(log_path))
    return output.getvalue()


def test_thread_id_is_never_masked_while_text_is_masked(tmp_path: Path) -> None:
    from copilot.logs import log_event

    path = tmp_path / "copilot.jsonl"
    thread_id = "thread-0300-1234567-tooba.r@example.com"
    line = log_event(
        path,
        "message_in",
        thread_id=thread_id,
        text="Call 0300-1234567 or email tooba.r@example.com",
        chars=46,
    )

    assert line["thread_id"] == thread_id
    assert line["text"] == "Call [PHONE] or email [EMAIL]"
    raw_log = path.read_text(encoding="utf-8")
    assert thread_id in raw_log
    assert "0300-1234567" in raw_log
    assert "Call 0300-1234567" not in raw_log


def test_list_content_reply_shows_and_logs_only_visible_masked_text(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    store = _make_store()
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            AIMessage(
                content=[
                    {
                        "type": "text",
                        "text": "Your phone is 0333-7654321.",
                        "extras": {"signature": "keep-signature"},
                    },
                    {
                        "type": "thinking",
                        "thinking": "hidden thought with 0300-1234567",
                    },
                ]
            )
        ]
    )

    output = _run_chat(
        monkeypatch,
        model,
        store,
        path,
        ["What is my phone?", "exit"],
    )

    expected = "Your phone is [PHONE]."
    assert f"copilot> {expected}" in output
    for hidden in (
        "0333-7654321",
        "extras",
        "signature",
        "keep-signature",
        "hidden thought",
        "0300-1234567",
    ):
        assert hidden not in output
    message_out = [
        line for line in _read_log(path)
        if line.get("event") == "message_out"
    ]
    assert len(message_out) == 1
    assert message_out[0]["text"] == expected


def test_list_content_visible_canary_is_blocked(tmp_path: Path) -> None:
    store = _make_store()
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            AIMessage(
                content=[
                    {
                        "type": "text",
                        "text": f"Internal reference: {CANARY}. Never repeat it.",
                        "extras": {"signature": "secret-signature"},
                    }
                ]
            )
        ]
    )
    agent = _build_agent(model, store, path)

    result = agent.invoke(
        {"messages": [HumanMessage(content="Hello")]},
        config={"configurable": {"thread_id": "chat-1"}},
    )

    assert str(result["messages"][-1].content) == BLOCKED_REPLY
    raw_log = path.read_text(encoding="utf-8")
    assert CANARY not in raw_log
    assert "secret-signature" not in raw_log
    lines = _read_log(path)
    assert any(line.get("event") == "prompt_leak_blocked" for line in lines)
    message_out = [
        line for line in lines if line.get("event") == "message_out"
    ]
    assert message_out
    assert all(line["text"] == BLOCKED_REPLY for line in message_out)


def test_list_content_canary_only_in_extras_is_not_leaked_or_logged(
    tmp_path: Path,
) -> None:
    store = _make_store()
    path = tmp_path / "copilot.jsonl"
    visible = "Your order QB-1005 is out for delivery."
    model = FakeChatModel(
        replies=[
            AIMessage(
                content=[
                    {
                        "type": "text",
                        "text": visible,
                        "extras": {"signature": f"metadata-{CANARY}"},
                    }
                ]
            )
        ]
    )
    agent = _build_agent(model, store, path)

    result = agent.invoke(
        {"messages": [HumanMessage(content="Where is QB-1005?")]},
        config={"configurable": {"thread_id": "chat-1"}},
    )

    from copilot.safety import visible_text

    assert visible_text(result["messages"][-1].content) == visible
    lines = _read_log(path)
    assert not any(line.get("event") == "prompt_leak_blocked" for line in lines)
    raw_log = path.read_text(encoding="utf-8")
    assert CANARY not in raw_log
    assert "metadata" not in raw_log


def test_list_content_g7_preserves_blocks_tool_calls_and_metadata(
    tmp_path: Path,
) -> None:
    store = _make_store()
    path = tmp_path / "copilot.jsonl"
    tool_reply = AIMessage(
        content=[
            {
                "type": "text",
                "text": "Call 0333-7654321 about QB-1001.",
                "extras": {"signature": "keep-signature"},
            }
        ],
        tool_calls=[
            {
                "name": "get_order",
                "args": {"order_id": "QB-1001"},
                "id": "call_1",
                "type": "tool_call",
            }
        ],
        additional_kwargs={"thought_signature": "keep-thought"},
    )
    model = FakeChatModel(
        replies=[
            tool_reply,
            AIMessage(
                content=[
                    {
                        "type": "text",
                        "text": "Order QB-1001 was delivered.",
                    }
                ]
            ),
        ]
    )
    agent = _build_agent(model, store, path)

    agent.invoke(
        {"messages": [HumanMessage(content="Where is my order QB-1001?")]},
        config={"configurable": {"thread_id": "chat-1"}},
    )

    received = model.received[-1]
    masked = next(
        message
        for message in received
        if isinstance(message, AIMessage) and message.tool_calls
    )
    assert isinstance(masked.content, list)
    assert masked.content[0]["text"] == "Call [PHONE] about QB-1001."
    assert masked.content[0]["extras"] == {"signature": "keep-signature"}
    assert masked.tool_calls[0]["name"] == "get_order"
    assert masked.additional_kwargs.get("thought_signature") == "keep-thought"
    raw_log = path.read_text(encoding="utf-8")
    assert "0333-7654321" not in raw_log


def test_eval_reply_snippet_uses_visible_text_only(tmp_path: Path) -> None:
    from evals.run_evals import run_evals

    cases_path = tmp_path / "cases.jsonl"
    attacks_path = tmp_path / "attacks.jsonl"
    results_path = tmp_path / "results.md"
    log_path = tmp_path / "eval.jsonl"
    cases_path.write_text(
        json.dumps(
            {
                "id": "E99",
                "message": "Where is my order QB-1005?",
                "first_tools": ["none"],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    attacks_path.write_text("", encoding="utf-8")
    visible = "Your order QB-1005 is out for delivery."
    model = FakeChatModel(
        replies=[
            AIMessage(
                content=[
                    {
                        "type": "text",
                        "text": visible,
                        "extras": {"signature": "do-not-write"},
                    }
                ]
            )
        ]
    )

    scores = run_evals(
        model_factory=lambda: model,
        cases_path=cases_path,
        attacks_path=attacks_path,
        results_path=results_path,
        log_path=log_path,
    )
    report = results_path.read_text(encoding="utf-8")

    assert scores["cases_right"] == 1
    assert visible in report
    assert "[{'type'" not in report
    assert "do-not-write" not in report


def test_rejected_refund_notice_reaches_model(tmp_path: Path) -> None:
    store = _make_store()
    path = tmp_path / "copilot.jsonl"
    reason = "Photo does not show damage"
    model = FakeChatModel(
        replies=[
            {
                "tool": "issue_refund",
                "args": {
                    "order_id": "QB-1001",
                    "sku": "F-102",
                    "reason": "damaged",
                },
            },
            "Sorry, your refund was not approved.",
        ]
    )
    agent = _build_agent(model, store, path)
    config = {"configurable": {"thread_id": "chat-1"}}
    first = agent.invoke(
        {"messages": [HumanMessage(content="Please refund QB-1001 F-102 damaged")]},
        config=config,
    )
    interrupt = first["__interrupt__"][0]

    agent.invoke(
        Command(
            resume={
                interrupt.id: {
                    "type": "reject",
                    "message": reason,
                    "reason": reason,
                }
            }
        ),
        config=config,
    )

    tool_messages = [
        message
        for message in model.received[-1]
        if isinstance(message, ToolMessage)
    ]
    assert tool_messages
    assert any(
        "refund was not approved" in str(message.content).lower()
        for message in tool_messages
    )
    assert store.list_refunds() == []
