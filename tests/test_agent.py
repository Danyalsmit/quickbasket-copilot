"""Tests for Feature 2 agent, chat command and settings (R24 to R29).

One test per acceptance criterion in specs/02-agent-logs/spec.md section 4,
named with its ID, plus the chat-turn check for L3-a/L3-b. Tests use
tests/fakes.py, tmp_path logs and monkeypatched settings; no real model or
.env is used.
"""

import io
import json
import re
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import HumanMessage, ToolMessage

from tests.fakes import FakeChatModel

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _make_store(today: str = "2026-12-21") -> Any:
    """Build a fresh Store with an explicit date (never needs .env)."""
    from copilot.store import Store

    return Store(data_dir=str(DATA_DIR), today=today)


def _tools(store: Any) -> dict[str, Any]:
    """Build the agent's tools for one store and index them by name."""
    from copilot.agent import _build_tools

    return {tool.name: tool for tool in _build_tools(store)}


def _tool_text(tool: Any, args: dict[str, Any]) -> str:
    """Call one tool directly and return the text the model would receive."""
    result = tool.invoke(args)
    assert isinstance(result, str)
    return result


def _tool_json(tool: Any, args: dict[str, Any]) -> Any:
    """Call one tool directly and parse its JSON text result."""
    return json.loads(_tool_text(tool, args))


def _prompt(today: str = "2026-12-21") -> str:
    """Return the system prompt built for a fresh store."""
    from copilot.agent import _system_prompt

    return _system_prompt(_make_store(today))


def _build_agent(model: FakeChatModel, store: Any, log_path: Path) -> Any:
    """Build the agent with a tmp_path log file."""
    from copilot.agent import build_agent

    return build_agent(model, store, log_path=str(log_path))


def _invoke(
    agent: Any,
    text: str,
    thread_id: str = "chat-1",
) -> list[Any]:
    """Run one chat turn in a thread and return the resulting messages."""
    result = agent.invoke(
        {"messages": [HumanMessage(content=text)]},
        config={"configurable": {"thread_id": thread_id}},
    )
    assert isinstance(result, dict) and "messages" in result
    return result["messages"]


def _final_text(messages: list[Any]) -> str:
    """Return the final reply text from an agent run."""
    return str(messages[-1].content)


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
    stream: io.StringIO | None = None,
) -> str:
    """Run the chat loop with scripted input and captured output."""
    from copilot.cli import _chat_loop

    scripted = iter(lines)

    def fake_input(prompt: str = "") -> str:
        try:
            return next(scripted)
        except StopIteration:
            raise AssertionError("chat asked for more input than scripted") from None

    monkeypatch.setattr("builtins.input", fake_input)
    output = stream if stream is not None else io.StringIO()
    with redirect_stdout(output):
        _chat_loop(model, store, log_path=str(log_path))
    return output.getvalue()


def _human_contents(messages: list[Any]) -> list[str]:
    """Return the text of every human message in a model call."""
    return [
        str(message.content)
        for message in messages
        if isinstance(message, HumanMessage)
    ]


# ---------------------------------------------------- R24: five tools & inputs


def test_R24a_exactly_five_tools_in_order() -> None:
    from copilot.agent import TOOL_NAMES, _build_tools

    expected = [
        "get_order",
        "find_products",
        "check_refund",
        "issue_refund",
        "create_ticket",
    ]
    tools = _build_tools(_make_store())

    assert TOOL_NAMES == expected
    assert [tool.name for tool in tools] == expected
    assert len(tools) == 5


def test_R24b_exact_tool_inputs() -> None:
    tools = _tools(_make_store())
    expected = {
        "get_order": (["order_id"], []),
        "find_products": (["query"], []),
        "check_refund": (["order_id", "sku", "reason"], []),
        "issue_refund": (["order_id", "sku", "reason"], []),
        "create_ticket": (
            ["summary", "category", "priority"],
            ["order_id"],
        ),
    }

    for name, (required, optional) in expected.items():
        fields = tools[name].args_schema.model_fields
        assert list(fields) == required + optional
        for input_name in required:
            assert fields[input_name].is_required()
        for input_name in optional:
            assert not fields[input_name].is_required()

    create_fields = tools["create_ticket"].args_schema.model_fields
    assert create_fields["order_id"].default is None


