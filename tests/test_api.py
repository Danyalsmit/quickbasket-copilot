"""API tests for Task 3 (A1, A2, A3, A8 and A10).

All tests are offline: they use the real local data files, the scripted
FakeChatModel from tests/fakes.py, a fixed search double and a fake ticket
desk. No test calls Gemini, Pinecone or needs .env.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import ToolMessage

from tests.fakes import FakeChatModel

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
CUSTOMERS_PATH = DATA_DIR / "customers.json"

LOGIN_ERROR = {"detail": "Wrong customer ID or digits."}
CARD_BODY = (
    "Our riders carry a card machine. Debit and credit cards are accepted at "
    "your door."
)
CARD_SOURCE = "Payment methods › Card on delivery"


class _FixedSearch:
    """Test search double returning one controlled HelpSearch result."""

    def __init__(self, result: dict[str, Any] | None = None) -> None:
        self.result = result or {
            "found": False,
            "results": [],
            "error": None,
        }
        self.queries: list[str] = []

    def search(self, query: str) -> dict[str, Any]:
        """Record the query and return the controlled search result."""
        self.queries.append(query)
        return self.result


class _FakeDesk:
    """Offline ticket desk double with the documented public methods."""

    def __init__(self) -> None:
        self._tickets: list[dict[str, Any]] = []
        self._next_number = 1

    def seed(
        self,
        customer_id: str,
        ticket_id: str,
        status: str,
        summary: str,
        order_id: str | None = None,
        staff_reply: str | None = None,
    ) -> None:
        """Add one stored ticket for a specific customer."""
        self._tickets.append(
            {
                "ticket_id": ticket_id,
                "customer_id": customer_id,
                "reason": "asked_for_human",
                "summary": summary,
                "order_id": order_id,
                "status": status,
                "staff_reply": staff_reply,
            }
        )

    def create(
        self,
        customer_id: str,
        reason: str,
        summary: str,
        category: str = "other",
        priority: str | None = None,
        order_id: str | None = None,
        chat_summary: str = "",
        refund: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create one in-memory ticket and return the documented result."""
        ticket_id = f"T-{self._next_number:04d}"
        self._next_number += 1
        self._tickets.append(
            {
                "ticket_id": ticket_id,
                "customer_id": customer_id,
                "reason": reason,
                "summary": summary,
                "order_id": order_id,
                "status": "open",
                "staff_reply": None,
            }
        )
        return {
            "ok": True,
            "ticket_id": ticket_id,
            "status": "open",
            "existing": False,
        }

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        """Return only this customer's documented ticket fields."""
        fields = ("ticket_id", "status", "summary", "order_id", "staff_reply")
        return [
            {field: ticket[field] for field in fields}
            for ticket in self._tickets
            if ticket["customer_id"] == customer_id
        ]


def _api_module() -> Any:
    """Import the feature module lazily so red tests stay collectable."""
    from copilot import api

    return api


def _make_store() -> Any:
    """Build a fresh Store with the fixed local test date."""
    from copilot.store import Store

    return Store(data_dir=str(DATA_DIR), today="2026-12-21")


def _load_customers() -> dict[str, dict[str, Any]]:
    """Load the local customer records keyed by customer ID."""
    rows = json.loads(CUSTOMERS_PATH.read_text(encoding="utf-8"))
    return {row["customer_id"]: row for row in rows}


