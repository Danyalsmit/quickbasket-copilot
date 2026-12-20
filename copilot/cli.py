"""Terminal chat for the QuickBasket Support Copilot."""

import argparse
import json
import uuid
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

from copilot.agent import build_agent
from copilot.config import get_model
from copilot.logs import log_event
from copilot.store import Store


def _message_text(message: BaseMessage) -> str:
    """Return the plain text of a model message."""
    text = getattr(message, "text", None)
    if isinstance(text, str):
        return text
    return str(message.content)


def _run_chat_turn(agent: Any, text: str, thread_id: str) -> str:
    """Run one chat turn, show tool steps as they finish, and return the reply."""
    pending_calls: dict[str, tuple[str, dict[str, Any]]] = {}
    reply = ""
    updates = agent.stream(
        {"messages": [HumanMessage(content=text)]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    )
    for update in updates:
        if not isinstance(update, dict):
            continue
        for node_update in update.values():
            if not isinstance(node_update, dict):
                continue
            for message in node_update.get("messages") or []:
                if isinstance(message, AIMessage):
                    for call in message.tool_calls:
                        call_id = str(call.get("id", ""))
                        raw_args = call.get("args")
                        args = dict(raw_args) if isinstance(raw_args, dict) else {}
                        pending_calls[call_id] = (str(call.get("name", "")), args)
                    message_text = _message_text(message)
                    if message_text or not message.tool_calls:
                        reply = message_text
                elif isinstance(message, ToolMessage):
                    call_id = str(message.tool_call_id or "")
                    name, args = pending_calls.get(
                        call_id,
                        (str(message.name or ""), {}),
                    )
                    ok = getattr(message, "status", None) != "error"
                    status = "ok" if ok else "error"
                    print(
                        f"[tool] {name}({json.dumps(args, ensure_ascii=False)}) "
                        f"{status}"
                    )
    return reply


def _chat_loop(
    model: Any,
    store: Store,
    log_path: str | Path = "logs/copilot.jsonl",
) -> None:
    """Run the terminal chat with a passed model, store and log path."""
    agent = build_agent(model, store, log_path=log_path)
    thread_id = uuid.uuid4().hex

    while True:
        try:
            raw_text = input("you> ")
        except EOFError:
            break
        text = raw_text.strip()
        if not text:
            continue
        command = text.lower()
        if command == "exit":
            break
        if command == "new":
            thread_id = uuid.uuid4().hex
            print("(new chat)")
            continue

        log_event(log_path, "message_in", thread_id=thread_id, text=raw_text)
        reply = _run_chat_turn(agent, raw_text, thread_id)
        print(f"copilot> {reply}")
        log_event(log_path, "message_out", thread_id=thread_id, text=reply)


def main(argv: list[str] | None = None) -> None:
    """Run the QuickBasket command line interface."""
    parser = argparse.ArgumentParser(prog="python -m copilot.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("chat", help="Start the support chat.")
    args = parser.parse_args(argv)

    if args.command == "chat":
        model = get_model()
        store = Store()
        _chat_loop(model, store)


if __name__ == "__main__":
    main()