def test_R24c_get_order_masks_and_not_found() -> None:
    tools = _tools(_make_store())
    order = _tool_json(tools["get_order"], {"order_id": "#qb1001"})

    assert order["order_id"] == "QB-1001"
    assert order["customer_name"] == "Ayesha Siddiqui"
    assert order["delivered_on"] == "2026-12-20"
    assert order["phone"] == "0300-*****67"
    assert "0300-1234567" not in json.dumps(order)
    items = {item["sku"]: item for item in order["items"]}
    assert items["F-102"]["qty"] == 2
    assert items["G-201"]["qty"] == 1
    assert order["total"] == 3020

    not_found = _tool_text(tools["get_order"], {"order_id": "QB-9999"})
    assert "not found" in not_found.lower()


def test_R24d_find_products_milk_and_blank() -> None:
    tools = _tools(_make_store())
    milk = _tool_json(tools["find_products"], {"query": "milk"})

    assert milk == [
        {
            "sku": "F-102",
            "name": "Fresh milk (1 litre)",
            "category": "fresh",
            "price": 260,
            "in_stock": True,
        }
    ]

    for query in ("", "   "):
        assert _tool_json(tools["find_products"], {"query": query}) == []


def test_R24e_check_refund_eligible_and_not() -> None:
    tools = _tools(_make_store())
    eligible = _tool_json(
        tools["check_refund"],
        {"order_id": "QB-1003", "sku": "E-401", "reason": "not_working"},
    )

    assert eligible["eligible"] is True
    assert eligible["amount"] == 6500
    assert eligible["message"] == "Refund is eligible."

    not_eligible = _tool_json(
        tools["check_refund"],
        {"order_id": "QB-1005", "sku": "F-101", "reason": "damaged"},
    )
    assert not_eligible["eligible"] is False
    assert not_eligible["amount"] == 0
    assert isinstance(not_eligible["message"], str)