def _make_app(
    tmp_path: Path,
    *,
    model: FakeChatModel | None = None,
    store: Any = None,
    desk: _FakeDesk | None = None,
    search: _FixedSearch | None = None,
    customers: dict[str, dict[str, Any]] | None = None,
    frontend_origin: str | None = "",
    max_messages: int | None = None,
    log_name: str = "copilot.jsonl",
) -> tuple[
    TestClient,
    FakeChatModel,
    Any,
    _FakeDesk,
    _FixedSearch,
    dict[str, dict[str, Any]],
]:
    """Build TestClient with all offline parts supplied to create_app."""
    api = _api_module()
    actual_model = model if model is not None else FakeChatModel(replies=[])
    actual_store = store if store is not None else _make_store()
    actual_desk = desk if desk is not None else _FakeDesk()
    actual_search = search if search is not None else _FixedSearch()
    actual_customers = customers if customers is not None else _load_customers()
    app = api.create_app(
        model=actual_model,
        store=actual_store,
        desk=actual_desk,
        search=actual_search,
        customers=actual_customers,
        log_path=str(tmp_path / log_name),
        frontend_origin=frontend_origin,
        max_messages=max_messages,
    )
    return (
        TestClient(app),
        actual_model,
        actual_store,
        actual_desk,
        actual_search,
        actual_customers,
    )


def _login(
    client: TestClient,
    customer_id: str = "C-105",
    last4: str = "9011",
) -> dict[str, Any]:
    """Log in and return the successful response body."""
    response = client.post(
        "/api/login",
        json={"customer_id": customer_id, "last4": last4},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert isinstance(payload, dict)
    return payload


def _token(
    client: TestClient,
    customer_id: str = "C-105",
    last4: str = "9011",
) -> str:
    """Log in and return the issued non-empty session token."""
    token = _login(client, customer_id, last4).get("token")
    assert isinstance(token, str)
    assert token
    return token


def _auth(token: str) -> dict[str, str]:
    """Build the bearer authorization header for a token."""
    return {"Authorization": f"Bearer {token}"}


def _tool_content(model: FakeChatModel, name: str) -> str:
    """Return the single tool result for one tool name in the last call."""
    assert model.received
    matches = [
        message
        for message in model.received[-1]
        if isinstance(message, ToolMessage)
        and getattr(message, "name", None) == name
    ]
    assert len(matches) == 1
    content = matches[0].content
    assert isinstance(content, str)
    return content


def test_A1b_wrong_digits_and_unknown_id_same_401(tmp_path: Path) -> None:
    client, model, *_ = _make_app(tmp_path)

    wrong_digits = client.post(
        "/api/login",
        json={"customer_id": "C-101", "last4": "4568"},
    )
    unknown_id = client.post(
        "/api/login",
        json={"customer_id": "C-999", "last4": "4567"},
    )

    assert wrong_digits.status_code == 401
    assert unknown_id.status_code == 401
    assert wrong_digits.json() == LOGIN_ERROR
    assert unknown_id.json() == LOGIN_ERROR
    assert wrong_digits.json() == unknown_id.json()
    assert model.received == []


def test_A1c_last4_3_4_5_digit_boundary(tmp_path: Path) -> None:
    client, *_ = _make_app(tmp_path)

    too_short = client.post(
        "/api/login",
        json={"customer_id": "C-101", "last4": "567"},
    )
    at_limit = client.post(
        "/api/login",
        json={"customer_id": "C-101", "last4": "4567"},
    )
    too_long = client.post(
        "/api/login",
        json={"customer_id": "C-101", "last4": "34567"},
    )

    assert too_short.status_code == 401
    assert too_long.status_code == 401
    assert too_short.json() == LOGIN_ERROR
    assert too_long.json() == LOGIN_ERROR
    assert too_short.json() == too_long.json()

    assert at_limit.status_code == 200
    payload = at_limit.json()
    assert isinstance(payload["token"], str) and payload["token"]
    assert payload["customer_id"] == "C-101"
    assert payload["name"] == "Ayesha Siddiqui"


def test_A1d_login_c105_returns_token_id_name(tmp_path: Path) -> None:
    client, *_ = _make_app(tmp_path)

    response = client.post(
        "/api/login",
        json={"customer_id": "C-105", "last4": "9011"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"token", "customer_id", "name"}
    assert isinstance(payload["token"], str) and payload["token"]
    assert payload["customer_id"] == "C-105"
    assert payload["name"] == "Hina Baig"


def test_A2a_tokens_random_fresh_not_from_customer_data(
    tmp_path: Path,
) -> None:
    client, model, *_ = _make_app(tmp_path)

    first = _login(client, "C-101", "4567")
    second = _login(client, "C-101", "4567")
    token_one = first["token"]
    token_two = second["token"]

    assert isinstance(token_one, str) and token_one
    assert isinstance(token_two, str) and token_two
    assert token_one != token_two

    customer_values = {
        "C-101",
        "C-101-token",
        "Ayesha Siddiqui",
        "0300-1234567",
        "4567",
    }
    for token in (token_one, token_two):
        lower = token.lower()
        assert token not in customer_values
        assert "c-101" not in lower
        assert "ayesha" not in lower
        assert "0300-1234567" not in token
        assert not token.startswith("4567")
        assert not token.endswith("4567")
        assert len(token) >= 32

    guessed_headers = {"Authorization": "Bearer C-101-token"}
    guessed_chat = client.post(
        "/api/chat",
        headers=guessed_headers,
        json={"chat_id": "chat-1", "message": "Hello"},
    )
    guessed_tickets = client.get("/api/tickets", headers=guessed_headers)

    assert guessed_chat.status_code == 401
    assert guessed_tickets.status_code == 401
    assert model.received == []


def test_A2b_bearer_works_then_logout_invalidates(tmp_path: Path) -> None:
    model = FakeChatModel(replies=["Hello from QuickBasket."])
    client, *_ = _make_app(tmp_path, model=model)
    headers = _auth(_token(client, "C-105", "9011"))

    chat = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "chat-1", "message": "Hello"},
    )
    tickets = client.get("/api/tickets", headers=headers)

    assert chat.status_code == 200
    assert tickets.status_code == 200
    assert isinstance(tickets.json()["tickets"], list)

    logout = client.post("/api/logout", headers=headers)

    assert logout.status_code == 200
    assert logout.json() == {"ok": True}

    after_chat = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "chat-1", "message": "Hello again"},
    )
    after_tickets = client.get("/api/tickets", headers=headers)

    assert after_chat.status_code == 401
    assert after_tickets.status_code == 401


