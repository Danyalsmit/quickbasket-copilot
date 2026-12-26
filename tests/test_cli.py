"""Tests for Feature 6: staff terminal commands (T11 and T12).

Every test is offline: it uses real Store/TicketDesk objects on temporary
SQLite databases, temporary log files under tmp_path and the CLI entry point
directly. Feature modules are imported lazily so all tests stay collectable
while the commands and Feature 6 behavior are still red.
"""

import json
from pathlib import Path
from typing import Any

import pytest

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
CLI_LOG = Path("logs") / "copilot.jsonl"


def _configured_db_file() -> Path:
    """Return the database path from the configured DB_PATH setting."""
    from copilot.config import db_path

    return Path(db_path())


def _make_store(
    tmp_path: Path,
    *,
    today: str = "2026-12-21",
    db_file: Path | None = None,
) -> Any:
    """Build a Store on a temporary shared SQLite database file."""
    from copilot.store import Store

    path = db_file if db_file is not None else tmp_path / "quickbasket.db"
    return Store(
        data_dir=str(DATA_DIR),
        today=today,
        db_path=str(path),
    )


def _make_desk(
    tmp_path: Path,
    *,
    db_file: Path | None = None,
) -> Any:
    """Build a TicketDesk on a temporary SQLite database file."""
    from copilot.tickets import TicketDesk

    path = db_file if db_file is not None else tmp_path / "quickbasket.db"
    return TicketDesk(db_path=str(path))


def _cli_log_path(tmp_path: Path) -> Path:
    """Return the CLI log path relative to the temporary working directory."""
    return tmp_path / CLI_LOG


def _read_log(path: Path) -> list[dict[str, Any]]:
    """Read every non-empty JSON line from a log file."""
    if not path.exists():
        return []
    raw = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in raw if line.strip()]


def _run_cli(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
) -> tuple[int, str]:
    """Run the CLI entry point in tmp_path and return its exit code and output."""
    from copilot.cli import main

    monkeypatch.chdir(tmp_path)
    exit_code = 0
    extra: list[str] = []
    try:
        main(args)
    except SystemExit as exc:
        code = exc.code
        if code is None:
            exit_code = 0
        elif isinstance(code, int):
            exit_code = code
        else:
            exit_code = 1
            extra.append(str(code))
    captured = capsys.readouterr()
    output = "\n".join(
        part
        for part in (captured.out.rstrip(), captured.err.rstrip(), *extra)
        if part
    )
    return exit_code, output


def _assert_clear_error(output: str, ticket_id: str) -> None:
    """Check a refused command printed a clear error naming the ticket."""
    assert ticket_id in output
    lower = output.lower()
    assert any(
        word in lower
        for word in (
            "error",
            "refused",
            "cannot",
            "can't",
            "not allowed",
            "invalid",
            "failed",
            "not possible",
        )
    ), output


def _assert_ticket_updated_log(
    log_path: Path,
    ticket_id: str,
    status: str,
) -> None:
    """Check an INFO ticket_updated line with this ticket and status exists."""
    lines = _read_log(log_path)
    assert any(
        line.get("level") == "INFO"
        and line.get("event") == "ticket_updated"
        and line.get("ticket_id") == ticket_id
        and line.get("status") == status
        for line in lines
    ), lines


def test_T11a_open_tickets_urgent_then_oldest_excludes_resolved_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_file = _configured_db_file()
    desk = _make_desk(tmp_path, db_file=db_file)
    created = [
        desk.create(
            "C-101",
            "asked_for_human",
            "First normal ticket",
            order_id="QB-1001",
        ),
        desk.create(
            "C-102",
            "safety",
            "Second urgent ticket",
            order_id="QB-1002",
        ),
        desk.create(
            "C-103",
            "asked_for_human",
            "Third normal ticket",
            order_id="QB-1003",
        ),
        desk.create(
            "C-104",
            "asked_for_human",
            "Fourth resolved ticket",
            order_id="QB-1004",
        ),
        desk.create(
            "C-105",
            "asked_for_human",
            "Fifth closed ticket",
            order_id="QB-1005",
        ),
    ]
    for item in created:
        assert item["ok"] is True, item
    assert [item["ticket_id"] for item in created] == [
        "T-0001",
        "T-0002",
        "T-0003",
        "T-0004",
        "T-0005",
    ]

    assert desk.set_status("T-0004", "resolved")["ok"] is True
    assert desk.set_status("T-0005", "resolved")["ok"] is True
    assert desk.set_status("T-0005", "closed")["ok"] is True

    exit_code, output = _run_cli(
        tmp_path,
        monkeypatch,
        capsys,
        ["staff", "tickets"],
    )

    assert exit_code == 0
    for ticket_id in ("T-0001", "T-0002", "T-0003"):
        assert ticket_id in output
    assert "T-0004" not in output
    assert "T-0005" not in output
    assert output.index("T-0002") < output.index("T-0001") < output.index("T-0003")
    assert _read_log(_cli_log_path(tmp_path)) == []


