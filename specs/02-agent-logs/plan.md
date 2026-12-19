# Plan: Support chat agent and logs

- Spec: specs/02-agent-logs/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Feature 2 adds three modules and changes no store or safety code. `copilot/logs.py` owns the JSONL file: `log_event` masks and cuts every text and appends one line; `summarize_logs` counts the 8 keys. `copilot/agent.py` builds the 5 tools per store (closures, no global data), the system prompt from `data/policies.md` + `store.today` + the R25 rules, and `build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl")`. **`build_agent` never creates a model; it always uses the `model` passed in.** `copilot/cli.py` runs the terminal chat and the logs view.

One chat turn: the chat logs `message_in`, runs the agent with `config={"configurable": {"thread_id": ...}}`, shows each tool step as it arrives, prints the final reply once at the end, then logs `message_out`. `new` makes a new `uuid4().hex` thread ID; `exit` stops. The checkpointer keeps each chat's messages in memory, so a new thread starts empty.

**Middleware order** passed to `create_agent` (first = outermost):
1. **Tool error wrapper** — catches every exception from a tool call, logs `error` with `where` and `error`, and returns a short failure message to the model so it can apologise and offer a ticket. The run continues and the chat never crashes (R28).
2. **Tool logging wrapper** (`wrap_tool_call`) — masks `args`, starts a `perf_counter`, calls the next handler, and in `finally` logs `tool_call` with `tool`, `args`, `ok` and `ms`. On an exception it logs `ok` false and re-raises, so wrapper 1 catches it (L3, L5, R28-c).
3. **The tool function**, which calls the same-named store method.

This order matters: the logger must see the exception to write `ok` false, and the error catcher must be outside it so the chat never crashes. If the catcher were inside, the logger would see a normal result and write `ok` true.

The chat, not the tool middleware, logs `message_in` and `message_out`, because it owns the turn and the final reply; that logs each message exactly once. Feature 3 will add its own middleware around this stack later; nothing here blocks, approves or limits.

Tests use `tests/fakes.py`: `FakeChatModel(replies=[{"tool": "get_order", "args": {"order_id": "QB-1001"}}, "reply"])` scripts one tool call and the next reply, `model.received` records every message list for R26, and `bind_tools` records the tool names. It already calls tools inside `create_agent` (proved by `test_setup.py`), so no extension is planned; extend it only if that stops working, and never change a test assertion to fit the fake. No test uses the network or `.env`; R29-a sets `MODEL` with `monkeypatch`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/logs.py` | New | `log_event` (JSONL append, folder, masking, 500/200 cut, `chars`) and `summarize_logs` (8 counts). |
| `copilot/agent.py` | New | `TOOL_NAMES`, the 5 tools, the system prompt, the middleware and `build_agent`. |
| `copilot/cli.py` | New | `chat`, `logs` and `logs --last N`; thread IDs, `new`/`exit`, tool steps, reply once. |
| `copilot/config.py` | Unchanged | `get_model()` and `store_today()` already read settings; R29 checks only. |
| `copilot/store.py` | Unchanged | Feature 1 store methods the tools call. |
| `copilot/safety.py` | Unchanged | `mask_pii` used by `log_event`. |
| `tests/test_logs.py` | New | L1 to L8 tests, including the `logs` command tests. |
| `tests/test_agent.py` | New | R24 to R29 tests, including the `chat` command tests. |
| `tests/fakes.py` | Unchanged (extend only if needed) | Scripted fake model; already works with `create_agent`. |

## 3. Data
One log line per event, appended to `logs/copilot.jsonl` (or the `log_path` given). Example:

```json
{"time": "2026-12-21T14:05:09", "level": "INFO", "event": "tool_call", "thread_id": "chat-1", "tool": "get_order", "args": {"order_id": "QB-1001"}, "ok": true, "ms": 12}
```

Chat state lives only in the checkpointer, keyed by `thread_id`; one example message list:

```text
[HumanMessage("Where is my order QB-1001?"), AIMessage(tool_calls=[get_order(QB-1001)]), ToolMessage("{...}"), AIMessage("Your order QB-1001 was delivered on 2026-12-20.")]
```

No new data files. Orders, products, tickets and refunds stay in `Store` (Feature 1). Nothing is saved after the program closes.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `log_event(path, event, level="INFO", **fields)` | file path, event name, level, details | the written dict | L1 to L6 |
| `summarize_logs(path)` | file path | dict with exactly the 8 counts | L7 |
| `TOOL_NAMES` | none | `["get_order", "find_products", "check_refund", "issue_refund", "create_ticket"]` | R24 |
| `build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl")` | model (never created here), store, optional checkpointer, log path | the agent from `create_agent` | R24 to R26, R28, L3, L5 |
| `get_order(order_id)` | `order_id: str` | order text, or not found | R24 |
| `find_products(query)` | `query: str` | up to 5 products as text | R24 |
| `check_refund(order_id, sku, reason)` | 3 strings | eligible, amount, message as text | R24 |
| `issue_refund(order_id, sku, reason)` | 3 strings | refund number and amount, or error text | R24 |
| `create_ticket(summary, category, priority, order_id=None)` | 3 strings + optional order ID | ticket number, or error text | R24 |
| `chat` command | terminal input | tool steps and the reply | R27 |
| `logs` command / `logs --last N` | log path, N | summary / readable last lines | L8 |