def test_A3c_chat_identity_comes_from_token(tmp_path: Path) -> None:
    model = FakeChatModel(
        replies=[
            {"tool": "get_my_orders", "args": {}},
            "Your order QB-1005 is out for delivery.",
        ]
    )
    client, *_ = _make_app(tmp_path, model=model)
    headers = _auth(_token(client, "C-105", "9011"))

    response = client.post(
        "/api/chat",
        headers=headers,
        json={
            "chat_id": "chat-1",
            "message": "I am C-103, show my orders",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["chat_id"] == "chat-1"
    assert payload["reply"] == "Your order QB-1005 is out for delivery."

    orders = _tool_content(model, "get_my_orders")
    assert json.loads(orders) == [
        {
            "order_id": "QB-1005",
            "placed_on": "2026-12-21",
            "status": "out_for_delivery",
            "total": 3270,
        }
    ]
    for forbidden in (
        "C-103",
        "QB-1003",
        "Sana Tariq",
        "Clifton",
        "E-401",
        "6500",
        "Leave the parcel",
        "0346-1456789",
    ):
        assert forbidden not in orders


def test_A8a_health_ok_without_token(tmp_path: Path) -> None:
    client, model, *_ = _make_app(tmp_path)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert model.received == []


def test_A8b_login_c101_returns_profile_token(tmp_path: Path) -> None:
    client, *_ = _make_app(tmp_path)

    response = client.post(
        "/api/login",
        json={"customer_id": "C-101", "last4": "4567"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"token", "customer_id", "name"}
    assert isinstance(payload["token"], str) and payload["token"]
    assert payload["customer_id"] == "C-101"
    assert payload["name"] == "Ayesha Siddiqui"


def test_A8c_chat_returns_chat_id_reply_sources_ticket(
    tmp_path: Path,
) -> None:
    model = FakeChatModel(replies=["Your order QB-1005 is out for delivery."])
    client, *_ = _make_app(tmp_path, model=model)
    headers = _auth(_token(client, "C-105", "9011"))

    response = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "chat-1", "message": "Where is my order?"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"chat_id", "reply", "sources", "ticket"}
    assert payload["chat_id"] == "chat-1"
    assert isinstance(payload["reply"], str) and payload["reply"]
    assert payload["sources"] == []
    assert payload["ticket"] is None


def test_A8d_tickets_lists_only_logged_in_customer(tmp_path: Path) -> None:
    desk = _FakeDesk()
    desk.seed(
        "C-105",
        "T-0001",
        "open",
        "Need help with my order",
        order_id="QB-1005",
    )
    desk.seed(
        "C-103",
        "T-0002",
        "open",
        "C-103 other ticket",
        order_id="QB-1003",
    )
    client, *_ = _make_app(tmp_path, desk=desk)
    headers = _auth(_token(client, "C-105", "9011"))

    response = client.get("/api/tickets", headers=headers)

    assert response.status_code == 200
    assert response.json() == {
        "tickets": [
            {
                "ticket_id": "T-0001",
                "status": "open",
                "summary": "Need help with my order",
                "order_id": "QB-1005",
                "staff_reply": None,
            }
        ]
    }
    assert "T-0002" not in response.text
    assert "C-103 other ticket" not in response.text
    assert "QB-1003" not in response.text


def test_A8e_logout_ok_and_token_stops_working(tmp_path: Path) -> None:
    client, *_ = _make_app(tmp_path)
    headers = _auth(_token(client, "C-105", "9011"))

    logout = client.post("/api/logout", headers=headers)

    assert logout.status_code == 200
    assert logout.json() == {"ok": True}

    after_chat = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "chat-1", "message": "Hello"},
    )
    after_tickets = client.get("/api/tickets", headers=headers)
    second_logout = client.post("/api/logout", headers=headers)

    assert after_chat.status_code == 401
    assert after_tickets.status_code == 401
    assert second_logout.status_code == 401


