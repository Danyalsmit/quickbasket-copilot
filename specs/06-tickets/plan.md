# Plan: Tickets, handover and staff desk

- Spec: specs/06-tickets/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build Feature 6 by replacing the Feature 5 ticket stub in `copilot/tickets.py` with a SQLite-backed `TicketDesk`, adding mandatory triage in `copilot/triage.py`, and giving `copilot/store.py` the documented optional `db_path` so the Phase 1 staff copilot store, the customer app and the staff desk share one configured `DB_PATH` database file. Keep all Phase 1 in-memory behaviour when `db_path` is omitted, and read/update refunded lines, counters and tickets through short SQLite transactions so a refund approved from the staff desk is seen by a running customer backend without a restart (T1, T11-j, X3). Wire `detect_handover` before the assistant runs in `POST /api/chat`, create or reuse tickets through the documented desk API with triage applied safely, update `request_refund` to the T8 paid/ticket split including existing-ticket attachment/refusal/same-item rules, and add staff terminal commands in `cli.py` and the new log events through the existing `logs.log_event` format (T4 to T13, X2 to X4). `TicketDesk` keeps the documented `TicketDesk(db_path=":memory:")` constructor and has no default log file; `create_app`, `build_customer_agent` and the CLI set `desk.log_path` to their own `log_path`, and an unset `desk.log_path` writes no log. Reuse the existing `Store`, `HelpSearch`, `log_event`, PII masking, guardrail middleware and `FakeChatModel`/fakes; do not add dependencies, change Phase 1 contract names or weaken any guardrail. Update only the three Feature 5 tests the spec changes (the eligible-refund test and the two tool/help-error tests); all other Feature 5 tests and all existing tests stay intact.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/config.py | changed | Adds `db_path()` reading `DB_PATH` (default `db/quickbasket.db`) through the existing settings helper; existing model, embedding, vector and `store_today` helpers stay unchanged. |
| copilot/store.py | changed | Adds optional `db_path` to `Store(data_dir="data", today=None, db_path=None)`; when set, shares SQLite persistence for refunds, refunded item lines, Phase 1 tickets and next numbers, reloads changes made by another live Store/TicketDesk, and keeps exact in-memory behaviour when omitted (T1, X3). |
| copilot/tickets.py | replaced stub | Full Feature 6 desk: `REASONS`, `STATUSES`, `MOVES`, `detect_handover`, SQLite-backed `TicketDesk` with create/get/for_customer/open_tickets/set_status/reply/add_note, duplicate and refund-detail rules, triage-safe creation helper, `approve_refund_ticket` and `reject_refund_ticket`, and the new ticket/refund log events (T1 to T13, X2 to X4). `TicketDesk` keeps the documented `TicketDesk(db_path=":memory:")` constructor and has no default log file: its per-instance `log_path` starts unset and writes no log until a caller sets it. |
| copilot/triage.py | new | Mandatory ticket triage from R19 to R23: `TicketTriage`, `apply_priority_rules` and `triage_message` per the Phase 1 contract, using only the supplied model and never creating one; triage still runs for `chat_flagged` tickets, but their category and summary stay fixed (T6, X4-a). |
| copilot/customer_agent.py | changed | Keeps exactly 8 tools; `request_refund` follows T8 (auto-pay at Rs 1,000 or less, create/attach/refuse/same-item refund ticket above Rs 1,000); `create_ticket` allows only `not_found`, `asked_for_human`, `safety`, `legal`; handover/tool-error/help-error/flagged tickets are triaged and logged, with `chat_flagged` keeping category `other` and summary `Chat blocked 3 times` while triage may only raise priority or add an order ID (T6, X4-a); `chat_once` extracts this turn's ticket and appends the T9 sentence and ticket details when required; `build_customer_agent` sets `desk.log_path = log_path`. |
| copilot/api.py | changed | Defaults use `Store(db_path=db_path())` and `TicketDesk(db_path())` on the same configured file; runs `detect_handover` before the assistant, carries the ticket into the chat result/reply, keeps tool/help failures HTTP 200 with immediate `tool_error` tickets, keeps `/api/tickets` scoped to the token customer and adds no customer approval/status endpoint; sets `desk.log_path = log_path` for both supplied and default desks (T4, T9, T10, T13, X3). |
| copilot/cli.py | changed | Adds `staff tickets`, `staff ticket T-0001`, `staff reply`, `staff status`, `staff approve` and `staff reject` using the shared database; Phase 1 `chat` uses `Store(db_path=db_path())`; staff commands create `TicketDesk(db_path())` and set `desk.log_path` to the CLI's configured `log_path`; existing `rebuild-index` and `logs` stay working (T1, T11, X2, X3). |
| tests/fakes.py | changed | Keeps `FakeChatModel` and existing fakes offline; adds an optional separate scripted structured-output queue so triage responses can be tested deterministically without consuming scripted chat replies, with existing behaviour preserved when unused. |
| tests/test_tickets.py | new | Direct offline tests for SQLite ticket/refund persistence, ticket fields, validation, statuses, duplicate rule, handover detection, triage, refund attachment, approve/reject, staff desk methods, shared Store/TicketDesk database, logging and once-only refunds (T1 to T3, T4 detector/refund, T5 to T8, T11, T12, X2 to X4). |
| tests/test_customer_agent.py | changed | Updates the single Feature 5 eligible-refund test and adds offline customer-tool tests for T4, T5, T6, T7, T8, T9, T10, T12, T13 and X2/X4 flows through the 8 tools and `chat_once`; all other Feature 5 tests stay. |
| tests/test_api.py | changed | Updates the two Feature 5 A11 tests and adds offline API tests for pre-agent handover, help/tool failures, chat ticket suffix/result, ticket view privacy, running-backend staff approval visibility, logs and no customer approval/status endpoint (T4, T5, T8 to T13, X3). |
| tests/test_cli.py | new | Offline staff terminal tests for listing, opening, replying, status changes, approve/reject success/refusal, shared database setup and logging through `tmp_path` (T11, T12). |
| specs/06-tickets/tasks.md | changed | One-task-at-a-time, tests-first plan with a short "Done when" check for every task. |

