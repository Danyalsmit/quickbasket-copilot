"""Settings and model setup for the QuickBasket Support Copilot.

Reads settings from the environment (loaded from `.env` by python-dotenv).
This is the only module that creates a chat model.
"""

import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from pinecone import Pinecone

DEFAULT_STORE_TODAY = "2026-12-21"
DEFAULT_DB_PATH = "db/quickbasket.db"
DEFAULT_REQUESTS_PER_MINUTE = 6.0
DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
DEFAULT_EMBEDDING_DIM = 768


def _read_setting(name: str, default: str | None = None) -> str:
    """Return a setting from the environment, or a default when given.

    Stops with a clear message when the setting is missing and has no default.
    """
    value = (os.getenv(name) or "").strip()
    if value:
        return value
    if default is not None:
        return default
    raise SystemExit(
        f"Missing setting {name}. Copy .env.example to .env and set {name} there."
    )


def store_today() -> str:
    """Return the store's 'today' date as text, like '2026-12-21'."""
    load_dotenv()
    return _read_setting("STORE_TODAY", DEFAULT_STORE_TODAY)


def db_path() -> str:
    """Return the SQLite database file path from the DB_PATH setting.

    Defaults to `db/quickbasket.db` when DB_PATH is empty or missing.
    """
    load_dotenv()
    configured = _read_setting("DB_PATH", DEFAULT_DB_PATH)
    if os.getenv("VERCEL"):
        path = Path(configured)
        if path.is_absolute() and path.parts[:2] == ("/", "tmp"):
            return str(path)
        return "/tmp/quickbasket.db"
    return configured


def get_model() -> BaseChatModel:
    """Build the chat model named in MODEL, with retries and a rate limiter.

    MODEL looks like `google_genai:gemini-3.1-flash-lite`. The temperature is
    left at the model default (do not set it). Stops with a clear message if
    GOOGLE_API_KEY or MODEL is missing.
    """
    load_dotenv()

    api_key = _read_setting("GOOGLE_API_KEY")
    model_name = _read_setting("MODEL")
    if ":" not in model_name:
        raise SystemExit(
            "MODEL must look like google_genai:<model-name> "
            "(for example google_genai:gemini-3.1-flash-lite)."
        )

    raw_rpm = _read_setting(
        "REQUESTS_PER_MINUTE", str(DEFAULT_REQUESTS_PER_MINUTE)
    )
    try:
        requests_per_minute = float(raw_rpm)
    except ValueError:
        raise SystemExit(
            f"REQUESTS_PER_MINUTE must be a number, got {raw_rpm!r}."
        ) from None
    if requests_per_minute <= 0:
        raise SystemExit(
            f"REQUESTS_PER_MINUTE must be greater than 0, got {raw_rpm!r}."
        )

    rate_limiter = InMemoryRateLimiter(
        requests_per_second=requests_per_minute / 60.0,
        check_every_n_seconds=0.1,
        max_bucket_size=1,
    )

    return init_chat_model(
        model_name,
        google_api_key=api_key,
        max_retries=3,
        rate_limiter=rate_limiter,
        request_timeout=60.0,
    )


def _embedding_dim() -> int:
    """Return EMBEDDING_DIM from the settings as a positive integer."""
    raw_dim = _read_setting("EMBEDDING_DIM", str(DEFAULT_EMBEDDING_DIM))
    try:
        dim = int(raw_dim)
    except ValueError:
        raise SystemExit(
            f"EMBEDDING_DIM must be a whole number, got {raw_dim!r}."
        ) from None
    if dim <= 0:
        raise SystemExit(
            f"EMBEDDING_DIM must be greater than 0, got {raw_dim!r}."
        )
    return dim


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    """Build the embedding model named in EMBEDDING_MODEL.

    Uses EMBEDDING_DIM as the output size (defaults follow the Phase 2
    settings table). Does not set task_type: LangChain already marks
    documents and questions correctly. Stops with a clear message if
    GOOGLE_API_KEY is missing or EMBEDDING_DIM is invalid.
    """
    load_dotenv()
    api_key = _read_setting("GOOGLE_API_KEY")
    model_name = _read_setting("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)
    dim = _embedding_dim()
    return GoogleGenerativeAIEmbeddings(
        model=model_name,
        api_key=api_key,
        output_dimensionality=dim,
    )


def get_vector_client() -> Pinecone:
    """Build the Pinecone client using PINECONE_API_KEY.

    Stops with a clear message if PINECONE_API_KEY is missing.
    """
    load_dotenv()
    api_key = _read_setting("PINECONE_API_KEY")
    return Pinecone(api_key=api_key)


def _check_pinecone_index(
    client: Any, index_name: str, expected_dim: int
) -> None:
    """Check that the Pinecone index exists and has the expected dimension."""
    if not client.has_index(index_name):
        raise SystemExit(
            f"Pinecone index {index_name!r} does not exist. "
            "Create it with the EMBEDDING_DIM dimension first."
        )
    desc = client.describe_index(index_name)
    if hasattr(desc, "to_dict"):
        desc = desc.to_dict()
    actual_dim = desc.get("dimension") if isinstance(desc, dict) else getattr(desc, "dimension", None)
    if actual_dim is None or int(actual_dim) != expected_dim:
        raise SystemExit(
            f"Pinecone index {index_name!r} dimension {actual_dim} "
            f"does not match EMBEDDING_DIM {expected_dim}."
        )


def _run_rag_check() -> None:
    """Check the embedding model and the Pinecone index."""
    load_dotenv()
    expected_dim = _embedding_dim()
    embeddings = get_embeddings()
    vector = embeddings.embed_query("QuickBasket delivery areas")
    print(len(vector))
    if len(vector) != expected_dim:
        raise SystemExit(
            f"Embedding length {len(vector)} does not match "
            f"EMBEDDING_DIM {expected_dim}."
        )
    client = get_vector_client()
    index_name = _read_setting("PINECONE_INDEX_NAME")
    _check_pinecone_index(client, index_name, expected_dim)
    print("Pinecone OK")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "rag":
        _run_rag_check()
    else:
        model = get_model()
        reply = model.invoke(
            "Say hello to the QuickBasket support team in one short sentence."
        )
        print(reply.text)
