"""Fake chat model for tests. It never uses the network.

Script one reply per call with `FakeChatModel(replies=[...])`. Each scripted
reply is one of:

- a `str`: plain text reply
- an `AIMessage`: used as it is
- `{"tool": "get_order", "args": {"order_id": "QB-1001"}}`: a tool call
- an object or dict for `with_structured_output(schema)`

For deterministic triage tests, `structured_replies=[...]` is an optional
separate queue used only by `with_structured_output(schema)`; a queued
exception is raised. When the queue is empty, structured calls consume
`replies` exactly as before.

Every list of messages the model receives is recorded in `received`.
"""

from copy import deepcopy
from types import SimpleNamespace
from typing import Any, Sequence

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field


class _StructuredFakeRunnable:
    """Returns the next scripted object, validated into the given schema."""

    def __init__(self, model: "FakeChatModel", schema: Any) -> None:
        self._model = model
        self._schema = schema

    def invoke(self, input: Any, config: Any = None, **kwargs: Any) -> Any:
        self._model._record(input)
        reply = self._model._next_structured_reply()
        if isinstance(reply, BaseException):
            raise reply
        if isinstance(reply, BaseMessage):
            reply = reply.content
        if isinstance(reply, self._schema):
            return reply
        return self._schema.model_validate(reply)

    async def ainvoke(self, input: Any, config: Any = None, **kwargs: Any) -> Any:
        return self.invoke(input, config=config, **kwargs)


class FakeChatModel(BaseChatModel):
    """A small scripted chat model that works with `create_agent`."""

    replies: list[Any] = Field(default_factory=list)
    structured_replies: list[Any] = Field(default_factory=list)
    received: list[list[BaseMessage]] = Field(default_factory=list)
    bound_tool_names: list[str] = Field(default_factory=list)
    default_reply: str | None = None

    @property
    def _llm_type(self) -> str:
        return "quickbasket-fake"

    def _record(self, input: Any) -> list[BaseMessage]:
        if isinstance(input, BaseMessage):
            messages = [input]
        elif isinstance(input, str):
            messages = [AIMessage(content=input)]
        elif isinstance(input, dict) and "messages" in input:
            messages = list(input["messages"])
        else:
            messages = list(input)
        self.received.append(messages)
        return messages

    def _next_reply(self) -> Any:
        if not self.replies:
            if self.default_reply is not None:
                return self.default_reply
            raise RuntimeError("FakeChatModel has no scripted replies left.")
        return self.replies.pop(0)

    def _next_structured_reply(self) -> Any:
        if not self.structured_replies:
            return self._next_reply()
        return self.structured_replies.pop(0)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.received.append(list(messages))
        reply = self._next_reply()
        if isinstance(reply, AIMessage):
            message = reply
        elif isinstance(reply, dict) and "tool" in reply:
            message = AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": reply["tool"],
                        "args": dict(reply.get("args") or {}),
                        "id": reply.get("id", "call_1"),
                        "type": "tool_call",
                    }
                ],
            )
        elif isinstance(reply, str):
            message = AIMessage(content=reply)
        else:
            message = AIMessage(content=str(reply))
        return ChatResult(generations=[ChatGeneration(message=message)])

    def bind_tools(
        self,
        tools: Sequence[Any],
        **kwargs: Any,
    ) -> "FakeChatModel":
        names: list[str] = []
        for tool in tools:
            if isinstance(tool, dict):
                names.append(str(tool.get("name", "")))
            else:
                names.append(str(getattr(tool, "name", "")))
        self.bound_tool_names = names
        return self

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Any:
        return _StructuredFakeRunnable(self, schema)


def fake_embeddings() -> DeterministicFakeEmbedding:
    """Return LangChain's offline 64-number fake embedding model.

    The same text always gets the same numbers, and different texts get
    different numbers.
    """
    return DeterministicFakeEmbedding(size=64)


def _cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    """Return cosine similarity between two numeric vectors."""
    dot = sum(float(a) * float(b) for a, b in zip(left, right))
    left_norm = sum(float(a) * float(a) for a in left) ** 0.5
    right_norm = sum(float(b) * float(b) for b in right) ** 0.5
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return float(dot / (left_norm * right_norm))