Existing `copilot/logs.py` needs no functional change: `log_event` already accepts the documented new event names and masks fields at every depth, while `summarize_logs` keeps the eight Phase 1 counts. Existing `copilot/safety.py`, `copilot/knowledge.py`, `data/`, `web/` and all Phase 1 contract names are unchanged.

## 3. Data
SQLite schema shared by `Store(db_path=...)` and `TicketDesk(db_path=...)`; the file path comes from `DB_PATH` (tests use `tmp_path` or `:memory:`):
```
tickets(
  ticket_id TEXT PRIMARY KEY,       -- T-0001, shared counter with Store tickets
  customer_id TEXT,                 -- NULL only for legacy Phase 1 Store tickets
  order_id TEXT,                    -- canonical QB-1003 or NULL
  category TEXT NOT NULL,           -- one of R16 categories
  priority TEXT NOT NULL,           -- low/normal/high/urgent
  status TEXT NOT NULL DEFAULT 'open',
  reason TEXT,                      -- T4 reason; NULL only for legacy Phase 1 Store tickets
  summary TEXT NOT NULL,            -- 1..200 characters
  chat_summary TEXT NOT NULL DEFAULT '', -- mask_pii first, then at most 500 chars
  created_at TEXT NOT NULL,         -- ISO-8601 timestamp, changes tracked at update
  updated_at TEXT NOT NULL,
  staff_reply TEXT,                 -- starts NULL/empty
  internal_note TEXT,               -- starts NULL/empty; notes appended
  refund_sku TEXT,                  -- refund tickets: SKU, amount and refund reason
  refund_amount INTEGER,
  refund_reason TEXT
)
refunds(refund_id TEXT PRIMARY KEY, order_id TEXT, sku TEXT, reason TEXT, amount INTEGER)
refunded_lines(order_id TEXT, sku_upper TEXT, PRIMARY KEY(order_id, sku_upper))
counters(name TEXT PRIMARY KEY, value INTEGER) -- next_ticket_number, next_refund_number
```
`TicketDesk(":memory:")` uses an isolated in-memory SQLite database with the same shapes; a file database opens a short-lived connection per operation (with `WAL`/busy timeout and `BEGIN IMMEDIATE` where a number is allocated) so a running backend sees a staff desk approval immediately (T1, T11-j, X3). Legacy `Store.create_ticket` rows in a file database fill `customer_id`/`reason`/refund fields as `NULL`, `status` `open`, empty chat summary/staff reply/internal note, and share the `tickets` table and ticket counter; in-memory stores keep their Phase 1 lists exactly as before.