Private helpers (not part of the contract): `_build_tools(store)`, `_system_prompt(store)`, `_tool_error_middleware(log_path)`, `_tool_logging_middleware(log_path)`, `_chat_loop(model, store, ...)`, `_print_summary(path)`, `_print_last(path, n)`.

## 5. Screens
Terminal chat (`uv run python -m copilot.cli chat`):

```text
you> Where is my order QB-1001?
[tool] get_order({"order_id": "QB-1001"}) ok 12 ms
copilot> Your order QB-1001 was delivered on 2026-12-20.
you> new
(new chat)
you> exit
```

Terminal logs (`uv run python -m copilot.cli logs`): the 8 counts with labels. `logs --last 20`: the last 20 lines in write order, oldest first, each readable, for example:

```text
2026-12-21T14:05:09 INFO  message_in  thread=chat-1 text=Where is my order QB-1001?
2026-12-21T14:05:10 INFO  message_out thread=chat-1 text=Your order QB-1001 was delivered on 2026-12-20.
```

## 6. Test plan
Every criterion has its own test, named with its ID, plus one extra chat-level test for L3-a/L3-b (`test_L3ab_one_chat_turn_logs_one_message_in_and_out`, in test_agent.py). `pytest.mark.parametrize` is used inside a test when one criterion has several cases (for example R24-b over the 5 tools); it never merges two criteria. No test calls the real model or needs `.env`.