def test_R24f_issue_refund_number_and_refusal() -> None:
    store = _make_store()
    tools = _tools(store)
    success = _tool_text(
        tools["issue_refund"],
        {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"},
    )

    assert "RF-0001" in success
    assert "520" in success
    assert [refund["refund_id"] for refund in store.list_refunds()] == ["RF-0001"]

    failure = _tool_text(
        tools["issue_refund"],
        {"order_id": "QB-1005", "sku": "F-101", "reason": "damaged"},
    )
    assert "RF-" not in failure
    assert "Refunds are only allowed for delivered orders." in failure
    assert len(store.list_refunds()) == 1


def test_R24g_create_ticket_number_and_bad_order() -> None:
    store = _make_store()
    tools = _tools(store)
    summary = "Refund not received for returned item"
    success = _tool_text(
        tools["create_ticket"],
        {
            "summary": summary,
            "category": "refund",
            "priority": "normal",
            "order_id": "QB-1003",
        },
    )

    assert "T-0001" in success
    assert store.list_tickets() == [
        {
            "ticket_id": "T-0001",
            "summary": summary,
            "category": "refund",
            "priority": "normal",
            "order_id": "QB-1003",
        }
    ]

    failure = _tool_text(
        tools["create_ticket"],
        {
            "summary": "Bad order ticket",
            "category": "other",
            "priority": "normal",
            "order_id": "QB-9999",
        },
    )
    assert "Ticket order ID is invalid or not found." in failure
    assert "T-0002" not in failure
    assert len(store.list_tickets()) == 1


def test_R24h_tool_docstrings() -> None:
    tools = _tools(_make_store())
    domain_words = {
        "get_order": ["order"],
        "find_products": ["product"],
        "check_refund": ["refund", "eligible"],
        "issue_refund": ["refund"],
        "create_ticket": ["ticket"],
    }

    for name, tool in tools.items():
        description = tool.description.lower()
        assert description.strip()
        assert len(description.split()) >= 12
        assert "use" in description
        for input_name in tool.args:
            assert input_name in description
        for word in domain_words[name]:
            assert word in description

    assert "optional" in tools["create_ticket"].description.lower()


# ------------------------------------------------------ R25: system prompt


def test_R25a_whole_policies_text_in_prompt() -> None:
    policies = (DATA_DIR / "policies.md").read_text(encoding="utf-8")

    assert policies in _prompt()


def test_R25b_policy_facts_in_prompt() -> None:
    prompt = _prompt()
    facts = [
        "9:00 AM to 9:00 PM",
        "every day",
        "same day",
        "next day",
        "Rs 150",
        "Rs 5,000 or more",
        "placed",
        "packed",
        "out_for_delivery",
        "delivered",
        "cancelled",
        "3 to 5 working days",
        "9:00 AM to 11:00 PM",
        "24 hours",
    ]
    for fact in facts:
        assert fact in prompt


def test_R25c_today_date_in_prompt() -> None:
    prompt_21 = _prompt("2026-12-21")
    assert re.search(r"today.{0,50}2026-12-21", prompt_21, re.IGNORECASE)
    assert "2026-12-22" not in prompt_21

    prompt_22 = _prompt("2026-12-22")
    assert re.search(r"today.{0,50}2026-12-22", prompt_22, re.IGNORECASE)
    assert "2026-12-21" not in prompt_22


def test_R25d_tool_and_check_rules_in_prompt() -> None:
    lower = _prompt().lower()

    assert "tool" in lower
    assert any(
        phrase in lower
        for phrase in ("never invent", "do not invent", "don't invent")
    )
    for word in ("order", "price", "date"):
        assert word in lower
    assert "check" in lower
    assert "refund" in lower
    assert "before" in lower
    assert "promis" in lower


def test_R25e_language_and_ticket_rules_in_prompt() -> None:
    lower = _prompt().lower()

    assert "language" in lower
    for language in ("english", "urdu", "roman urdu"):
        assert language in lower
    assert "quickbasket" in lower
    assert "only" in lower
    for topic in ("orders", "products", "delivery", "refunds"):
        assert topic in lower
    assert "create a ticket" in lower
    assert any(phrase in lower for phrase in ("cannot solve", "can't solve"))


def test_R25f_exact_refund_reasons_in_prompt() -> None:
    prompt = _prompt()
    for reason in (
        "damaged",
        "wrong_item",
        "missing",
        "expired",
        "not_working",
        "changed_mind",
    ):
        assert reason in prompt


def test_R25g_ticket_categories_and_priorities_in_prompt() -> None:
    prompt = _prompt()
    for category in (
        "order_status",
        "refund",
        "delivery_problem",
        "product_question",
        "complaint",
        "other",
    ):
        assert category in prompt
    for priority in ("low", "normal", "high", "urgent"):
        assert priority in prompt


def test_R25h_cancel_order_creates_ticket(tmp_path: Path) -> None:
    store = _make_store()
    summary = "Customer asks to cancel order QB-1006"
    model = FakeChatModel(
        replies=[
            {
                "tool": "create_ticket",
                "args": {
                    "summary": summary,
                    "category": "order_status",
                    "priority": "normal",
                    "order_id": "QB-1006",
                },
            },
            "I have created a ticket for your cancellation request.",
        ]
    )
    path = tmp_path / "copilot.jsonl"
    agent = _build_agent(model, store, path)

    messages = _invoke(agent, "Please cancel my order QB-1006")

    assert "ticket" in _final_text(messages).lower()
    assert store.list_tickets() == [
        {
            "ticket_id": "T-0001",
            "summary": summary,
            "category": "order_status",
            "priority": "normal",
            "order_id": "QB-1006",
        }
    ]
    assert store.list_refunds() == []


# ------------------------------------------------------ R26: chat memory


def test_R26a_same_chat_keeps_messages(tmp_path: Path) -> None:
    model = FakeChatModel(replies=["Noted.", "You asked about QB-1001."])
    agent = _build_agent(model, _make_store(), tmp_path / "copilot.jsonl")

    _invoke(agent, "My order is QB-1001", "chat-1")
    messages = _invoke(agent, "What did I order?", "chat-1")

    assert _final_text(messages) == "You asked about QB-1001."
    assert _human_contents(model.received[-1]) == [
        "My order is QB-1001",
        "What did I order?",
    ]


def test_R26b_new_chat_sees_nothing(tmp_path: Path) -> None:
    model = FakeChatModel(
        replies=[
            {
                "tool": "get_order",
                "args": {"order_id": "QB-1001"},
            },
            "Your order QB-1001 was delivered on 2026-12-20.",
            "I have no earlier messages.",
        ]
    )
    agent = _build_agent(model, _make_store(), tmp_path / "copilot.jsonl")

    _invoke(agent, "Where is my order QB-1001?", "chat-a")
    messages = _invoke(agent, "What did I order?", "chat-b")

    assert _final_text(messages) == "I have no earlier messages."
    last_received = model.received[-1]
    assert _human_contents(last_received) == ["What did I order?"]
    assert not any(isinstance(m, ToolMessage) for m in last_received)
    assert not any("QB-1001" in str(m.content) for m in last_received)


def test_R26c_tool_result_stays_in_chat(tmp_path: Path) -> None:
    model = FakeChatModel(
        replies=[
            {
                "tool": "get_order",
                "args": {"order_id": "QB-1001"},
            },
            "Your order QB-1001 was delivered on 2026-12-20.",
            "It was delivered on 2026-12-20.",
        ]
    )
    agent = _build_agent(model, _make_store(), tmp_path / "copilot.jsonl")

    _invoke(agent, "Where is my order QB-1001?", "chat-1")
    messages = _invoke(agent, "When was it delivered?", "chat-1")

    assert _final_text(messages) == "It was delivered on 2026-12-20."
    tool_messages = [
        message
        for message in model.received[-1]
        if isinstance(message, ToolMessage)
    ]
    assert any(
        "QB-1001" in str(message.content)
        and "2026-12-20" in str(message.content)
        for message in tool_messages
    )


def test_R26d_new_starts_fresh_chat(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            "Noted QB-1001.",
            "You asked about QB-1001.",
            "Yes, it was delivered.",
            "Your order QB-1003 is out for delivery.",
        ]
    )
    output = _run_chat(
        monkeypatch,
        model,
        _make_store(),
        path,
        [
            "My order is QB-1001",
            "What did I order?",
            "Is it delivered?",
            "new",
            "Where is my order QB-1003?",
            "exit",
        ],
    )

    assert "Your order QB-1003 is out for delivery." in output
    message_ins = [
        line for line in _read_log(path) if line["event"] == "message_in"
    ]
    assert len(message_ins) == 4
    old_ids = [line["thread_id"] for line in message_ins[:3]]
    assert len(set(old_ids)) == 1
    assert message_ins[-1]["thread_id"] != old_ids[0]

    last_received = model.received[-1]
    assert _human_contents(last_received) == ["Where is my order QB-1003?"]
    contents = [str(message.content) for message in last_received]
    for old_text in (
        "My order is QB-1001",
        "What did I order?",
        "Is it delivered?",
        "Noted QB-1001.",
    ):
        assert all(old_text not in content for content in contents)


