"""FastAPI backend for the QuickBasket customer assistant."""

import os
import secrets
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from copilot.config import (
    _read_setting,
    get_embeddings,
    get_model,
    get_vector_client,
)
from copilot.customer_agent import (
    build_customer_agent,
    chat_once,
    check_login,
    load_customers,
)
from copilot.knowledge import HelpSearch
from copilot.logs import log_event
from copilot.store import Store
from copilot.tickets import TicketDesk

_LOGIN_ERROR = "Wrong customer ID or digits."
_AUTH_ERROR = "Not authenticated."


class _LoginRequest(BaseModel):
    """Login body; fields are checked through check_login so errors stay equal."""

    customer_id: Any = ""
    last4: Any = ""


class _ChatRequest(BaseModel):
    """Chat message body."""

    chat_id: str
    message: str


def _new_token(sessions: dict[str, str]) -> str:
    """Return a fresh random URL-safe bearer token that is not in use."""
    token = secrets.token_urlsafe(32)
    while token in sessions:
        token = secrets.token_urlsafe(32)
    return token


def _require_session(
    credentials: HTTPAuthorizationCredentials | None,
    sessions: dict[str, str],
) -> tuple[str, str]:
    """Return the token customer ID and token, or raise HTTP 401."""
    if credentials is None:
        raise HTTPException(status_code=401, detail=_AUTH_ERROR)
    if credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail=_AUTH_ERROR)
    token = credentials.credentials.strip()
    if not token:
        raise HTTPException(status_code=401, detail=_AUTH_ERROR)
    customer_id = sessions.get(token)
    if customer_id is None:
        raise HTTPException(status_code=401, detail=_AUTH_ERROR)
    return customer_id, token


def _default_search() -> HelpSearch:
    """Build the Pinecone help search from config settings."""
    collection = _read_setting("PINECONE_INDEX_NAME", "quickbasket_help")
    raw_min_score = _read_setting("MIN_SCORE", "0.6")
    try:
        min_score = float(raw_min_score)
    except ValueError:
        min_score = 0.6
    return HelpSearch(
        get_vector_client(),
        get_embeddings(),
        collection=collection,
        min_score=min_score,
    )


def create_app(
    model: Any = None,
    store: Any = None,
    desk: Any = None,
    search: Any = None,
    customers: dict[str, dict[str, Any]] | None = None,
    log_path: str = "logs/copilot.jsonl",
    frontend_origin: str | None = None,
    max_messages: int | None = None,
) -> FastAPI:
    """Build the QuickBasket customer backend from supplied or configured parts.

    Any supplied part replaces the default factory or setting. The app keeps
    one customer agent/checkpointer and one in-memory bearer-token map for its
    lifetime. ``max_messages`` is accepted for the endpoint contract without
    enforcing Feature 8 rate limits.
    """
    actual_model = model if model is not None else get_model()
    actual_store = store if store is not None else Store()
    actual_desk = desk if desk is not None else TicketDesk(":memory:")
    actual_customers = (
        customers if customers is not None else load_customers()
    )
    actual_search = search if search is not None else _default_search()

    origin = frontend_origin
    if origin is None:
        origin = os.getenv("FRONTEND_ORIGIN", "")
    origin = origin.strip() if isinstance(origin, str) else ""

    agent = build_customer_agent(
        actual_model,
        actual_store,
        actual_desk,
        actual_search,
        actual_customers,
        log_path=log_path,
    )
    sessions: dict[str, str] = {}
    bearer_scheme = HTTPBearer(auto_error=False)

    app = FastAPI(title="QuickBasket Customer Assistant")
    app.state.max_messages = max_messages
    if origin:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[origin],
            allow_credentials=True,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """Return a simple health check without needing a token."""
        return {"status": "ok"}

    @app.post("/api/login")
    def login(body: _LoginRequest) -> dict[str, str]:
        """Check customer ID and last 4 digits, then issue a random token."""
        customer_id = body.customer_id
        if not check_login(
            actual_customers,
            customer_id,
            body.last4,
        ):
            attempted_id = (
                customer_id
                if isinstance(customer_id, str)
                else str(customer_id or "")
            )
            log_event(
                log_path,
                "login",
                level="WARNING",
                customer_id=attempted_id,
                ok=False,
            )
            raise HTTPException(status_code=401, detail=_LOGIN_ERROR)
        customer = actual_customers[customer_id]
        name = customer.get("name", "")
        token = _new_token(sessions)
        sessions[token] = customer_id
        log_event(
            log_path,
            "login",
            level="INFO",
            customer_id=customer_id,
            ok=True,
        )
        return {
            "token": token,
            "customer_id": customer_id,
            "name": name if isinstance(name, str) else str(name),
        }

    @app.post("/api/logout")
    def logout(
        credentials: HTTPAuthorizationCredentials | None = Depends(
            bearer_scheme
        ),
    ) -> dict[str, bool]:
        """Invalidate the bearer token used for this request."""
        _, token = _require_session(credentials, sessions)
        sessions.pop(token, None)
        return {"ok": True}

    @app.post("/api/chat")
    def chat(
        body: _ChatRequest,
        credentials: HTTPAuthorizationCredentials | None = Depends(
            bearer_scheme
        ),
    ) -> dict[str, Any]:
        """Run one customer message with the customer ID taken from the token."""
        customer_id, _ = _require_session(credentials, sessions)
        result = chat_once(
            agent,
            customer_id,
            body.chat_id,
            body.message,
        )
        return {
            "chat_id": body.chat_id,
            "reply": result["reply"],
            "sources": result["sources"],
            "ticket": result["ticket"],
        }

    @app.get("/api/tickets")
    def tickets(
        credentials: HTTPAuthorizationCredentials | None = Depends(
            bearer_scheme
        ),
    ) -> dict[str, Any]:
        """List only the logged-in customer's own tickets."""
        customer_id, _ = _require_session(credentials, sessions)
        return {"tickets": actual_desk.for_customer(customer_id)}

    return app
