"""Setup tests (S7): data files, fake model in an agent, settings from env."""

import json
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.tools import tool

from copilot.config import get_model, store_today
from tests.fakes import FakeChatModel

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_S7_data_files_load() -> None:
    orders = json.loads((REPO_ROOT / "data" / "orders.json").read_text(encoding="utf-8"))
    products = json.loads(
        (REPO_ROOT / "data" / "products.json").read_text(encoding="utf-8")
    )
    assert len(orders) == 25
    assert len(products) == 20
    assert (REPO_ROOT / "data" / "policies.md").is_file()


def test_S7_fake_model_calls_tool_inside_agent() -> None:
    calls: list[str] = []

    @tool
    def get_order(order_id: str) -> str:
        """Look up an order by its ID."""
        calls.append(order_id)
        return '{"order_id": "QB-1001", "status": "delivered"}'

    model = FakeChatModel(
        replies=[
            {"tool": "get_order", "args": {"order_id": "QB-1001"}},
            "Your order QB-1001 was delivered.",
        ]
    )
    from langchain.agents import create_agent

    agent = create_agent(model=model, tools=[get_order])
    result = agent.invoke(
        {"messages": [HumanMessage(content="Where is my order QB-1001?")]}
    )

    assert calls == ["QB-1001"]
    assert any(
        isinstance(m, ToolMessage) and "QB-1001" in str(m.content)
        for m in result["messages"]
    )
    assert result["messages"][-1].content == "Your order QB-1001 was delivered."
    assert model.received
    assert model.bound_tool_names == ["get_order"]


def test_S7_settings_are_read_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("STORE_TODAY", "2026-12-21")
    assert store_today() == "2026-12-21"

    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.delenv("MODEL", raising=False)
    try:
        get_model()
    except SystemExit as exc:
        assert "GOOGLE_API_KEY" in str(exc)
    else:
        raise AssertionError("get_model() must stop when the key is missing")

    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-flash-lite")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")
    model = get_model()
    assert isinstance(model, BaseChatModel)