Ticket returned by `desk.get("T-0001")` (example after a masked chat summary and note):
```
{"ticket_id": "T-0001", "customer_id": "C-103", "order_id": "QB-1003",
 "category": "other", "priority": "high", "status": "open",
 "reason": "asked_for_human", "summary": "Need help with my kettle order",
 "chat_summary": "Call me on [PHONE] about QB-1003",
 "created_at": "2026-12-23T10:00:00.123456",
 "updated_at": "2026-12-23T10:01:00.123456",
 "staff_reply": null, "internal_note": "Second handover: ...",
 "refund_sku": "E-401", "refund_amount": 6500,
 "refund_reason": "not_working"}
```
`desk.for_customer("C-103")` returns only `ticket_id`, `status`, `summary`, `order_id`, `staff_reply` for C-103. `desk.open_tickets()` returns the full ticket dicts for statuses other than `resolved`/`closed`, urgent first (urgent, high, normal, low) then oldest `created_at`/ticket number first (T11-a). Timestamps are non-empty ISO-8601 strings and every update advances `updated_at`, including notes, replies, status changes, attachments and approvals.

Store refund record shape stays the Phase 1 contract: `{"refund_id": "RF-0001", "order_id": "QB-1001", "sku": "F-102", "reason": "damaged", "amount": 520}`. `store.issue_refund` with a file database checks `refunded_lines` and allocates the next refund number inside one transaction, then inserts the refund and refunded line; without a file database it behaves exactly as Phase 1. Customer chat result and ticket suffix:
```
{"chat_id": "chat-1", "reply": "... Ticket T-0001 is open. Our team replies within 24 hours.",
 "sources": [...], "ticket": {"ticket_id": "T-0001", "status": "open"}}
```
New JSONL events use the existing `log_event` line with `time`, `level`, `event`, optional `thread_id`, `customer_id` on customer lines, and only `escalated{reason,ticket_id}`, `ticket_created{ticket_id,reason,priority}`, `ticket_updated{ticket_id,status}`, `refund_paid{refund_id,amount}`, `refund_ticket{ticket_id,amount}` (all INFO); tokens and unmasked personal data are never logged.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `db_path()` in `copilot/config.py` | none | `DB_PATH` setting as text, defaulting to `db/quickbasket.db`, loading `.env` like `store_today` | T1, X3 |
| `Store(data_dir="data", today=None, db_path=None)` | Existing arguments plus optional SQLite file path | A Store; with `db_path` shares SQLite tickets/refunds/refunded lines/counters with other Stores and TicketDesk, without it exact Phase 1 in-memory behaviour | T1, X3, R13, R14 |
| `Store.check_refund(order_id, sku, reason)` / `Store.issue_refund(order_id, sku, reason)` / `Store.list_refunds()` / `Store.create_ticket(...)` / `Store.list_tickets()` | Existing Phase 1 inputs | Existing Phase 1 shapes; file database rechecks refunded lines and numbering from shared SQLite on each call | T1, T11-j, X3, R13 to R17 |
| `REASONS` | none | Exact mapping: `not_found` normal, `asked_for_human` normal, `refund_review` high, `safety` urgent, `legal` high, `chat_flagged` high, `tool_error` normal | T4 |
| `STATUSES`, `MOVES` | none | The five T3 statuses and the exact allowed transition map; `closed` maps to no moves | T3 |
| `detect_handover(text)` | Customer message | `safety` first, then `legal`, then `asked_for_human`, or `None`; whole safety/legal words and flexible-space T5 phrases, case-insensitive | T4, T5, R21, R22 |
| `TicketDesk(db_path=":memory:")` | SQLite file path or `:memory:` | Full feature desk; creates schema if missing; remembers no global state; keeps the documented constructor signature and has no default log file. Its per-instance `log_path` starts unset (`None`); when unset the desk writes no log. `create_app`, `build_customer_agent` and the staff CLI set `desk.log_path` to their own `log_path` before logging | T1 to T13 |
| `desk.create(customer_id, reason, summary, category="other", priority=None, order_id=None, chat_summary="", refund=None)` | Documented arguments; `refund` is `{"sku", "amount", "refund_reason"}` | `{"ok": True, "ticket_id", "status", "existing": bool}` or `{"ok": False, "error"}`; validates reason/category/priority/summary limits/order/refund data; masks then cuts chat summary to 500; keeps max of reason priority and supplied priority; T7 returns the open same-order or no-order same-reason ticket with a note, unchanged reason/refund fields, `existing: true`, and safety raises priority to urgent | T2, T4, T6, T7, T9, T12 |
| `desk.get(ticket_id)` | Ticket number | Full T2 ticket dict including refund SKU/amount/refund reason, or `None` | T2 |
| `desk.for_customer(customer_id)` | Customer ID | Only that customer's tickets with only `ticket_id`, `status`, `summary`, `order_id`, `staff_reply` | T10 |
| `desk.open_tickets()` | none | Full ticket dicts whose status is not `resolved`/`closed`, urgent first then oldest first | T7-e, T11-a |
| `desk.set_status(ticket_id, status)` | Ticket number and target status | `{"ok": True}` after an allowed T3 move or `{"ok": False, "error"}` for a missing ticket or disallowed move; valid move updates time and logs `ticket_updated`; refusal writes no log | T3, T11-d, T12 |
| `desk.reply(ticket_id, text)` | Ticket number and non-empty reply text | Saves `staff_reply`, moves open/in-progress ticket to `waiting_on_customer` (allowed while waiting), updates time and logs `ticket_updated`; refused with clear error on resolved/closed/missing, changing and logging nothing | T11-c, T11-i, T12 |
| `desk.add_note(ticket_id, text)` | Ticket number and note text | Appends the note to `internal_note`, updates time; returns `{"ok": True}` or `{"ok": False, "error"}`; used by T7 duplicate handovers and T8 refund notes | T2, T7, T8 |
| `create_triaged_ticket(desk, model, ...)` private helper in `copilot/tickets.py` | Desk, supplied model, customer/reason/supplied fields and message text | Calls `triage_message` once; for normal tickets applies usable triage category, priority, canonical order ID and summary capped at 120, merges word priority with `REASONS[reason]`; for `chat_flagged` tickets still runs triage but keeps category `other` and summary `Chat blocked 3 times`, allowing triage only to raise priority or add an order ID; catches triage error/unusable result and still calls `desk.create` with supplied defaults; extracts canonical order ID from the message when triage misses it; never creates a model | T4, T6, X4 |
| `TicketDesk` internal refund helpers used by `request_refund` | Customer/order/refund details | Find open ticket for that customer and order; attach SKU/amount/refund reason to an open ticket with none, keeping number/original reason/current status and raising priority to max(current, high), logging `ticket_updated` with current status and `refund_ticket`; collect same-item/other-item notes/refusal without changing existing refund fields | T7, T8, T12 |
| `approve_refund_ticket(desk, store, ticket_id)` | Desk, Store and ticket number | Checks ticket has refund details and status is not resolved/closed; runs `store.issue_refund(order_id, refund_sku, refund_reason)` (all rules again); on success marks ticket resolved, logs `refund_paid` and `ticket_updated` resolved, returns `{"ok": True, "refund_id", "amount"}`; on failure returns `{"ok": False, "error"}` with nothing paid, no number used, current status/reply/note/time unchanged and no log | T2-e, T11-e to T11-m, T12, X2 |
| `reject_refund_ticket(desk, ticket_id, reason)` | Desk, ticket number and non-empty reason | Refuses missing/non-refund/resolved/closed tickets or empty/whitespace reason with clear error and no changes/logs; otherwise saves reason as `staff_reply`, marks resolved, updates time, logs `ticket_updated` resolved, pays nothing and returns `{"ok": True}` | T11-g, T11-h, T11-k, T12 |
| `TicketTriage`, `apply_priority_rules(triage, text)`, `triage_message(text, model)` in `copilot/triage.py` | Exact Phase 1 contract fields/inputs | Structured `TicketTriage` with R19 to R23 rules; `triage_message` calls supplied model's `with_structured_output(TicketTriage)` once then applies priority/order/summary rules; no model creation | T6, X4, R19 to R23 |
| `CustomerContext`, `CUSTOMER_TOOL_NAMES`, the 8 tools in `copilot/customer_agent.py` | Existing exact tool inputs/outputs; trusted `runtime.context.customer_id` only | Keeps exact 8 tool names/schemas; `request_refund` returns paid/ticket/refused shapes with T8 threshold, attachment, same-item note/message and other-item refused message/carried ticket; `create_ticket` refuses reasons outside the four allowed; all ticket paths triage and log; ticket outcome recorded for this turn | T4, T7, T8, T9, T10, T12, T13, X2, X4 |
| `build_customer_agent(model, store, desk, search, customers, checkpointer=None, log_path="logs/copilot.jsonl")` | Existing contract arguments | Same `create_agent` agent, 8 tools, `context_schema=CustomerContext`, existing Phase 1 middleware extensions now aware of supplied model/log path for triage, immediate tool/help-error tickets and ticket logging; sets `desk.log_path = log_path`; no approval/status tools; no temperature/model creation | T4, T8, T9, T13, X2, X4 |
| `chat_once(agent, customer_id, chat_id, message)` | Existing contract arguments | Returns `{"reply", "sources", "ticket"}`; uses thread ID `customer_id:chat_id`; carries a ticket from this turn's tool/collector results including refused-other-item ticket; appends the T9 ticket number/status/24-hour sentence when a ticket was created or found; no carried-over ticket/sources | T8, T9, T10, T13 |
| `create_app(model=None, store=None, desk=None, search=None, customers=None, log_path="logs/copilot.jsonl", frontend_origin=None, max_messages=None)` | Existing contract arguments | FastAPI app; None parts use configured factories including `Store(db_path=db_path())` and `TicketDesk(db_path())`; sets `desk.log_path = log_path` for both supplied and default desks; before agent runs detects handover, triages/saves and logs `escalated`; after agent returns ensures ticket suffix and ticket result; tool/help failures create `tool_error` immediately and remain HTTP 200; `/api/tickets` returns only token customer's `for_customer`; no customer approve/status endpoint; extra body fields cannot change tickets | T1, T4, T9, T10, T11-j, T12, T13, X3 |
| Staff CLI commands in `copilot/cli.py` | `staff tickets`, `staff ticket T-0001`, `staff reply T-0001 "text"`, `staff status T-0001 resolved`, `staff approve T-0001`, `staff reject T-0001 "reason"` | Uses shared `Store(db_path())` and `TicketDesk(db_path())`; sets the desk's `log_path` to the CLI's configured `log_path`; prints open queue/ticket details/reply/status/approval or rejection result; catchable clear errors for missing/invalid/disallowed actions; logs successful staff changes through `log_event` | T11, T12, X2, X3 |