# ------------------------------------------------------ R27: terminal chat


def test_R27a_chat_shows_tool_step_before_reply(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    reply = "Your order QB-1001 was delivered on 2026-12-20."
    model = FakeChatModel(
        replies=[
            {"tool": "get_order", "args": {"order_id": "QB-1001"}},
            reply,
        ]
    )
    output = _run_chat(
        monkeypatch,
        model,
        _make_store(),
        tmp_path / "copilot.jsonl",
        ["Where is my order QB-1001?", "exit"],
    )

    step_lines = [line for line in output.splitlines() if "get_order" in line]
    assert step_lines
    step_line = step_lines[0]
    assert "QB-1001" in step_line
    assert "ok" in step_line.lower()
    assert reply in output
    assert output.index(step_line) < output.index(reply)


def test_R27b_reply_printed_once_at_end(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    store = _make_store()
    reply = "Your order QB-1001 was delivered on 2026-12-20."
    model = FakeChatModel(
        replies=[
            {"tool": "get_order", "args": {"order_id": "QB-1001"}},
            reply,
        ]
    )
    stream = io.StringIO()
    seen_during_tool: list[str] = []
    original_get_order = store.get_order

    def wrapped_get_order(order_id: str) -> Any:
        seen_during_tool.append(stream.getvalue())
        return original_get_order(order_id)

    monkeypatch.setattr(store, "get_order", wrapped_get_order)
    output = _run_chat(
        monkeypatch,
        model,
        store,
        tmp_path / "copilot.jsonl",
        ["Where is my order QB-1001?", "exit"],
        stream=stream,
    )

    assert seen_during_tool
    assert all(reply not in seen for seen in seen_during_tool)
    assert output.count(reply) == 1
    assert output.index("get_order") < output.index(reply)


def test_R27c_two_tool_steps_in_order(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    reply = "I checked your order and found milk."
    model = FakeChatModel(
        replies=[
            {
                "tool": "get_order",
                "args": {"order_id": "QB-1001"},
                "id": "call_1",
            },
            {
                "tool": "find_products",
                "args": {"query": "milk"},
                "id": "call_2",
            },
            reply,
        ]
    )
    output = _run_chat(
        monkeypatch,
        model,
        _make_store(),
        tmp_path / "copilot.jsonl",
        ["Check my order and milk", "exit"],
    )

    order_lines = [line for line in output.splitlines() if "get_order" in line]
    product_lines = [
        line for line in output.splitlines() if "find_products" in line
    ]
    assert order_lines and "QB-1001" in order_lines[0]
    assert product_lines and "milk" in product_lines[0]
    order_pos = output.index(order_lines[0])
    product_pos = output.index(product_lines[0])
    reply_pos = output.index(reply)
    assert order_pos < product_pos < reply_pos
    assert output.count(reply) == 1


def test_R27d_new_command_ignores_case(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=["Answer one.", "Answer two.", "Answer three."]
    )
    output = _run_chat(
        monkeypatch,
        model,
        _make_store(),
        path,
        [
            "First question",
            "new",
            "Second question",
            "  NEW  ",
            "Third question",
            "exit",
        ],
    )

    for reply in ("Answer one.", "Answer two.", "Answer three."):
        assert reply in output
    message_ins = [
        line for line in _read_log(path) if line["event"] == "message_in"
    ]
    assert len(message_ins) == 3
    thread_ids = [line["thread_id"] for line in message_ins]
    assert len(set(thread_ids)) == 3
    assert len(model.received) == 3
    assert _human_contents(model.received[0]) == ["First question"]
    assert _human_contents(model.received[1]) == ["Second question"]
    assert _human_contents(model.received[2]) == ["Third question"]


@pytest.mark.parametrize("exit_text", ["exit", "  EXIT  "])
def test_R27e_exit_command_ignores_case(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    exit_text: str,
) -> None:
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(replies=["Hi there."])

    output = _run_chat(
        monkeypatch,
        model,
        _make_store(),
        path,
        ["Hello", exit_text],
    )

    assert output.count("Hi there.") == 1
    assert "Traceback" not in output
    message_ins = [
        line for line in _read_log(path) if line["event"] == "message_in"
    ]
    assert len(message_ins) == 1
    assert message_ins[0]["text"] == "Hello"
    assert len(model.received) == 1


# ------------------------------------------------------ R28: broken tools


def test_R28a_broken_get_order_apology_and_ticket_offer(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    store = _make_store()

    def broken_get_order(order_id: str) -> Any:
        raise RuntimeError("orders file missing")

    monkeypatch.setattr(store, "get_order", broken_get_order)
    model = FakeChatModel(
        replies=[
            {"tool": "get_order", "args": {"order_id": "QB-1001"}},
            (
                "Sorry, I could not look up your order right now. "
                "I can create a support ticket for you."
            ),
            "I can still help with other questions.",
        ]
    )
    agent = _build_agent(model, store, tmp_path / "copilot.jsonl")

    first_messages = _invoke(agent, "Where is my order QB-1001?")
    reply = _final_text(first_messages).lower()
    assert "sorry" in reply
    assert "ticket" in reply
    assert any(
        isinstance(message, ToolMessage)
        for message in model.received[1]
    )

    next_messages = _invoke(agent, "Can you help with something else?")
    assert _final_text(next_messages) == "I can still help with other questions."


def test_R28b_broken_create_ticket_apology(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    store = _make_store()

    def broken_create_ticket(
        summary: str,
        category: str,
        priority: str,
        order_id: str | None = None,
    ) -> Any:
        raise RuntimeError("ticket database offline")

    monkeypatch.setattr(store, "create_ticket", broken_create_ticket)
    model = FakeChatModel(
        replies=[
            {
                "tool": "create_ticket",
                "args": {
                    "summary": "Customer needs help",
                    "category": "other",
                    "priority": "normal",
                },
            },
            "I'm sorry, I could not create a ticket right now.",
            "I can still answer your questions.",
        ]
    )
    agent = _build_agent(model, store, tmp_path / "copilot.jsonl")

    first_messages = _invoke(agent, "Please create a ticket for me")
    reply = _final_text(first_messages).lower()
    assert "sorry" in reply
    assert "ticket" in reply
    assert any(
        isinstance(message, ToolMessage)
        for message in model.received[1]
    )

    next_messages = _invoke(agent, "Can you answer a question?")
    assert _final_text(next_messages) == "I can still answer your questions."
    assert store.list_tickets() == []


def test_R28c_broken_tool_logs_ok_false_and_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    store = _make_store()

    def broken_get_order(order_id: str) -> Any:
        raise RuntimeError("orders file missing")

    monkeypatch.setattr(store, "get_order", broken_get_order)
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            {"tool": "get_order", "args": {"order_id": "QB-1001"}},
            "Sorry, I could not look up your order.",
        ]
    )
    agent = _build_agent(model, store, path)

    _invoke(agent, "Where is my order QB-1001?")

    tool_lines = [
        line
        for line in _read_log(path)
        if line.get("event") == "tool_call" and line.get("tool") == "get_order"
    ]
    assert any(line["ok"] is False for line in tool_lines)

    error_lines = [
        line for line in _read_log(path) if line.get("event") == "error"
    ]
    assert len(error_lines) == 1
    error_line = error_lines[0]
    assert error_line["level"] == "ERROR"
    assert "get_order" in str(error_line["where"])
    assert "orders file missing" in str(error_line["error"])


def test_R28d_normal_refusal_is_not_a_crash(
    tmp_path: Path,
) -> None:
    store = _make_store()
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            {
                "tool": "check_refund",
                "args": {
                    "order_id": "QB-1001",
                    "sku": "H-301",
                    "reason": "damaged",
                },
            },
            "H-301 is not on order QB-1001, so it cannot be refunded.",
            "You're welcome.",
        ]
    )
    agent = _build_agent(model, store, path)

    messages = _invoke(agent, "Can I refund H-301 on QB-1001?")
    assert "cannot be refunded" in _final_text(messages)

    tool_messages = [
        message
        for message in model.received[1]
        if isinstance(message, ToolMessage)
    ]
    assert tool_messages
    payload = json.loads(str(tool_messages[0].content))
    assert payload["eligible"] is False
    assert payload["amount"] == 0
    assert isinstance(payload["message"], str)

    next_messages = _invoke(agent, "Thanks")
    assert _final_text(next_messages) == "You're welcome."
    assert [
        line for line in _read_log(path) if line.get("event") == "error"
    ] == []


def test_R28e_next_message_works_after_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    store = _make_store()
    original_get_order = store.get_order
    calls = {"count": 0}

    def flaky_get_order(order_id: str) -> Any:
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("orders file missing")
        return original_get_order(order_id)

    monkeypatch.setattr(store, "get_order", flaky_get_order)
    model = FakeChatModel(
        replies=[
            {"tool": "get_order", "args": {"order_id": "QB-1001"}},
            "Sorry, I could not check that order. I can create a ticket.",
            {
                "tool": "get_order",
                "args": {"order_id": "QB-1003"},
                "id": "call_2",
            },
            "Your order QB-1003 was delivered on 2026-12-14.",
        ]
    )
    agent = _build_agent(model, store, tmp_path / "copilot.jsonl")

    first_messages = _invoke(agent, "Where is my order QB-1001?")
    assert "sorry" in _final_text(first_messages).lower()
    second_messages = _invoke(agent, "Where is my order QB-1003?")
    assert _final_text(second_messages) == (
        "Your order QB-1003 was delivered on 2026-12-14."
    )

    last_received = model.received[-1]
    assert "Where is my order QB-1001?" in _human_contents(last_received)
    assert any(
        isinstance(message, ToolMessage)
        and "QB-1003" in str(message.content)
        and "2026-12-14" in str(message.content)
        for message in last_received
    )


# ------------------------------------------------------ R29: settings and key


def test_R29a_model_name_comes_from_settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import copilot.config as config

    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")
    created_names: list[str] = []
    created_models: list[FakeChatModel] = []

    def fake_init_chat_model(
        model_name: str,
        **kwargs: Any,
    ) -> FakeChatModel:
        created_names.append(model_name)
        model = FakeChatModel(replies=["Hello from the configured model."])
        created_models.append(model)
        return model

    monkeypatch.setattr(config, "init_chat_model", fake_init_chat_model)
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-flash-lite")
    first = config.get_model()
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-pro-preview")
    second = config.get_model()

    assert created_names == [
        "google_genai:gemini-3.1-flash-lite",
        "google_genai:gemini-3.1-pro-preview",
    ]
    assert isinstance(first, FakeChatModel)
    assert isinstance(second, FakeChatModel)
    assert first is not second
    assert first is created_models[0]

    agent = _build_agent(first, _make_store(), tmp_path / "copilot.jsonl")
    messages = _invoke(agent, "Hello")
    assert _final_text(messages) == "Hello from the configured model."


def test_R29b_no_model_name_or_key_in_copilot_code() -> None:
    root = Path(__file__).resolve().parents[1] / "copilot"
    checked_files = [
        root / "agent.py",
        root / "store.py",
        root / "logs.py",
        root / "safety.py",
    ]
    for path in checked_files:
        assert path.is_file()
        text = path.read_text(encoding="utf-8")
        lowered = text.lower()
        assert "gemini" not in lowered
        assert "google_genai" not in lowered
        assert "google_api_key" not in lowered
        assert "init_chat_model" not in text
        assert "chatgooglegenerativeai" not in lowered

    for path in root.glob("*.py"):
        if path.name != "config.py":
            assert "init_chat_model" not in path.read_text(encoding="utf-8")


def test_R29c_missing_model_stops_with_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import copilot.config as config

    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")

    for value in (None, ""):
        if value is None:
            monkeypatch.delenv("MODEL", raising=False)
        else:
            monkeypatch.setenv("MODEL", value)
        with pytest.raises(SystemExit) as excinfo:
            config.get_model()
        message = str(excinfo.value)
        assert "MODEL" in message
        assert "test-key-not-real" not in message


def test_R29d_missing_key_stops_with_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import copilot.config as config

    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-flash-lite")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")

    for value in (None, ""):
        if value is None:
            monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
        else:
            monkeypatch.setenv("GOOGLE_API_KEY", value)
        with pytest.raises(SystemExit) as excinfo:
            config.get_model()
        message = str(excinfo.value)
        assert "GOOGLE_API_KEY" in message
        assert "test-key-not-real" not in message