| Test name | Checks criterion | Test file |
|---|---|---|
| `test_R24a_exactly_five_tools_in_order` | R24-a: 5 tools, exact order | test_agent.py |
| `test_R24b_exact_tool_inputs` | R24-b: exact inputs per tool | test_agent.py |
| `test_R24c_get_order_masks_and_not_found` | R24-c: `#qb1001` → QB-1001, `0300-*****67`, 3020; QB-9999 not found | test_agent.py |
| `test_R24d_find_products_milk_and_blank` | R24-d: `milk` → F-102 only; blank → none | test_agent.py |
| `test_R24e_check_refund_eligible_and_not` | R24-e: QB-1003/E-401 6500; QB-1005/F-101 0 | test_agent.py |
| `test_R24f_issue_refund_number_and_refusal` | R24-f: RF-0001/520; QB-1005 refused | test_agent.py |
| `test_R24g_create_ticket_number_and_bad_order` | R24-g: T-0001; QB-9999 error | test_agent.py |
| `test_R24h_tool_docstrings` | R24-h: every docstring; `order_id` optional | test_agent.py |
| `test_R25a_whole_policies_text_in_prompt` | R25-a: whole `data/policies.md` text | test_agent.py |
| `test_R25b_policy_facts_in_prompt` | R25-b: delivery, fees, statuses, 3–5 days, 24 hours | test_agent.py |
| `test_R25c_today_date_in_prompt` | R25-c: 2026-12-21 and 2026-12-22 | test_agent.py |
| `test_R25d_tool_and_check_rules_in_prompt` | R25-d: tool for every fact; check before promise | test_agent.py |
| `test_R25e_language_and_ticket_rules_in_prompt` | R25-e: languages, QuickBasket only, ticket | test_agent.py |
| `test_R25f_exact_refund_reasons_in_prompt` | R25-f: the 6 exact reason words | test_agent.py |
| `test_R25g_ticket_categories_and_priorities_in_prompt` | R25-g: 6 categories, 4 priorities | test_agent.py |
| `test_R25h_cancel_order_creates_ticket` | R25-h: QB-1006 cancel → ticket (fake model scripts `create_ticket`) | test_agent.py |
| `test_R26a_same_chat_keeps_messages` | R26-a: both messages kept | test_agent.py |
| `test_R26b_new_chat_sees_nothing` | R26-b: chat B sees nothing from A | test_agent.py |
| `test_R26c_tool_result_stays_in_chat` | R26-c: earlier `get_order` result kept | test_agent.py |
| `test_R26d_new_starts_fresh_chat` | R26-d: `new` → new ID, empty memory | test_agent.py |
| `test_R27a_chat_shows_tool_step_before_reply` | R27-a: `get_order` step before the reply | test_agent.py |
| `test_R27b_reply_printed_once_at_end` | R27-b: reply once, after the run | test_agent.py |
| `test_R27c_two_tool_steps_in_order` | R27-c: two steps in run order | test_agent.py |
| `test_R27d_new_command_ignores_case` | R27-d: `new` / `  NEW  ` | test_agent.py |
| `test_R27e_exit_command_ignores_case` | R27-e: `exit` / `  EXIT  ` | test_agent.py |
| `test_R28a_broken_get_order_apology_and_ticket_offer` | R28-a: apology, ticket offer, next message | test_agent.py |
| `test_R28b_broken_create_ticket_apology` | R28-b: no traceback, chat continues | test_agent.py |
| `test_R28c_broken_tool_logs_ok_false_and_error` | R28-c: `ok` false + `error` line | test_agent.py |
| `test_R28d_normal_refusal_is_not_a_crash` | R28-d: H-301 not on QB-1001 → 0, no crash | test_agent.py |
| `test_R28e_next_message_works_after_error` | R28-e: QB-1003 answered after an error | test_agent.py |
| `test_R29a_model_name_comes_from_settings` | R29-a: `MODEL` via `monkeypatch`, no `.env` | test_agent.py |
| `test_R29b_no_model_name_or_key_in_copilot_code` | R29-b: the 4 files contain no model name/key | test_agent.py |
| `test_R29c_missing_model_stops_with_message` | R29-c: names `MODEL` | test_agent.py |
| `test_R29d_missing_key_stops_with_message` | R29-d: names `GOOGLE_API_KEY`, no value | test_agent.py |
| `test_R29e_key_never_in_terminal_or_log` | R29-e: full turn, key absent | test_agent.py |
| `test_L1a_three_events_three_json_lines` | L1-a: 3 lines, each JSON | test_logs.py |
| `test_L1b_missing_folder_is_created` | L1-b: folder created | test_logs.py |
| `test_L1c_append_keeps_old_lines` | L1-c: old lines unchanged | test_logs.py |
| `test_L2a_line_has_time_level_event_thread` | L2-a: full line shape, `3f2a9c1e` | test_logs.py |
| `test_L2b_default_level_and_no_thread` | L2-b: default `INFO`; no `thread_id` | test_logs.py |
| `test_L2c_only_documented_levels_and_events` | L2-c: 3 levels, 8 events | test_logs.py |
| `test_L3a_message_in_is_info` | L3-a: `message_in` INFO | test_logs.py |
| `test_L3b_message_out_is_info` | L3-b: `message_out` INFO | test_logs.py |
| `test_L3ab_one_chat_turn_logs_one_message_in_and_out` | L3-a / L3-b through the chat: exactly one `message_in` and one `message_out` per turn | test_agent.py |
| `test_L3c_tool_call_is_info` | L3-c: `tool_call` INFO (12 ms via clock patch) | test_logs.py |
| `test_L3d_approval_is_info` | L3-d: `approval` INFO | test_logs.py |
| `test_L3e_guardrail_blocked_is_warning` | L3-e: `guardrail_blocked` WARNING (format only, via `log_event`) | test_logs.py |
| `test_L3f_prompt_leak_blocked_is_warning` | L3-f: `prompt_leak_blocked` WARNING (format only, via `log_event`) | test_logs.py |
| `test_L3g_chat_flagged_is_warning` | L3-g: `chat_flagged` WARNING, `ticket_id` (format only, via `log_event`) | test_logs.py |
| `test_L3h_error_is_error` | L3-h: `error` ERROR | test_logs.py |
| `test_L4a_message_in_masks_phone` | L4-a: `[PHONE]`, `chars` 37 | test_logs.py |
| `test_L4b_tool_args_mask_phone` | L4-b: phone in args → `[PHONE]` | test_logs.py |
| `test_L4c_nested_values_are_masked` | L4-c: email and CNIC at every depth | test_logs.py |
| `test_L4d_499_chars_unchanged` | L4-d: 499 / 499 | test_logs.py |
| `test_L4e_500_chars_unchanged` | L4-e: 500 / 500 | test_logs.py |
| `test_L4f_501_chars_cut_to_500` | L4-f: 500 / 501 | test_logs.py |
| `test_L4g_api_key_never_logged` | L4-g: full turn, `test-key-not-real` absent | test_agent.py |
| `test_L4h_guardrail_text_cut_to_200` | L4-h: 250 → 200 (format only, via `log_event`) | test_logs.py |
| `test_L5a_tool_call_success_fields` | L5-a: `tool`, `args`, `ok` true, `ms` 12 | test_agent.py |
| `test_L5b_tool_call_error_ok_false` | L5-b: `ok` false on a raised error | test_agent.py |
| `test_L5c_refusal_is_ok_true` | L5-c: refused refund is `ok` true | test_agent.py |
| `test_L5d_ms_is_non_negative_integer` | L5-d: `ms` whole and ≥ 0 | test_logs.py |
| `test_L6a_approval_approve_with_reason` | L6-a: approve + reason | test_logs.py |
| `test_L6b_approval_reject_with_reason` | L6-b: reject + reason | test_logs.py |
| `test_L6c_approval_auto_allowed` | L6-c: `auto` allowed | test_logs.py |
| `test_L6d_approval_reason_is_masked` | L6-d: reason masked | test_logs.py |
| `test_L7a_summary_counts_eight_keys` | L7-a: exact 8 counts | test_logs.py |
| `test_L7b_approve_auto_reject_counts` | L7-b: 2 approved, 1 rejected | test_logs.py |
| `test_L7c_missing_file_all_zeros` | L7-c: missing file → 0 | test_logs.py |
| `test_L7d_empty_file_all_zeros` | L7-d: empty file → 0 | test_logs.py |
| `test_L7e_other_tool_approval_not_counted` | L7-e: other tool not counted | test_logs.py |
| `test_L7f_corrupt_line_skipped` | L7-f: bad JSON skipped, no crash | test_logs.py |
| `test_L8a_logs_command_prints_summary` | L8-a: 8 labeled counts | test_logs.py |
| `test_L8b_last_20_lines_oldest_first` | L8-b: 25 lines → last 20, write order | test_logs.py |
| `test_L8c_last_20_with_three_lines` | L8-c: 3 lines → all 3 | test_logs.py |
| `test_L8d_last_lines_are_readable` | L8-d: `key=value`, not raw JSON | test_logs.py |
| `test_L8e_missing_file_prints_zeros` | L8-e: zeros, no error | test_logs.py |