Private helpers in `tickets.py` implement validation, PII masking before chat-summary cutting, monotonic timestamps, T7 duplicate lookup, T8 ticket attachment/notes, refund logging and safe triage fallback; private helpers in `customer_agent.py`/`api.py` extract current-turn tickets and apply the exact T9 suffix. No global data variables hold tickets, refunds, sessions or triage state.

## 5. Screens
No web or GUI screens; Feature 7 builds those later. The customer sees the existing JSON API and `/api/chat` reply gains the T9 ticket number, status and `Our team replies within 24 hours.` when a ticket is created or found; `GET /api/tickets` shows only the customer's own five public ticket fields. The staff terminal gains:
```
$ uv run python -m copilot.cli staff tickets
$ uv run python -m copilot.cli staff ticket T-0001
$ uv run python -m copilot.cli staff reply T-0001 "Your rider is on the way"
$ uv run python -m copilot.cli staff status T-0001 resolved
$ uv run python -m copilot.cli staff approve T-0001
$ uv run python -m copilot.cli staff reject T-0001 "reason"
```
`staff tickets` prints open tickets urgent first then oldest first; `staff ticket` prints all T2 fields including refund details, staff reply, internal note and chat summary; invalid/missing ticket or transition prints a clear error without changing data. Existing `chat`, `logs` and `rebuild-index` commands remain available; `chat` now shares the configured database.

