"""Setup tests (S7): data files, fake model in an agent, settings from env."""

import json
from pathlib import Path

import pytest
from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.tools import tool
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_pinecone import PineconeVectorStore
from pinecone import Pinecone

from copilot.config import (
    _check_pinecone_index,
    get_embeddings,
    get_model,
    get_vector_client,
    store_today,
)
from tests.fakes import FakeChatModel, fake_embeddings, memory_qdrant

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


def test_P4_fake_embeddings_are_deterministic_and_64_dim() -> None:
    embeddings = fake_embeddings()
    first = embeddings.embed_query("refund policy")
    again = embeddings.embed_query("refund policy")
    other = embeddings.embed_query("delivery areas")

    assert len(first) == 64
    assert first == again
    assert first != other


def test_P4_memory_qdrant_searches_offline() -> None:
    client = memory_qdrant()
    client.create_index(name="test-help", dimension=64, metric="cosine", spec=None)
    store = PineconeVectorStore(
        index=client.Index("test-help"),
        embedding=fake_embeddings(),
    )
    store.add_documents(
        [
            Document(
                page_content="Refunds are paid within 7 days.",
                metadata={"source": "Refund policy › How refunds are paid"},
            ),
            Document(
                page_content="Delivery is free over Rs 5000.",
                metadata={"source": "Delivery times and fees › Delivery fee"},
            ),
        ],
        ids=["refund", "delivery"],
        async_req=False,
    )

    results = store.similarity_search_with_score("Refunds are paid within 7 days.", k=1)

    assert results[0][0].page_content == "Refunds are paid within 7 days."
    assert results[0][1] > 0.99
    assert len(client.Index("test-help").vectors) == 2


def test_P3_get_embeddings_reads_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("EMBEDDING_MODEL", "gemini-embedding-001")
    monkeypatch.setenv("EMBEDDING_DIM", "768")

    embeddings = get_embeddings()

    assert isinstance(embeddings, GoogleGenerativeAIEmbeddings)
    assert embeddings.output_dimensionality == 768
    assert "gemini-embedding-001" in str(embeddings.model)
    assert embeddings.task_type is None

    monkeypatch.setenv("GOOGLE_API_KEY", "")
    with pytest.raises(SystemExit) as exc:
        get_embeddings()
    assert "GOOGLE_API_KEY" in str(exc.value)


def test_P3_get_vector_client_reads_pinecone_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PINECONE_API_KEY", "test-key-not-real")

    client = get_vector_client()

    assert isinstance(client, Pinecone)

    monkeypatch.setenv("PINECONE_API_KEY", "")
    with pytest.raises(SystemExit) as exc:
        get_vector_client()
    assert "PINECONE_API_KEY" in str(exc.value)


def test_P3_rag_check_fails_on_dimension_mismatch() -> None:
    passing = memory_qdrant()
    passing.create_index(name="help-index", dimension=768, metric="cosine", spec=None)
    _check_pinecone_index(passing, "help-index", 768)

    failing = memory_qdrant()
    failing.create_index(name="help-index", dimension=384, metric="cosine", spec=None)
    with pytest.raises(SystemExit) as exc:
        _check_pinecone_index(failing, "help-index", 768)

    assert "does not match EMBEDDING_DIM 768" in str(exc.value)


def test_P6_env_example_has_phase2_settings_without_values() -> None:
    lines = (REPO_ROOT / ".env.example").read_text(encoding="utf-8").splitlines()

    for expected in [
        "EMBEDDING_MODEL=gemini-embedding-001",
        "EMBEDDING_DIM=768",
        "PINECONE_API_KEY=",
        "PINECONE_INDEX_NAME=",
        "MIN_SCORE=0.6",
        "DB_PATH=db/quickbasket.db",
        "FRONTEND_ORIGIN=http://localhost:3000",
        "MAX_MESSAGES_PER_10_MIN=20",
    ]:
        assert expected in lines


def test_G18a_no_keys_in_web_page() -> None:
    fake_key = "test-gemini-key-12345-not-real"
    web_dir = REPO_ROOT / "web"
    for path in sorted(web_dir.rglob("*")):
        if path.is_file() and "node_modules" not in str(path):
            try:
                content = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            assert fake_key not in content, f"fake key found in {path}"
            assert "GOOGLE_API_KEY" not in content.upper()
            assert "QDRANT_API_KEY" not in content.upper()
            assert "PINECONE_API_KEY" not in content.upper()