def test_R29e_key_never_in_terminal_or_log(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    key = "test-key-not-real"
    monkeypatch.setenv("GOOGLE_API_KEY", key)
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            {"tool": "get_order", "args": {"order_id": "QB-1001"}},
            "Your order QB-1001 was delivered on 2026-12-20.",
        ]
    )

    output = _run_chat(
        monkeypatch,
        model,
        _make_store(),
        path,
        ["Where is my order QB-1001?", "exit"],
    )

    raw_log = path.read_text(encoding="utf-8")
    assert raw_log
    assert key not in output
    assert key not in raw_log


# --------------------------------------- chat logging and key checks


def test_L3ab_one_chat_turn_logs_one_message_in_and_out(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(replies=["Hello! How can I help?"])

    _run_chat(
        monkeypatch,
        model,
        _make_store(),
        path,
        ["Hi there", "exit"],
    )

    lines = _read_log(path)
    message_in = [line for line in lines if line["event"] == "message_in"]
    message_out = [line for line in lines if line["event"] == "message_out"]
    assert len(message_in) == 1
    assert len(message_out) == 1
    assert message_in[0]["thread_id"] == message_out[0]["thread_id"]


def test_L4g_api_key_never_logged(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    key = "test-key-not-real"
    monkeypatch.setenv("GOOGLE_API_KEY", key)
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            {"tool": "get_order", "args": {"order_id": "QB-1001"}},
            "Your order QB-1001 was delivered on 2026-12-20.",
        ]
    )

    output = _run_chat(
        monkeypatch,
        model,
        _make_store(),
        path,
        ["Where is my order QB-1001?", "exit"],
    )

    raw_log = path.read_text(encoding="utf-8")
    events = {line["event"] for line in _read_log(path)}
    assert {"message_in", "message_out", "tool_call"} <= events
    assert key not in raw_log
    assert key not in output


