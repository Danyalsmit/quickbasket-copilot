"""Fake chat model for tests. It never uses the network.

Script one reply per call with `FakeChatModel(replies=[...])`. Each scripted
reply is one of:

- a `str`: plain text reply
- an `AIMessage`: used as it is
- `{"tool": "get_order", "args": {"order_id": "QB-1001"}}`: a tool call
- an object or dict for `with_structured_output(schema)`

Every list of messages the model receives is recorded in `received`.
"""

from typing import Any, Sequence

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import DeterministicFakeEmbedding, Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.vectorstores import InMemoryVectorStore
from pydantic import Field


class _StructuredFakeRunnable:
    """Returns the next scripted object, validated into the given schema."""

    def __init__(self, model: "FakeChatModel", schema: Any) -> None:
        self._model = model
        self._schema = schema

    def invoke(self, input: Any, config: Any = None, **kwargs: Any) -> Any:
        self._model._record(input)
        reply = self._model._next_reply()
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


def memory_vectorstore(
    embeddings: Embeddings | None = None,
) -> InMemoryVectorStore:
    """Return an offline in-memory LangChain vector store for tests.

    Uses `fake_embeddings()` when no embedding model is given.
    """
    return InMemoryVectorStore(embedding=embeddings or fake_embeddings())
