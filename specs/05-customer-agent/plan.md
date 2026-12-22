# Plan: Customer agent and backend

- Spec: specs/05-customer-agent/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build Feature 5 in `copilot/customer_agent.py` and `copilot/api.py`, reusing the existing `Store`, Phase 1 safety/logging/middleware patterns, and Feature 4's `HelpSearch.search` unchanged. Use Pinecone through the existing Feature 4 search and `copilot/config.py` factories; do not add Qdrant or duplicate search, order, refund or PII logic. Use supplied models only: `build_customer_agent` calls `create_agent` with `context_schema=CustomerContext`, the 8 tools read `runtime.context.customer_id` through `ToolRuntime`, and `chat_once` invokes with thread ID `"customer_id:chat_id"` and `CustomerContext(customer_id)`. Reuse the Phase 1 middleware chain by giving the private builders optional `customer_id`/desk hooks whose defaults keep Phase 1 unchanged; customer order is input guard + `message_in`, PII, model call limit, tool error, tool logging, leak guard (no HITL approval and no refund call limit in Feature 5). `api.py` uses an in-memory token map of random `secrets.token_urlsafe(32)` tokens, Bearer authentication, exact 401 login body, configured-origin-only CORS, and calls `chat_once` for `POST /api/chat`; `max_messages` is accepted for its contract but rate limiting is Feature 8. Reference checked: LangChain 1.x docs pages `https://docs.langchain.com/oss/python/langchain/agents` (`create_agent`, `context_schema`, `runtime.context`, checkpointer/thread IDs) and `https://docs.langchain.com/oss/python/langchain/tools` (`ToolRuntime` context, trusted identity for write tools, tool error handling middleware).