def test_T11b_staff_ticket_shows_all_t2_details_and_refund(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_file = _configured_db_file()
    desk = _make_desk(tmp_path, db_file=db_file)
    created = desk.create(
        "C-103",
        "refund_review",
        "Need help with my kettle order",
        category="other",
        priority=None,
        order_id="QB-1003",
        chat_summary="Call me on 0346-1456789 about QB-1003",
        refund={
            "sku": "E-401",
            "amount": 6500,
            "refund_reason": "not_working",
        },
    )
    assert created["ok"] is True, created
    assert created["ticket_id"] == "T-0001"
    assert desk.add_note("T-0001", "Check kettle photo first")["ok"] is True
    assert desk.reply("T-0001", "Please send a photo")["ok"] is True
    ticket = desk.get("T-0001")
    assert ticket is not None
    assert ticket["status"] == "waiting_on_customer"

    exit_code, output = _run_cli(
        tmp_path,
        monkeypatch,
        capsys,
        ["staff", "ticket", "T-0001"],
    )

    assert exit_code == 0
    for value in (
        "T-0001",
        "C-103",
        "QB-1003",
        "other",
        "high",
        "waiting_on_customer",
        "refund_review",
        "Need help with my kettle order",
        "Call me on [PHONE] about QB-1003",
        ticket["created_at"],
        ticket["updated_at"],
        "Please send a photo",
        "Check kettle photo first",
        "E-401",
        "not_working",
    ):
        assert value in output, value
    assert "6500" in output or "6,500" in output
    assert "0346-1456789" not in output
    assert _make_desk(tmp_path, db_file=db_file).get("T-0001") == ticket
    assert _read_log(_cli_log_path(tmp_path)) == []


def test_T11c_staff_reply_saves_sets_waiting_and_logs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_file = _configured_db_file()
    desk = _make_desk(tmp_path, db_file=db_file)
    created = desk.create(
        "C-103",
        "asked_for_human",
        "Need help with my order",
        order_id="QB-1003",
    )
    assert created["ok"] is True, created
    assert created["ticket_id"] == "T-0001"
    before = desk.get("T-0001")
    assert before is not None

    exit_code, output = _run_cli(
        tmp_path,
        monkeypatch,
        capsys,
        ["staff", "reply", "T-0001", "Your rider is on the way"],
    )

    assert exit_code == 0
    assert "T-0001" in output
    assert "waiting_on_customer" in output

    reopened = _make_desk(tmp_path, db_file=db_file)
    ticket = reopened.get("T-0001")
    assert ticket is not None
    assert ticket["staff_reply"] == "Your rider is on the way"
    assert ticket["status"] == "waiting_on_customer"
    assert ticket["updated_at"] != before["updated_at"]
    assert ticket["updated_at"] > before["updated_at"]
    _assert_ticket_updated_log(
        _cli_log_path(tmp_path),
        "T-0001",
        "waiting_on_customer",
    )


def test_T11d_status_change_resolved_to_in_progress_and_closed_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_file = _configured_db_file()
    desk = _make_desk(tmp_path, db_file=db_file)
    created = desk.create(
        "C-103",
        "asked_for_human",
        "Need to change ticket status",
        order_id="QB-1003",
    )
    assert created["ok"] is True, created
    assert created["ticket_id"] == "T-0001"
    log_path = _cli_log_path(tmp_path)

    exit_code, output = _run_cli(
        tmp_path,
        monkeypatch,
        capsys,
        ["staff", "status", "T-0001", "resolved"],
    )
    assert exit_code == 0
    assert "T-0001" in output
    assert "resolved" in output
    resolved = _make_desk(tmp_path, db_file=db_file).get("T-0001")
    assert resolved is not None
    assert resolved["status"] == "resolved"
    _assert_ticket_updated_log(log_path, "T-0001", "resolved")

    exit_code, output = _run_cli(
        tmp_path,
        monkeypatch,
        capsys,
        ["staff", "status", "T-0001", "in_progress"],
    )
    assert exit_code == 0
    assert "T-0001" in output
    assert "in_progress" in output
    in_progress = _make_desk(tmp_path, db_file=db_file).get("T-0001")
    assert in_progress is not None
    assert in_progress["status"] == "in_progress"
    assert in_progress["updated_at"] > resolved["updated_at"]
    _assert_ticket_updated_log(log_path, "T-0001", "in_progress")

    exit_code, output = _run_cli(
        tmp_path,
        monkeypatch,
        capsys,
        ["staff", "status", "T-0001", "resolved"],
    )
    assert exit_code == 0
    assert "T-0001" in output
    assert "resolved" in output
    _assert_ticket_updated_log(log_path, "T-0001", "resolved")

    exit_code, output = _run_cli(
        tmp_path,
        monkeypatch,
        capsys,
        ["staff", "status", "T-0001", "closed"],
    )
    assert exit_code == 0
    assert "T-0001" in output
    assert "closed" in output
    closed = _make_desk(tmp_path, db_file=db_file).get("T-0001")
    assert closed is not None
    assert closed["status"] == "closed"
    _assert_ticket_updated_log(log_path, "T-0001", "closed")

    log_before = _read_log(log_path)
    exit_code, output = _run_cli(
        tmp_path,
        monkeypatch,
        capsys,
        ["staff", "status", "T-0001", "open"],
    )
    _assert_clear_error(output, "T-0001")
    assert _make_desk(tmp_path, db_file=db_file).get("T-0001") == closed
    assert _read_log(log_path) == log_before


def test_T11i_reply_resolved_or_closed_refused_unchanged_no_log(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_file = _configured_db_file()
    desk = _make_desk(tmp_path, db_file=db_file)
    first = desk.create(
        "C-101",
        "asked_for_human",
        "Resolved ticket",
        order_id="QB-1001",
    )
    second = desk.create(
        "C-102",
        "asked_for_human",
        "Closed ticket",
        order_id="QB-1002",
    )
    assert first["ok"] is True, first
    assert second["ok"] is True, second
    assert first["ticket_id"] == "T-0001"
    assert second["ticket_id"] == "T-0002"

    assert desk.reply("T-0001", "Existing reply")["ok"] is True
    assert desk.set_status("T-0001", "resolved")["ok"] is True
    assert desk.reply("T-0002", "Existing reply")["ok"] is True
    assert desk.set_status("T-0002", "resolved")["ok"] is True
    assert desk.set_status("T-0002", "closed")["ok"] is True

    before = {
        "T-0001": desk.get("T-0001"),
        "T-0002": desk.get("T-0002"),
    }
    assert before["T-0001"]["status"] == "resolved"
    assert before["T-0002"]["status"] == "closed"
    assert before["T-0001"]["staff_reply"] == "Existing reply"
    assert before["T-0002"]["staff_reply"] == "Existing reply"
    log_path = _cli_log_path(tmp_path)

    for ticket_id in ("T-0001", "T-0002"):
        exit_code, output = _run_cli(
            tmp_path,
            monkeypatch,
            capsys,
            ["staff", "reply", ticket_id, "This reply must not be saved"],
        )
        _assert_clear_error(output, ticket_id)
        after = _make_desk(tmp_path, db_file=db_file).get(ticket_id)
        assert after == before[ticket_id]
        assert _read_log(log_path) == []


def test_T12b_staff_updates_log_ticket_updated_refused_no_log(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("STORE_TODAY", "2026-12-21")
    db_file = _configured_db_file()
    desk = _make_desk(tmp_path, db_file=db_file)
    created = [
        desk.create(
            "C-101",
            "asked_for_human",
            "Reply logging ticket",
            order_id="QB-1001",
        ),
        desk.create(
            "C-102",
            "asked_for_human",
            "Status logging ticket",
            order_id="QB-1002",
        ),
        desk.create(
            "C-103",
            "refund_review",
            "Approve logging ticket",
            order_id="QB-1003",
            chat_summary="Refund request",
            refund={
                "sku": "E-401",
                "amount": 6500,
                "refund_reason": "not_working",
            },
        ),
        desk.create(
            "C-104",
            "refund_review",
            "Reject logging ticket",
            order_id="QB-1004",
            chat_summary="Refund request",
            refund={
                "sku": "H-301",
                "amount": 1100,
                "refund_reason": "damaged",
            },
        ),
    ]
    for item in created:
        assert item["ok"] is True, item
    assert [item["ticket_id"] for item in created] == [
        "T-0001",
        "T-0002",
        "T-0003",
        "T-0004",
    ]
    log_path = _cli_log_path(tmp_path)

    exit_code, output = _run_cli(
        tmp_path,
        monkeypatch,
        capsys,
        ["staff", "reply", "T-0001", "Your rider is on the way"],
    )
    assert exit_code == 0
    assert "T-0001" in output
    assert "waiting_on_customer" in output
    _assert_ticket_updated_log(log_path, "T-0001", "waiting_on_customer")

    exit_code, output = _run_cli(
        tmp_path,
        monkeypatch,
        capsys,
        ["staff", "status", "T-0002", "in_progress"],
    )
    assert exit_code == 0
    assert "T-0002" in output
    assert "in_progress" in output
    _assert_ticket_updated_log(log_path, "T-0002", "in_progress")

    before_refusal = _make_desk(tmp_path, db_file=db_file).get("T-0002")
    assert before_refusal is not None
    log_before = _read_log(log_path)
    exit_code, output = _run_cli(
        tmp_path,
        monkeypatch,
        capsys,
        ["staff", "status", "T-0002", "open"],
    )
    _assert_clear_error(output, "T-0002")
    assert _make_desk(tmp_path, db_file=db_file).get("T-0002") == before_refusal
    assert _read_log(log_path) == log_before

    exit_code, output = _run_cli(
        tmp_path,
        monkeypatch,
        capsys,
        ["staff", "approve", "T-0003"],
    )
    assert exit_code == 0
    assert "T-0003" in output
    assert "RF-0001" in output
    assert "6500" in output or "6,500" in output
    _assert_ticket_updated_log(log_path, "T-0003", "resolved")
    store = _make_store(tmp_path, today="2026-12-21", db_file=db_file)
    assert store.list_refunds() == [
        {
            "refund_id": "RF-0001",
            "order_id": "QB-1003",
            "sku": "E-401",
            "reason": "not_working",
            "amount": 6500,
        }
    ]
    approved = _make_desk(tmp_path, db_file=db_file).get("T-0003")
    assert approved is not None
    assert approved["status"] == "resolved"

    reject_reason = "Customer has not returned the kettle yet"
    exit_code, output = _run_cli(
        tmp_path,
        monkeypatch,
        capsys,
        ["staff", "reject", "T-0004", reject_reason],
    )
    assert exit_code == 0
    assert "T-0004" in output
    assert "resolved" in output
    _assert_ticket_updated_log(log_path, "T-0004", "resolved")
    rejected = _make_desk(tmp_path, db_file=db_file).get("T-0004")
    assert rejected is not None
    assert rejected["status"] == "resolved"
    assert rejected["staff_reply"] == reject_reason
    store_after = _make_store(tmp_path, today="2026-12-21", db_file=db_file)
    assert store_after.list_refunds() == [
        {
            "refund_id": "RF-0001",
            "order_id": "QB-1003",
            "sku": "E-401",
            "reason": "not_working",
            "amount": 6500,
        }
    ]

    lines = _read_log(log_path)
    updates = [line for line in lines if line.get("event") == "ticket_updated"]
    assert updates
    allowed_keys = {
        "time",
        "level",
        "event",
        "thread_id",
        "customer_id",
        "ticket_id",
        "status",
    }
    for line in updates:
        assert line.get("level") == "INFO"
        assert set(line) <= allowed_keys