class _FakePineconeIndex:
    """In-memory Pinecone index stand-in compatible with PineconeVectorStore."""

    def __init__(
        self,
        name: str,
        dimension: int,
        metric: str,
        events: list[tuple[Any, ...]],
    ) -> None:
        self.name = name
        self.dimension = dimension
        self.metric = metric
        self.events = events
        self.config = SimpleNamespace(
            host=f"fake-{name}.pinecone.local",
            api_key="test-key-not-real",
        )
        self.vectors: dict[str, dict[str, Any]] = {}
        self.query_error: BaseException | None = None
        self.upsert_error: BaseException | None = None
        self.fixed_matches: list[dict[str, Any]] | None = None
        self.delay_stats_polls = 0
        self._stats_polls = 0

    def upsert(
        self,
        vectors: Sequence[tuple[str, Sequence[float], dict[str, Any]]],
        namespace: str | None = None,
        async_req: bool = False,
        **kwargs: Any,
    ) -> Any:
        """Store one batch of vectors and return Pinecone-like upsert output."""
        if self.upsert_error is not None:
            raise self.upsert_error
        stored = 0
        for vector_id, values, metadata in vectors:
            numeric_values = [float(value) for value in values]
            if len(numeric_values) != self.dimension:
                raise ValueError(
                    f"Vector dimension {len(numeric_values)} does not match "
                    f"index dimension {self.dimension}."
                )
            self.vectors[str(vector_id)] = {
                "values": numeric_values,
                "metadata": deepcopy(dict(metadata)),
            }
            stored += 1
        self.events.append(("upsert", self.name, stored))
        result = {"upserted_count": stored}
        if async_req:
            return SimpleNamespace(get=lambda *args, **kwargs: result)
        return result

    def query(
        self,
        vector: Sequence[float],
        top_k: int = 4,
        include_metadata: bool = True,
        namespace: str | None = None,
        filter: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Return Pinecone-shaped best matches sorted by descending score."""
        if self.query_error is not None:
            raise self.query_error
        if len(vector) != self.dimension:
            raise ValueError(
                f"Query dimension {len(vector)} does not match "
                f"index dimension {self.dimension}."
            )
        if self.fixed_matches is not None:
            matches = deepcopy(self.fixed_matches)
        else:
            matches = []
            for vector_id, entry in self.vectors.items():
                metadata = deepcopy(entry["metadata"]) if include_metadata else {}
                matches.append(
                    {
                        "id": vector_id,
                        "score": _cosine_similarity(vector, entry["values"]),
                        "metadata": metadata,
                    }
                )
        matches.sort(key=lambda match: float(match["score"]), reverse=True)
        return {"matches": matches[: int(top_k)]}

    def describe_index_stats(self) -> dict[str, Any]:
        """Report vector count; optional delay simulates Pinecone readiness lag."""
        self._stats_polls += 1
        if self._stats_polls <= self.delay_stats_polls:
            return {"total_vector_count": 0}
        return {"total_vector_count": len(self.vectors)}


class _FakePineconeClient:
    """Minimal offline Pinecone client used by memory_qdrant()."""

    def __init__(self) -> None:
        self.events: list[tuple[Any, ...]] = []
        self._indexes: dict[str, _FakePineconeIndex] = {}
        self._dimensions: dict[str, int] = {}
        self._metrics: dict[str, str] = {}
        self._specs: dict[str, Any] = {}
        self.has_index_error: BaseException | None = None
        self.create_index_error: BaseException | None = None
        self.delete_index_error: BaseException | None = None

    def has_index(self, index_name: str) -> bool:
        """Return whether the named fake index exists."""
        if self.has_index_error is not None:
            raise self.has_index_error
        return index_name in self._indexes

    def create_index(
        self,
        name: str,
        dimension: int,
        metric: str = "cosine",
        spec: Any = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Create a fresh empty fake index and record the call."""
        if self.create_index_error is not None:
            raise self.create_index_error
        numeric_dimension = int(dimension)
        index = _FakePineconeIndex(
            name=name,
            dimension=numeric_dimension,
            metric=str(metric),
            events=self.events,
        )
        self._indexes[name] = index
        self._dimensions[name] = numeric_dimension
        self._metrics[name] = str(metric)
        self._specs[name] = spec
        self.events.append(("create", name, numeric_dimension, str(metric)))
        return {"name": name, "dimension": numeric_dimension, "metric": metric}

    def delete_index(self, name: str, timeout: int | None = None) -> None:
        """Delete the named fake index if present and record the call."""
        if self.delete_index_error is not None:
            raise self.delete_index_error
        self._indexes.pop(name, None)
        self._dimensions.pop(name, None)
        self._metrics.pop(name, None)
        self._specs.pop(name, None)
        self.events.append(("delete", name))

    def Index(self, name: str = "", host: str = "", **kwargs: Any) -> _FakePineconeIndex:
        """Return the named fake index or raise when it is missing."""
        if name not in self._indexes:
            raise RuntimeError(f"Pinecone index {name!r} does not exist.")
        return self._indexes[name]

    def describe_index(self, index_name: str) -> dict[str, Any]:
        """Return basic metadata for the named fake index."""
        if index_name not in self._indexes:
            raise RuntimeError(f"Pinecone index {index_name!r} does not exist.")
        return {
            "name": index_name,
            "dimension": self._dimensions[index_name],
            "metric": self._metrics[index_name],
            "host": self._indexes[index_name].config.host,
        }


# Name kept from TECH-REQUIREMENTS-PHASE-2.md (P4); with Pinecone this is the single offline fake client.
def memory_qdrant() -> _FakePineconeClient:
    """Return the single offline fake Pinecone client for tests."""
    return _FakePineconeClient()