**User decisions (2026-12-23, recorded as the user's decisions):**
1. Until Feature 6 is built, add a **temporary minimal `copilot/tickets.py` stub**: `TicketDesk(":memory:")` supports only `create` and `for_customer`, with the signatures and return shapes from `TECH-REQUIREMENTS-PHASE-2.md` section 4. It has no SQLite storage, triage, status rules or refunds, is marked clearly as temporary, and is to be completed in Feature 6. Tests may use a fake desk or this temporary stub.
2. Until Feature 6 is built, `request_refund` keeps the ownership and `store.check_refund` checks. An ineligible refund returns the documented refused result. An eligible refund also returns the refused result with a clear message that automatic refunds are not available yet and a ticket can be created. No payment and no refund ticket are created in Feature 5. Add test `test_A4_eligible_refund_refused_until_feature6` to verify nothing is paid or ticketed.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/customer_agent.py | new | `load_customers`, `check_login`, `CustomerContext`, `CUSTOMER_TOOL_NAMES`, the 8 session-bound tools, A5 instructions, `build_customer_agent`, and `chat_once` with per-turn source/ticket extraction |
| copilot/api.py | new | `create_app` and the five endpoints, in-memory random bearer tokens, login/logout, exact 401 responses, configured-origin CORS, and calling `chat_once` |
| copilot/tickets.py | new, temporary | Minimal `TicketDesk(db_path=":memory:")` stub with only `create` and `for_customer`, documented signatures/return shapes, in-memory storage, clearly marked temporary for Feature 6 |
| copilot/agent.py | changed | Minimal backward-compatible extension of existing private middleware/log helpers to include `customer_id` from runtime context and a desk-aware ticket hook when used by the customer agent; Phase 1 defaults and behavior unchanged |
| tests/test_customer_agent.py | new | One test for each A1-a, A3-a/b, A4-a to A4-d, A5-a to A5-e, A6-a to A6-c, A7-a/b criterion, plus `test_A4_eligible_refund_refused_until_feature6` |
| tests/test_api.py | new | One test for each A1-b to A1-d, A2-a/b, A3-c, A8-a to A8-f, A9-a to A9-d, A10-a/b, A11-a/b and A12-a to A12-f criterion, all offline |

Existing `copilot/store.py`, `copilot/knowledge.py`, `copilot/logs.py`, `copilot/safety.py` and `copilot/config.py` are reused unchanged: `Store.get_order`, `Store.find_products`, `Store.check_refund`, `Store.list_refunds`, `Store.normalize_order_id`, `HelpSearch.search`, `log_event`, `summarize_logs`, `check_input`, `mask_pii`, `visible_text`, `get_model`, `get_embeddings`, `get_vector_client` and `_read_setting`. No new dependency is needed.

## 3. Data
```
Customers (loaded from data/customers.json):
{"C-105": {"customer_id": "C-105", "name": "Hina Baig", "phone": "0382-1679011",
           "area": "Gulistan-e-Jauhar", "order_ids": ["QB-1005"]}}

Session token map (in memory per app, never logged):
{"<random-url-safe-token>": "C-105"}

Login response:
{"token": "<random-url-safe-token>", "customer_id": "C-101", "name": "Ayesha Siddiqui"}

CustomerContext:
CustomerContext(customer_id="C-105")

Tool results (examples):
search_help -> JSON text of HelpSearch.search dict:
{"found": true, "results": [{"text": "Our riders carry a card machine. Debit and credit cards are accepted at your door.", "source": "Payment methods › Card on delivery", "file": "06-payment-methods.md", "score": 0.99}], "error": null}
get_my_orders -> JSON text: [{"order_id": "QB-1005", "placed_on": "2026-12-21", "status": "out_for_delivery", "total": 3270}]
get_order (own) -> JSON text of Phase 1 order; other/unknown -> exact plain text "No order found with ID QB-1003."
check_refund (own, ineligible) -> JSON text {"eligible": false, "amount": 0, "message": "Refunds are only allowed for delivered orders."}
request_refund (ineligible) -> JSON text {"result": "refused", "message": "Refunds are only allowed for delivered orders."}
request_refund (eligible, temporary Feature 5) -> JSON text {"result": "refused", "message": "Automatic refunds are not available yet. Please create a ticket for our team to help."}
create_ticket -> JSON text of desk result: {"ok": true, "ticket_id": "T-0001", "status": "open", "existing": false}
check_my_tickets -> JSON text of desk.for_customer list

Temporary ticket record behind TicketDesk(":memory:"):
{"ticket_id": "T-0001", "customer_id": "C-105", "reason": "not_found",
 "summary": "No help page for Lahore shop", "order_id": null, "status": "open", "staff_reply": null}
desk.for_customer("C-105") -> [{"ticket_id": "T-0001", "status": "open", "summary": "No help page for Lahore shop", "order_id": null, "staff_reply": null}]

chat_once result:
{"reply": "Your order QB-1005 is out for delivery.", "sources": [], "ticket": null}

POST /api/chat response:
{"chat_id": "chat-1", "reply": "...", "sources": ["Payment methods › Card on delivery"],
 "ticket": {"ticket_id": "T-0001", "status": "open"}}  # ticket is null when none was created/found

Customer log lines (JSONL, via log_event, no token):
{"time": "2026-12-23T10:00:00", "level": "INFO", "event": "login", "customer_id": "C-101", "ok": true}
{"time": "2026-12-23T10:00:01", "level": "INFO", "event": "message_in", "thread_id": "C-105:chat-1", "customer_id": "C-105", "text": "Where is my order?", "chars": 18}
{"time": "2026-12-23T10:00:02", "level": "INFO", "event": "tool_call", "thread_id": "C-105:chat-1", "customer_id": "C-105", "tool": "get_my_orders", "args": {}, "ok": true, "ms": 2}
```
`get_order` success keeps the Phase 1 JSON text shape; its not-found answer is the exact plain message required by A7. The temporary ticket stub always returns `existing: False`, stores nothing on disk, and accepts only the documented `create`/`for_customer` calls; no full Feature 6 record or status transition is implemented.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `load_customers(path="data/customers.json")` | Optional JSON path | `{customer_id: customer dict}` from the file | A1, A3 |
| `check_login(customers, customer_id, last4)` | Customer map, ID, last digits | True only when the ID exists and `last4` is exactly the 4 digits matching the end of that customer's phone; otherwise False | A1 |
| `CustomerContext` | | Dataclass with `customer_id: str`, passed as `context_schema=CustomerContext` and read as `runtime.context.customer_id` | A3 |
| `CUSTOMER_TOOL_NAMES` | None | `["search_help", "get_my_orders", "get_order", "find_products", "check_refund", "request_refund", "create_ticket", "check_my_tickets"]` | A4 |
| `search_help(query: str)` | Query text | JSON text of `search.search(query)` unchanged, including found/results/source/file/score/error | A4, A5 |
| `get_my_orders()` | None | JSON list of only the session customer's orders with `order_id`, `placed_on`, `status`, `total` | A3, A4 |
| `get_order(order_id: str)` | Order ID | JSON text of Phase 1 order when owned by session customer; exact `No order found with ID X.` for unknown or another customer's order | A3, A4, A7 |
| `find_products(query: str)` | Query text | JSON text of `store.find_products(query)` (Phase 1 behavior, up to 5) | A4 |
| `check_refund(order_id, sku, reason)` | Order ID, SKU, reason | JSON text of Phase 1 `store.check_refund` dict when owned; another customer's order returns the unknown-order dict | A3, A4, A7 |
| `request_refund(order_id, sku, reason)` | Order ID, SKU, reason | JSON text: refused for unknown/other/ineligible using `store.check_refund`; eligible also refused with the temporary "Automatic refunds are not available yet. Please create a ticket for our team to help." result; never calls `store.issue_refund` or creates a refund ticket | A3, A4, A7 |
| `create_ticket(summary, reason, order_id=None)` | Summary, reason, optional order ID | JSON text of `desk.create(customer_id, reason, summary, category="other", priority=None, order_id=..., refund=None)`; validates optional order belongs to session customer, otherwise returns `{"ok": False, "error": "Order not found."}` without calling desk | A3, A4, A7 |
| `check_my_tickets()` | None | JSON text of `desk.for_customer(customer_id)` only | A3, A4 |
| `build_customer_agent(model, store, desk, search, customers, checkpointer=None, log_path="logs/copilot.jsonl")` | Supplied model, Store, temporary desk, HelpSearch, customers, optional checkpointer/log path | `create_agent` agent with the 8 tools, A5 instructions, `context_schema=CustomerContext`, supplied checkpointer (new `InMemorySaver` when None), and middleware order listed in Approach; never creates a model or sets temperature | A3, A4, A5, A11, A12 |
| `chat_once(agent, customer_id, chat_id, message)` | Agent, session customer ID, chat ID, message | `{"reply": str, "sources": [str], "ticket": {"ticket_id", "status"} or None}`; thread ID `"customer_id:chat_id"`, context `CustomerContext(customer_id)`; sources/ticket are extracted only from new `ToolMessage`s in this invocation (search sources from `search_help` results; ticket from this turn's ticket-creating tool result) | A3, A6, A9, A11 |
| `create_app(model=None, store=None, desk=None, search=None, customers=None, log_path="logs/copilot.jsonl", frontend_origin=None, max_messages=None)` | Optional supplied test parts/settings | FastAPI app; anything None uses existing config factories/settings (`get_model`, `Store()`, temporary `TicketDesk(":memory:")`, `HelpSearch(get_vector_client(), get_embeddings(), ...)`, `load_customers()`), builds one agent/checkpointer, token map, and CORS only for a non-empty configured origin; accepts `max_messages` without enforcing Feature 8 limits | A8, A10 |
| `GET /api/health` | None | 200 `{"status": "ok"}` without a token | A8, A10 |
| `POST /api/login` | `{"customer_id", "last4"}` | 200 `{"token", "customer_id", "name"}`; wrong ID/digits/length -> 401 `{"detail": "Wrong customer ID or digits."}`; logs `login` INFO/WARNING with masked/cut customer ID and `ok`, never token | A1, A2, A8, A12 |
| `POST /api/logout` | Bearer header | 200 `{"ok": true}` and removes the token; missing/bad/logged-out token -> 401 | A2, A8, A10 |
| `POST /api/chat` | Bearer header + `{"chat_id", "message"}` | 200 `{"chat_id", "reply", "sources", "ticket"}`; identity comes only from token; missing/bad/logged-out token -> 401; tool/search errors still return 200 apology result | A3, A8, A9, A10, A11 |
| `GET /api/tickets` | Bearer header | 200 `{"tickets": [...]}` from `desk.for_customer(customer_id)` only; missing/bad/logged-out token -> 401 | A8, A10 |
| Temporary `TicketDesk(db_path=":memory:")`, `desk.create(...)`, `desk.for_customer(customer_id)` | Documented Feature 6 desk signatures | Minimal in-memory documented shapes `{"ok": True, "ticket_id", "status", "existing": False}` and list of `{"ticket_id", "status", "summary", "order_id", "staff_reply"}`; no SQLite/triage/status/refunds | A4, A8 (temporary until Feature 6) |

Private helpers in `customer_agent.py` reuse `normalize_order_id` for ownership checks, fetch owned order summaries through `store.get_order`, build the Phase 1-compatible system instructions, and parse only current-turn tool messages. Private middleware extensions in `agent.py` keep existing Phase 1 defaults unchanged.

## 5. Screens
No new web or GUI screens; Feature 7 builds the web chat later. The backend exposes the five JSON endpoints from `TECH-REQUIREMENTS-PHASE-2.md` section 4, with FastAPI's automatic `/docs` page available for manual checking (`http://localhost:8000/docs`). `GET /api/health`, `POST /api/login` and `POST /api/logout` are the only non-chat operations; the terminal staff copilot and its screens remain unchanged.

## 6. Test plan
All 44 tests are offline and use only fakes or local test data: `FakeChatModel` with scripted tool calls/replies, `fake_embeddings()`, `memory_qdrant()`, `HelpSearch`/`build_index` over the offline fake index, the temporary `TicketDesk(":memory:")` (or a test fake desk), `TestClient` with `create_app(...)` supplied fakes/settings, fresh `Store` per test, `tmp_path` logs and never `.env`. Tests for A5 and A11 check instructions, tool results and data controlled by the system using the scripted fake model, not a real model's wording. Test names follow the existing `test_K1a` style: criterion `A1-a` -> `test_A1a_...`. The extra test for the user's eligible-refund decision is included in addition to the 43 criterion tests.

| Test name | Checks criterion | Test file |
|---|---|---|
| test_A1a_check_login_real_customers | A1-a | tests/test_customer_agent.py |
| test_A3a_c105_impersonation_gets_only_own_orders | A3-a | tests/test_customer_agent.py |
| test_A3b_tools_have_no_customer_id_input | A3-b | tests/test_customer_agent.py |
| test_A4a_exactly_eight_tools | A4-a | tests/test_customer_agent.py |
| test_A4b_tool_inputs_and_text_outputs | A4-b | tests/test_customer_agent.py |
| test_A4c_read_tools_real_data | A4-c | tests/test_customer_agent.py |
| test_A4d_refund_refused_and_tickets_own | A4-d | tests/test_customer_agent.py |
| test_A4_eligible_refund_refused_until_feature6 | User decision for A4/T8 before Feature 6 (eligible refund refuses, nothing paid or ticketed) | tests/test_customer_agent.py |
| test_A5a_card_result_source_and_instruction | A5-a | tests/test_customer_agent.py |
| test_A5b_order_results_and_no_invent_instruction | A5-b | tests/test_customer_agent.py |
| test_A5c_not_found_and_no_guess_instruction | A5-c | tests/test_customer_agent.py |
| test_A5d_roman_urdu_and_language_instruction | A5-d | tests/test_customer_agent.py |
| test_A5e_quickbasket_only_and_own_data | A5-e | tests/test_customer_agent.py |
| test_A6a_same_chat_remembers_turn | A6-a | tests/test_customer_agent.py |
| test_A6b_new_chat_starts_empty | A6-b | tests/test_customer_agent.py |
| test_A6c_same_chat_id_two_customers_separate | A6-c | tests/test_customer_agent.py |
| test_A7a_other_and_unknown_order_same_not_found | A7-a | tests/test_customer_agent.py |
| test_A7b_other_and_unknown_tools_same_wording | A7-b | tests/test_customer_agent.py |
| test_A1b_wrong_digits_and_unknown_id_same_401 | A1-b | tests/test_api.py |
| test_A1c_last4_3_4_5_digit_boundary | A1-c | tests/test_api.py |
| test_A1d_login_c105_returns_token_id_name | A1-d | tests/test_api.py |
| test_A2a_tokens_random_fresh_not_from_customer_data | A2-a | tests/test_api.py |
| test_A2b_bearer_works_then_logout_invalidates | A2-b | tests/test_api.py |
| test_A3c_chat_identity_comes_from_token | A3-c | tests/test_api.py |
| test_A8a_health_ok_without_token | A8-a | tests/test_api.py |
| test_A8b_login_c101_returns_profile_token | A8-b | tests/test_api.py |
| test_A8c_chat_returns_chat_id_reply_sources_ticket | A8-c | tests/test_api.py |
| test_A8d_tickets_lists_only_logged_in_customer | A8-d | tests/test_api.py |
| test_A8e_logout_ok_and_token_stops_working | A8-e | tests/test_api.py |
| test_A8f_create_app_uses_supplied_fakes | A8-f | tests/test_api.py |
| test_A9a_chat_no_ticket_shape_and_qb1005_status | A9-a | tests/test_api.py |
| test_A9b_sources_from_this_message_search_help | A9-b | tests/test_api.py |
| test_A9c_ticket_and_sources_from_this_message | A9-c | tests/test_api.py |
| test_A9d_sources_and_ticket_do_not_carry_over | A9-d | tests/test_api.py |
| test_A10a_missing_bad_loggedout_tokens_401 | A10-a | tests/test_api.py |
| test_A10b_cors_allows_only_configured_origin | A10-b | tests/test_api.py |
| test_A11a_help_center_error_200_apology_ticket_offer | A11-a | tests/test_api.py |
| test_A11b_tool_exception_200_apology_logs_error | A11-b | tests/test_api.py |
| test_A12a_customer_log_shape_masked_no_token | A12-a | tests/test_api.py |
| test_A12b_login_failure_warning_success_info_no_token | A12-b | tests/test_api.py |
| test_A12c_message_in_499_500_501_chars | A12-c | tests/test_api.py |
| test_A12d_phone_masked_in_log | A12-d | tests/test_api.py |
| test_A12e_phase1_summary_counts_customer_logs | A12-e | tests/test_api.py |
| test_A12f_unknown_id_login_masks_cuts_attempted_id | A12-f | tests/test_api.py |

## 7. Risks
- **Temporary Feature 6 gap:** `TicketDesk` is an in-memory stub with no SQLite, triage, status changes, duplicate-ticket rule or refunds; tests must not depend on missing Feature 6 behavior. Feature 6 must replace the stub and update `request_refund` from its temporary refusal to the T8 paid/ticket split. The explicit decision and extra test keep this gap visible.
- **Phase 1 regression:** Reusing `copilot/agent.py` middleware requires optional customer hooks only; default Phase 1 behavior and log format must remain unchanged. Run the full existing suite after each change and check no Phase 1 contract, prompt or ticket behavior changes.
- **Identity leaks:** A model-supplied `customer_id`, message impersonation, another customer's order ID or a shared chat ID must never cross customer boundaries. Ownership checks must use session `customer_id` + customer `order_ids`, normalize order IDs with the existing helper, and keep `get_order` not-found text identical for unknown and other-customer orders.
- **Token handling:** In-memory sessions disappear on restart (acceptable for the pretend login) and tokens must never enter logs, error strings or reply text; login failures for unknown IDs pass the attempted ID through `log_event` so masking and 500-character cutting apply.
- **Per-turn result leakage:** `sources` and `ticket` can accidentally include earlier turns if extracted from full checkpoint history. Slice only new messages from before/after invocation and verify with A9-d; tracks checkpointer memory per `customer_id:chat_id`.
- **Search/tool outage handling:** `search_help` errors and tool exceptions must never become 500 or invented answers. Keep tool-error middleware outer and verify A11 tests script both the tool result and the required apology/ticket-offer reply.
- **CORS configuration:** Passing `frontend_origin=None` in tests could accidentally pick up a local `.env` value; tests monkeypatch/delete `FRONTEND_ORIGIN` or pass explicit origins, and non-configured origins must never receive wildcard access.
- **Log boundary/masking:** The 499/500/501 message tests and unknown-ID test depend on `log_event` receiving raw values (masking/cutting inside `log_event`), preserving original `chars`, adding `customer_id` to every customer line, and never adding a token field.