# ------------------------------------------------------ L5: tool call fields


def test_L5a_tool_call_success_fields(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            {"tool": "get_order", "args": {"order_id": "QB-1001"}},
            "Your order QB-1001 was delivered.",
        ]
    )
    agent = _build_agent(model, _make_store(), path)
    ticks = iter([0.0, 0.012])
    monkeypatch.setattr("time.perf_counter", lambda: next(ticks))

    _invoke(agent, "Where is my order QB-1001?")

    tool_lines = [
        line
        for line in _read_log(path)
        if line["event"] == "tool_call" and line["tool"] == "get_order"
    ]
    assert len(tool_lines) == 1
    line = tool_lines[0]
    assert line["tool"] == "get_order"
    assert line["args"] == {"order_id": "QB-1001"}
    assert line["ok"] is True
    assert line["ms"] == 12


def test_L5b_tool_call_error_ok_false(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    store = _make_store()

    def broken_get_order(order_id: str) -> Any:
        raise RuntimeError("orders file missing")

    monkeypatch.setattr(store, "get_order", broken_get_order)
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            {"tool": "get_order", "args": {"order_id": "QB-1001"}},
            "Sorry, I could not look up that order.",
        ]
    )
    agent = _build_agent(model, store, path)

    _invoke(agent, "Where is my order QB-1001?")

    tool_lines = [
        line
        for line in _read_log(path)
        if line["event"] == "tool_call" and line["tool"] == "get_order"
    ]
    assert len(tool_lines) == 1
    assert tool_lines[0]["ok"] is False


