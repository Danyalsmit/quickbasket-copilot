"""Terminal chat for the QuickBasket Support Copilot."""

import argparse
import json
import time
import uuid
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from copilot.agent import build_agent
from copilot.config import (
    _read_setting,
    db_path,
    get_embeddings,
    get_model,
    get_vector_client,
)
from copilot.knowledge import build_index
from copilot.logs import summarize_logs
from copilot.safety import visible_text
from copilot.store import Store
from copilot.tickets import (
    TicketDesk,
    approve_refund_ticket,
    reject_refund_ticket,
)


def _consume_updates(
    updates: Any,
    pending_calls: dict[str, tuple[str, dict[str, Any]]],
    reply: str,
) -> str:
    """Print tool steps from stream updates and return the latest reply text."""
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
                    message_text = visible_text(message.content)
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


def _known_refund_amount(
    store: Store | None,
    args: dict[str, Any],
) -> int | None:
    """Return the refund amount from the store rules when it is known."""
    if store is None:
        return None
    order_id = args.get("order_id")
    sku = args.get("sku")
    reason = args.get("reason")
    if not all(isinstance(value, str) for value in (order_id, sku, reason)):
        return None
    result = store.check_refund(order_id, sku, reason)
    if not isinstance(result, dict) or not result.get("eligible"):
        return None
    amount = result.get("amount")
    if isinstance(amount, int) and amount > 0:
        return amount
    return None


def _ask_approval(
    value: Any,
    store: Store | None,
) -> tuple[str, str]:
    """Show one pending refund and collect a valid decision and staff reason."""
    details = value if isinstance(value, dict) else {}
    raw_args = details.get("args")
    args = raw_args if isinstance(raw_args, dict) else {}
    order_id = str(args.get("order_id", ""))
    sku = str(args.get("sku", ""))
    reason = str(args.get("reason", ""))
    print("Refund approval needed")
    print(f"Order ID: {order_id}")
    print(f"SKU: {sku}")
    print(f"Reason: {reason}")
    amount = _known_refund_amount(store, args)
    if amount is not None:
        print(f"Amount: {amount}")

    while True:
        raw_decision = input("approve or reject> ")
        decision = raw_decision.strip().lower()
        if decision not in ("approve", "reject"):
            print("Please type approve or reject.")
            continue
        raw_reason = input("Reason: ")
        staff_reason = raw_reason.strip()
        if not staff_reason:
            print("A reason is required.")
            continue
        return decision, staff_reason


def _resume_payload(decision: str, reason: str) -> dict[str, Any]:
    """Build the per-call HITL decision payload for one staff answer."""
    if decision == "approve":
        return {"type": "approve", "reason": reason}
    return {"type": "reject", "message": reason, "reason": reason}


def _run_chat_turn(
    agent: Any,
    text: str,
    thread_id: str,
    store: Store | None = None,
) -> str:
    """Run one chat turn, handle approval pauses, and return the final reply."""
    pending_calls: dict[str, tuple[str, dict[str, Any]]] = {}
    reply = ""
    config: dict[str, Any] = {"configurable": {"thread_id": thread_id}}
    updates = agent.stream(
        {"messages": [HumanMessage(content=text)]},
        config=config,
        stream_mode="updates",
    )
    reply = _consume_updates(updates, pending_calls, reply)

    while True:
        state = agent.get_state(config)
        pending = list(getattr(state, "interrupts", ()) or ())
        if not pending:
            return reply
        interrupt = pending[0]
        decision, reason = _ask_approval(
            getattr(interrupt, "value", None),
            store,
        )
        config = {
            "configurable": {
                "thread_id": thread_id,
                "approval_decision": decision,
                "approval_reason": reason,
            },
        }
        updates = agent.stream(
            Command(
                resume={
                    interrupt.id: _resume_payload(decision, reason),
                }
            ),
            config=config,
            stream_mode="updates",
        )
        reply = _consume_updates(updates, pending_calls, reply)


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
        except (EOFError, KeyboardInterrupt):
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

        try:
            reply = _run_chat_turn(agent, raw_text, thread_id, store)
        except (EOFError, KeyboardInterrupt):
            break
        print(f"copilot> {reply}")


