"""Settings and model setup for the QuickBasket Support Copilot.

Reads settings from the environment (loaded from `.env` by python-dotenv).
This is the only module that creates a chat model.
"""

import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter

DEFAULT_STORE_TODAY = "2026-12-21"
DEFAULT_REQUESTS_PER_MINUTE = 6.0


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
    )


if __name__ == "__main__":
    model = get_model()
    reply = model.invoke("Say hello to the QuickBasket support team in one short sentence.")
    print(reply.text)