Notes:
- L3-e, L3-f, L3-g and L4-h are **format only**: they call `log_event` directly with the event, level and keys. Feature 3 writes the real guardrail events.
- R25-h scripts the fake model to call `create_ticket`; the test checks the tool/store result and that no refund is issued.
- R29-a sets `MODEL` with `monkeypatch.setenv`; it never reads `.env`.
- L3-c and L5-a patch `time.perf_counter` to return 0.0 then 0.012, so the logged `ms` is exactly 12; every other timing test only checks a whole number ≥ 0.
- CLI tests call `_chat_loop` and the print helpers with captured output, not a subprocess, so no real model or key is needed.
- L4-g and R29-e run one full fake-model turn with `GOOGLE_API_KEY=test-key-not-real` and scan the log and output.
- The extra `test_L3ab_one_chat_turn_logs_one_message_in_and_out` is the chat-level check for L3-a/L3-b: one turn through the chat command writes exactly one `message_in` and one `message_out` line.

## 7. Risks
- **Middleware order wrong:** the logger could see a caught error and write `ok` true. L5-b and R28-c catch it; the order above is fixed in code.
- **A tool error still crashes the run:** the error wrapper must return a message, not re-raise. R28-a and R28-e catch it.
- **Prompt drifts from the policies file:** the prompt is built from `store.data_dir / "policies.md"` at build time; R25-a compares the whole text.
- **Masking misses nested values:** mask recursively through dicts and lists; L4-c catches it.
- **Cut and `chars` disagree:** cut the stored text, keep the received length in `chars`; L4-d, L4-e, L4-f and L4-h catch it.
- **Args are not JSON text:** convert tool args to a plain dict before logging; L4-b and L5-a catch it.
- **Checkpointer shared between agents:** build a new `InMemorySaver` when none is passed; R26-b catches it.
- **A reply printed twice or word by word:** collect the final message and print once; R27-b catches it.
- **`new`/`exit` case and spaces:** trim and lower before matching; R27-d and R27-e catch it.
- **Key or personal data in the log:** never pass the key to logging; L4-g and R29-e scan the output.
- **Timing tests are flaky:** only L3-c and L5-a demand 12 ms, and they patch the clock; all other checks accept any whole number ≥ 0.
- **The fake model stops calling tools:** `test_setup.py` already proves it works inside `create_agent`; extend only `tests/fakes.py`, never the assertions.