def test_L5c_refusal_is_ok_true(tmp_path: Path) -> None:
    from langgraph.types import Command

    store = _make_store()
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            {
                "tool": "issue_refund",
                "args": {
                    "order_id": "QB-1005",
                    "sku": "F-101",
                    "reason": "damaged",
                },
            },
            "That refund cannot be issued because the order is not delivered.",
        ]
    )
    agent = _build_agent(model, store, path)

    pending = agent.invoke(
        {"messages": [HumanMessage(content="Please refund QB-1005 F-101 damaged")]},
        config={"configurable": {"thread_id": "chat-1"}},
    )
    interrupt = pending["__interrupt__"][0]
    reason = "Staff approved to check store refusal"
    agent.invoke(
        Command(
            resume={
                interrupt.id: {
                    "type": "approve",
                    "reason": reason,
                }
            }
        ),
        config={
            "configurable": {
                "thread_id": "chat-1",
                "approval_decision": "approve",
                "approval_reason": reason,
            }
        },
    )

    tool_lines = [
        line
        for line in _read_log(path)
        if line["event"] == "tool_call" and line["tool"] == "issue_refund"
    ]
    assert len(tool_lines) == 1
    assert tool_lines[0]["ok"] is True

    tool_messages = [
        message
        for message in model.received[1]
        if isinstance(message, ToolMessage)
    ]
    assert tool_messages
    assert "Refunds are only allowed for delivered orders." in str(
        tool_messages[0].content
    )
    assert store.list_refunds() == []