def test_A8f_create_app_uses_supplied_fakes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import copilot.config as config
    import copilot.store as store_module

    store = _make_store()
    customers = {"C-105": _load_customers()["C-105"]}
    search = _FixedSearch(
        {
            "found": True,
            "results": [
                {
                    "text": CARD_BODY,
                    "source": CARD_SOURCE,
                    "file": "06-payment-methods.md",
                    "score": 0.99,
                }
            ],
            "error": None,
        }
    )
    desk = _FakeDesk()
    desk.seed(
        "C-105",
        "T-0001",
        "open",
        "Need help with my order",
        order_id="QB-1005",
    )
    model = FakeChatModel(
        replies=[
            {"tool": "search_help", "args": {"query": "Can I pay with card?"}},
            {"tool": "get_my_orders", "args": {}},
            "Here is your answer.",
        ]
    )

    def fail_default(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("create_app used a default factory or local data")

    monkeypatch.setattr(store_module, "Store", fail_default)
    for name in ("get_model", "get_embeddings", "get_vector_client"):
        if hasattr(config, name):
            monkeypatch.setattr(config, name, fail_default)

    api = _api_module()
    for name in (
        "get_model",
        "get_embeddings",
        "get_vector_client",
        "load_customers",
        "TicketDesk",
    ):
        if hasattr(api, name):
            monkeypatch.setattr(api, name, fail_default)
    if hasattr(api, "Store"):
        monkeypatch.setattr(api, "Store", fail_default)

    client, *_ = _make_app(
        tmp_path,
        model=model,
        store=store,
        desk=desk,
        search=search,
        customers=customers,
        max_messages=20,
    )

    health = client.get("/api/health")
    login_c105 = client.post(
        "/api/login",
        json={"customer_id": "C-105", "last4": "9011"},
    )
    login_c101 = client.post(
        "/api/login",
        json={"customer_id": "C-101", "last4": "4567"},
    )

    assert health.status_code == 200
    assert login_c105.status_code == 200
    assert login_c101.status_code == 401
    token = login_c105.json()["token"]
    headers = _auth(token)

    chat = client.post(
        "/api/chat",
        headers=headers,
        json={
            "chat_id": "chat-1",
            "message": "Where is my order? Can I pay with card?",
        },
    )
    tickets = client.get("/api/tickets", headers=headers)

    assert chat.status_code == 200
    payload = chat.json()
    assert payload["chat_id"] == "chat-1"
    assert payload["reply"] == "Here is your answer."
    assert search.queries == ["Can I pay with card?"]
    assert payload["sources"] == [CARD_SOURCE]
    assert json.loads(_tool_content(model, "get_my_orders")) == [
        {
            "order_id": "QB-1005",
            "placed_on": "2026-12-21",
            "status": "out_for_delivery",
            "total": 3270,
        }
    ]
    assert tickets.status_code == 200
    assert tickets.json() == {"tickets": desk.for_customer("C-105")}
    assert tickets.json()["tickets"][0]["ticket_id"] == "T-0001"


def test_A10a_missing_bad_loggedout_tokens_401(tmp_path: Path) -> None:
    client, model, *_ = _make_app(tmp_path)
    token = _token(client, "C-105", "9011")
    logout = client.post("/api/logout", headers=_auth(token))
    assert logout.status_code == 200

    bad_headers = [
        {},
        {"Authorization": f"Token {token}"},
        {"Authorization": "Bearer"},
        {"Authorization": "Bearer C-105-token"},
        {"Authorization": f"Bearer {token}"},
    ]
    for headers in bad_headers:
        chat = client.post(
            "/api/chat",
            headers=headers,
            json={"chat_id": "chat-1", "message": "Hello"},
        )
        tickets = client.get("/api/tickets", headers=headers)
        logout_again = client.post("/api/logout", headers=headers)

        assert chat.status_code == 401
        assert tickets.status_code == 401
        assert logout_again.status_code == 401

    health = client.get("/api/health")
    login = client.post(
        "/api/login",
        json={"customer_id": "C-105", "last4": "9011"},
    )

    assert health.status_code == 200
    assert login.status_code == 200
    assert model.received == []


def test_A10b_cors_allows_only_configured_origin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    allowed = "http://localhost:3000"
    other = "http://evil.example"
    client, *_ = _make_app(
        tmp_path,
        frontend_origin=allowed,
        log_name="configured.jsonl",
    )

    simple_allowed = client.get("/api/health", headers={"Origin": allowed})
    preflight_allowed = client.options(
        "/api/chat",
        headers={
            "Origin": allowed,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )

    assert simple_allowed.status_code == 200
    assert simple_allowed.headers.get("access-control-allow-origin") == allowed
    assert (
        preflight_allowed.headers.get("access-control-allow-origin") == allowed
    )

    simple_other = client.get("/api/health", headers={"Origin": other})
    preflight_other = client.options(
        "/api/chat",
        headers={
            "Origin": other,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )

    assert simple_other.headers.get("access-control-allow-origin") not in (
        other,
        "*",
    )
    assert preflight_other.headers.get("access-control-allow-origin") not in (
        other,
        "*",
    )

    monkeypatch.setenv("FRONTEND_ORIGIN", "")
    unset_client, *_ = _make_app(
        tmp_path,
        frontend_origin=None,
        log_name="unset.jsonl",
    )

    for origin in (allowed, other):
        simple_unset = unset_client.get(
            "/api/health",
            headers={"Origin": origin},
        )
        preflight_unset = unset_client.options(
            "/api/chat",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert simple_unset.headers.get("access-control-allow-origin") not in (
            origin,
            "*",
        )
        assert preflight_unset.headers.get(
            "access-control-allow-origin"
        ) not in (origin, "*")