## 6. Test plan
All tests are offline and use only fakes/local files: `FakeChatModel` (including optional scripted structured triage output), fixed search/store doubles where needed, real `Store`/`TicketDesk` with `tmp_path` SQLite files or `:memory:`, FastAPI `TestClient`, `tmp_path` logs and never Gemini/Pinecone/`.env`/real `logs/`. A shared autouse test fixture sets `DB_PATH` to a temporary `tmp_path` database for every test, old and new, so no test reads or writes the real `db/` folder. Tests set `desk.log_path` to a `tmp_path` file when they expect logs or leave it unset when checking that an unset desk writes no log; no test can write to the real `logs/` folder. Test names follow the criterion IDs (`T1-a` -> `test_T1a_...`). Three existing Feature 5 tests are updated in place to the spec's Feature 6 behavior and listed at the end.

| Test name | Checks criterion | Test file |
|---|---|---|
| test_T1a_ticket_and_refund_survive_reopen | T1-a | tests/test_tickets.py |
| test_T1b_ticket_numbers_continue_after_reopen | T1-b | tests/test_tickets.py |
| test_T2a_full_ticket_fields_and_masked_chat_summary | T2-a | tests/test_tickets.py |
| test_T2b_refund_ticket_stores_sku_amount_and_refund_reason | T2-b | tests/test_tickets.py |
| test_T2c_summary_limits_0_1_200_201 | T2-c | tests/test_tickets.py |
| test_T2d_chat_summary_masks_then_cuts_499_500_501 | T2-d | tests/test_tickets.py |
| test_T2e_any_ticket_with_refund_details_is_refund_ticket | T2-e | tests/test_tickets.py |
| test_T3a_all_allowed_status_changes_succeed | T3-a | tests/test_tickets.py |
| test_T3b_all_disallowed_status_changes_refused_without_log | T3-b | tests/test_tickets.py |
| test_T4a_not_found_ticket_created_by_assistant_normal_open | T4-a | tests/test_customer_agent.py |
| test_T4b_asked_for_human_ticket_normal_open | T4-b | tests/test_customer_agent.py |
| test_T4c_over_1000_refund_creates_refund_review_high_ticket | T4-c | tests/test_customer_agent.py |
| test_T4d_safety_reason_urgent_wins_over_legal_and_human | T4-d | tests/test_tickets.py |
| test_T4e_legal_reason_high_ticket | T4-e | tests/test_tickets.py |
| test_T4f_third_block_creates_one_chat_flagged_ticket | T4-f | tests/test_customer_agent.py |
| test_T4g_order_tool_error_creates_tool_error_ticket_immediately | T4-g | tests/test_api.py |
| test_T4h_help_center_down_creates_tool_error_ticket_http_200 | T4-h | tests/test_api.py |
| test_T4i_not_found_without_ticket_then_create_not_found | T4-i | tests/test_customer_agent.py |
| test_T4j_create_ticket_only_four_allowed_reasons | T4-j | tests/test_customer_agent.py |
| test_T5a_all_ten_person_phrases_mixed_case_and_spaces | T5-a | tests/test_tickets.py |
| test_T5b_safety_beats_legal_and_asked_for_human | T5-b | tests/test_tickets.py |
| test_T5c_handover_before_agent_even_when_assistant_fails | T5-c | tests/test_api.py |
| test_T6a_triage_fields_applied_and_higher_priority_kept | T6-a | tests/test_tickets.py |
| test_T6b_order_id_from_message_when_triage_misses_it | T6-b | tests/test_tickets.py |
| test_T6c_triage_error_keeps_ticket_with_defaults | T6-c | tests/test_tickets.py |
| test_T6d_triage_summary_119_120_121_capped_120 | T6-d | tests/test_tickets.py |
| test_T7a_second_handover_same_order_reuses_ticket_adds_note | T7-a | tests/test_tickets.py |
| test_T7b_open_refund_ticket_keeps_details_on_other_handover | T7-b | tests/test_tickets.py |
| test_T7c_resolved_or_closed_ticket_allows_new_number | T7-c | tests/test_tickets.py |
| test_T7d_safety_second_handover_raises_priority_urgent | T7-d | tests/test_tickets.py |
| test_T7e_open_status_meaning | T7-e | tests/test_tickets.py |
| test_T8a_small_fresh_refund_paid_520_no_ticket | T8-a | tests/test_customer_agent.py |
| test_T8b_exactly_1000_paid_automatically_boundary | T8-b | tests/test_customer_agent.py |
| test_T8c_1020_creates_refund_review_ticket_no_payment | T8-c | tests/test_customer_agent.py |
| test_T8d_out_for_delivery_refund_refused_no_ticket | T8-d | tests/test_customer_agent.py |
| test_T8e_day_8_refused_day_7_allowed | T8-e | tests/test_customer_agent.py |
| test_T8f_over_1000_refund_uses_no_number_until_staff | T8-f | tests/test_tickets.py |
| test_T8g_already_refunded_item_refused_again | T8-g | tests/test_customer_agent.py |
| test_T8h_refund_attaches_to_open_ticket_keeps_reason_status | T8-h | tests/test_tickets.py |
| test_T8i_other_item_open_refund_ticket_refuses_and_carries_ticket | T8-i | tests/test_customer_agent.py |
| test_T8j_same_item_request_again_follows_T7_note | T8-j | tests/test_customer_agent.py |
| test_T8k_safety_open_ticket_keeps_urgent_when_refund_attaches | T8-k | tests/test_tickets.py |
| test_T9a_new_ticket_reply_suffix_and_chat_ticket | T9-a | tests/test_customer_agent.py |
| test_T9b_second_handover_same_ticket_no_new_number | T9-b | tests/test_api.py |
| test_T10a_for_customer_only_five_fields_no_internal_note | T10-a | tests/test_tickets.py |
| test_T10b_other_customer_ticket_or_id_request_returns_only_own | T10-b | tests/test_api.py |
| test_T11a_open_tickets_urgent_then_oldest_excludes_resolved_closed | T11-a | tests/test_cli.py |
| test_T11b_staff_ticket_shows_all_t2_details_and_refund | T11-b | tests/test_cli.py |
| test_T11c_staff_reply_saves_sets_waiting_and_logs | T11-c | tests/test_cli.py |
| test_T11d_status_change_resolved_to_in_progress_and_closed_refused | T11-d | tests/test_cli.py |
| test_T11e_approve_refund_rechecks_pays_resolves_no_second | T11-e | tests/test_tickets.py |
| test_T11f_approve_day_8_fails_keeps_open_no_logs | T11-f | tests/test_tickets.py |
| test_T11g_reject_refund_saves_reply_resolves_no_payment | T11-g | tests/test_tickets.py |
| test_T11h_reject_empty_or_whitespace_reason_refused | T11-h | tests/test_tickets.py |
| test_T11i_reply_resolved_or_closed_refused_unchanged_no_log | T11-i | tests/test_cli.py |
| test_T11j_staff_approval_visible_to_running_backend_refuses_again | T11-j | tests/test_api.py |
| test_T11k_approve_or_reject_resolved_closed_refused_no_logs | T11-k | tests/test_tickets.py |
| test_T11l_approve_attached_refund_ticket_with_asked_reason | T11-l | tests/test_tickets.py |
| test_T11m_failed_approval_keeps_each_current_status | T11-m | tests/test_tickets.py |
| test_T12a_safety_handover_logs_escalated_and_ticket_created | T12-a | tests/test_api.py |
| test_T12b_staff_updates_log_ticket_updated_refused_no_log | T12-b | tests/test_cli.py |
| test_T12c_paid_and_refund_ticket_log_refund_paid_and_refund_ticket | T12-c | tests/test_tickets.py |
| test_T12d_logs_keep_phase1_format_customer_id_masked_summary | T12-d | tests/test_api.py |
| test_T12e_attached_refund_logs_ticket_updated_current_status_and_refund_ticket | T12-e | tests/test_tickets.py |
| test_T13a_chat_cannot_approve_refund_or_change_status | T13-a | tests/test_api.py |
| test_T13b_no_customer_approval_or_status_tool_or_endpoint | T13-b | tests/test_customer_agent.py |
| test_X2a_small_refund_auto_6500_ticket_needs_staff | X2-a | tests/test_customer_agent.py |
| test_X2b_staff_copilot_still_pauses_for_approval | X2-b | tests/test_tickets.py |
| test_X3a_ticket_and_refund_survive_reopen_and_numbering | X3-a | tests/test_tickets.py |
| test_X3b_refunded_line_still_refused_after_restart | X3-b | tests/test_tickets.py |
| test_X3c_staff_copilot_and_customer_share_once_only_refund | X3-c | tests/test_tickets.py |
| test_X4a_triage_runs_for_every_new_customer_ticket | X4-a | tests/test_tickets.py |
| test_X4b_triage_error_never_loses_not_found_ticket | X4-b | tests/test_tickets.py |
| test_A4_eligible_refund_follows_T8 (was test_A4_eligible_refund_refused_until_feature6) | Feature 5 replacement for A4/T8 | tests/test_customer_agent.py |
| test_A11a_help_center_error_creates_tool_error_ticket (was test_A11a_help_center_error_200_apology_ticket_offer) | Feature 5 replacement for A11-a/T4-h | tests/test_api.py |
| test_A11b_tool_exception_creates_tool_error_ticket_and_logs_error (was test_A11b_tool_exception_200_apology_logs_error) | Feature 5 replacement for A11-b/T4-g | tests/test_api.py |