def _print_summary(path: str | Path) -> None:
    """Print the eight labelled log counts; a missing file gives zeros."""
    summary = summarize_logs(path)
    for key, count in summary.items():
        print(f"{key}: {count}")


def _format_log_value(value: Any) -> str:
    """Format one extra log field for the readable last-lines view."""
    if isinstance(value, (dict, list, bool)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _print_last(path: str | Path, n: int) -> None:
    """Print the last N valid log lines, oldest first, in readable form."""
    log_path = Path(path)
    try:
        raw_lines = log_path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return

    parsed: list[dict[str, Any]] = []
    for raw in raw_lines:
        raw = raw.strip()
        if not raw:
            continue
        try:
            line = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(line, dict):
            parsed.append(line)

    for line in parsed[-n:] if n > 0 else []:
        parts = [
            str(line.get("time", "")),
            str(line.get("level", "")),
            str(line.get("event", "")),
        ]
        if "thread_id" in line:
            parts.append(f"thread={line['thread_id']}")
        for key, value in line.items():
            if key in ("time", "level", "event", "thread_id"):
                continue
            parts.append(f"{key}={_format_log_value(value)}")
        print(" ".join(parts))


def _wait_for_index_ready(
    client: Any,
    index_name: str,
    expected_chunks: int,
) -> bool:
    """Poll index stats with short bounded retries until vectors are ready."""
    attempts = 10
    delay_seconds = 0.5
    for attempt in range(attempts):
        try:
            stats = client.Index(index_name).describe_index_stats()
        except Exception:
            stats = {}
        if isinstance(stats, dict):
            vector_count = int(stats.get("total_vector_count") or 0)
        else:
            vector_count = int(getattr(stats, "total_vector_count", 0) or 0)
        if vector_count >= expected_chunks:
            return True
        if attempt + 1 < attempts:
            time.sleep(delay_seconds)
    return False


def _run_rebuild_index() -> None:
    """Rebuild the configured Pinecone help index and print the counts."""
    load_dotenv()
    index_name = _read_setting("PINECONE_INDEX_NAME")
    embeddings = get_embeddings()
    client = get_vector_client()
    counts = build_index(client, embeddings, collection=index_name)
    if not _wait_for_index_ready(client, index_name, counts["chunks"]):
        print(
            "The help index is still becoming ready. "
            "Wait a few seconds and retry search."
        )
    print(f"Pages: {counts['pages']}")
    print(f"Chunks: {counts['chunks']}")


def _staff_desk() -> TicketDesk:
    """Create a staff desk on the configured shared database and log file."""
    desk = TicketDesk(db_path=db_path())
    desk.log_path = "logs/copilot.jsonl"
    return desk


def _print_ticket(ticket: dict[str, Any]) -> None:
    """Print every documented ticket field for the staff detail view."""
    for key in (
        "ticket_id",
        "customer_id",
        "order_id",
        "category",
        "priority",
        "status",
        "reason",
        "summary",
        "chat_summary",
        "created_at",
        "updated_at",
        "staff_reply",
        "internal_note",
        "refund_sku",
        "refund_amount",
        "refund_reason",
    ):
        value = ticket.get(key)
        print(f"{key}: {value}")


def _run_staff_read(args: argparse.Namespace) -> None:
    """List open tickets or print one ticket's complete staff details."""
    desk = _staff_desk()
    if args.staff_action == "tickets":
        for ticket in desk.open_tickets():
            print(
                f"{ticket['ticket_id']} | {ticket['priority']} | "
                f"{ticket['status']} | {ticket['customer_id']} | "
                f"{ticket['summary']}"
            )
        return
    ticket = desk.get(args.ticket_id)
    if ticket is None:
        print(f"Error: Ticket {args.ticket_id} was not found.")
        return
    _print_ticket(ticket)


def _run_staff_write(args: argparse.Namespace) -> None:
    """Reply to or change the status of one ticket."""
    desk = _staff_desk()
    if args.staff_action == "reply":
        result = desk.reply(args.ticket_id, args.text)
        if result.get("ok") is True:
            ticket = desk.get(args.ticket_id)
            status = ticket["status"] if ticket is not None else "waiting_on_customer"
            print(f"{args.ticket_id} {status}")
        else:
            print(
                f"Error: {args.ticket_id} reply refused: "
                f"{result.get('error', 'Ticket cannot be replied to.')}"
            )
        return
    result = desk.set_status(args.ticket_id, args.status)
    if result.get("ok") is True:
        print(f"{args.ticket_id} {args.status}")
    else:
        print(
            f"Error: {args.ticket_id} status change refused: "
            f"{result.get('error', 'Ticket status cannot be changed.')}"
        )


def _run_staff_refund(args: argparse.Namespace) -> None:
    """Approve or reject one refund ticket using the shared database."""
    desk = _staff_desk()
    if args.staff_action == "approve":
        data_dir = str(Path(__file__).resolve().parent.parent / "data")
        store = Store(
            data_dir=data_dir,
            today=None,
            db_path=db_path(),
        )
        result = approve_refund_ticket(desk, store, args.ticket_id)
        if result.get("ok") is True:
            print(
                f"{args.ticket_id} resolved | "
                f"{result['refund_id']} | amount {result['amount']}"
            )
        else:
            print(
                f"Error: {args.ticket_id} could not be approved: "
                f"{result.get('error', 'Refund refused.')}"
            )
        return
    reason = args.reason.strip() if isinstance(args.reason, str) else ""
    if not reason:
        print(f"Error: {args.ticket_id} rejection reason cannot be empty.")
        return
    result = reject_refund_ticket(desk, args.ticket_id, reason)
    if result.get("ok") is True:
        print(f"{args.ticket_id} resolved | rejected")
    else:
        print(
            f"Error: {args.ticket_id} could not be rejected: "
            f"{result.get('error', 'Refund rejection refused.')}"
        )


def main(argv: list[str] | None = None) -> None:
    """Run the QuickBasket command line interface."""
    parser = argparse.ArgumentParser(prog="python -m copilot.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("chat", help="Start the support chat.")
    subparsers.add_parser(
        "rebuild-index",
        help="Rebuild the Pinecone help center index.",
    )
    logs_parser = subparsers.add_parser("logs", help="Show log counts or lines.")
    logs_parser.add_argument(
        "--last",
        type=int,
        default=None,
        metavar="N",
        help="Show the last N log lines in readable form.",
    )
    staff_parser = subparsers.add_parser(
        "staff",
        help="Show or change support tickets.",
    )
    staff_subparsers = staff_parser.add_subparsers(
        dest="staff_action",
        required=True,
    )
    staff_subparsers.add_parser(
        "tickets",
        help="List open tickets.",
    )
    ticket_parser = staff_subparsers.add_parser(
        "ticket",
        help="Show one ticket's details.",
    )
    ticket_parser.add_argument("ticket_id")
    approve_parser = staff_subparsers.add_parser(
        "approve",
        help="Approve a refund ticket.",
    )
    approve_parser.add_argument("ticket_id")
    reject_parser = staff_subparsers.add_parser(
        "reject",
        help="Reject a refund ticket.",
    )
    reject_parser.add_argument("ticket_id")
    reject_parser.add_argument("reason")
    reply_parser = staff_subparsers.add_parser(
        "reply",
        help="Reply to a ticket.",
    )
    reply_parser.add_argument("ticket_id")
    reply_parser.add_argument("text")
    status_parser = staff_subparsers.add_parser(
        "status",
        help="Change a ticket status.",
    )
    status_parser.add_argument("ticket_id")
    status_parser.add_argument("status")
    args = parser.parse_args(argv)

    if args.command == "chat":
        model = get_model()
        store = Store(db_path=db_path())
        _chat_loop(model, store)
    elif args.command == "rebuild-index":
        _run_rebuild_index()
    elif args.command == "logs":
        if args.last is None:
            _print_summary("logs/copilot.jsonl")
        else:
            _print_last("logs/copilot.jsonl", args.last)
    elif args.command == "staff":
        if args.staff_action in ("tickets", "ticket"):
            _run_staff_read(args)
        elif args.staff_action in ("approve", "reject"):
            _run_staff_refund(args)
        elif args.staff_action in ("reply", "status"):
            _run_staff_write(args)


if __name__ == "__main__":
    main()