## 7. Risks
- **Stale shared state:** A running Store could keep old refunded lines/counters and pay a staff-approved item twice; short-lived SQLite connections, transactional number allocation and fresh reads are required and verified by T11-j and X3-c.
- **Number reuse or lost tickets:** Validation and duplicate/refusal checks must happen before allocating counters; tests T1-b, T2-c, T8-f, T8-g and T11-f check no number or ticket is consumed on refusal.
- **SQLite concurrency:** Staff desk, customer backend and Phase 1 copilot can touch the same file; use per-operation connections with busy timeout/transactions, no long-lived write locks and no writes to real `logs/` or `db/` in tests (`tmp_path` only).
- **Triage failure or model interference:** Mandatory triage must call the supplied model without creating one, must cap normal summaries at 120 and fall back on any exception/unusable output; `chat_flagged` tickets still run triage but keep fixed category `other` and summary `Chat blocked 3 times`, allowing only priority or order ID changes; tests use scripted structured fakes and T6-c/X4-a/X4-b cover these rules.
- **Wrong handover/error timing:** Detection must run before the assistant in the API and `tool_error` must be created immediately for help/tool failures, while `not_found` is only created through `create_ticket` after a no-error not-found search; tests T4-a/g/h/i and T5-c cover both sides.
- **Identity and privacy leaks:** Customer ID must come only from `runtime.context`/token; `for_customer` must return only five public fields and internal notes/chat summaries/other customers' tickets must never leak in chat or API; T10/T13 tests and existing A3/A7 tests guard this.
- **PII and log leakage:** Chat summaries must be masked before cutting to 500, logs must be masked at every depth, and tokens/keys must never enter log lines or replies; T2-d/T12-d and existing A12 tests verify boundaries and masking.
- **Phase 1 regression:** `Store` without `db_path`, staff copilot HITL approval (X2-b/G8), existing middleware defaults and log summary counts must remain unchanged; run the full existing suite after every task.
- **Feature 5 test drift:** Only the three spec-named Feature 5 tests change (eligible refund and help/tool error); the remaining Feature 5 tests and fake desk usage must stay green, and existing `_FakeDesk` doubles must not need new methods for paths they do not exercise.
- **Logging seam:** `TicketDesk` keeps the documented constructor and has no default log file; its `log_path` starts unset and writes no log until `create_app`, `build_customer_agent` or the CLI sets it to its own `log_path`. Direct tests set `desk.log_path` to `tmp_path` or leave it unset and assert no write, so no test can touch the real `logs/` folder; production wiring uses the documented `logs/copilot.jsonl` without logging secrets.
