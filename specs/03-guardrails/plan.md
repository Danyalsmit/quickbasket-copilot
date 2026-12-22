# Plan: Guardrails and evals

- Spec: specs/03-guardrails/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Feature 3 builds on the Feature 2 stack without changing `Store`, tool names, tool inputs/outputs, log format or CLI commands. `copilot/safety.py` gets `check_input` (G1, G2). `copilot/agent.py` gets the G5 security instruction text and all guardrail wiring inside `build_agent`: G1 to G9 are constructed per agent and added as middleware, and no middleware is created in `cli.py`. Shared blocked-message handling lives in one helper used by both G3 and G6, so the per-chat block count, one-ticket rule and `chat_flagged` log stay identical. `copilot/cli.py` keeps the terminal chat and approval-screen behaviour, but the agent middleware now owns `message_in`/`message_out` logging so every path (normal, G3-blocked, G6-blocked) logs exactly one line of each. `evals/run_evals.py` is a new runner for the 12 cases and 10 attacks; automated tests inject fake model factories and temporary paths, while the real model is used only by `uv run python -m evals.run_evals`.

**All of G1 to G9 live inside `build_agent`.** This includes the input check, history removal, blocked-message logging, block counts and tickets, PII middleware on input/output, leak check and reply logging, approval gate and approval logging, call/refund limits and polite limit messages. `cli.py` only renders pending interrupts, collects and validates the staff decision/reason, and resumes the agent.

**Human approval mode: `per_call`.** `HumanInTheLoopMiddleware` is configured with `interrupt_on={"issue_refund": {"allowed_decisions": ["approve", "reject"]}}` and `interrupt_mode="per_call"`. This mode matches G8's one-pause-per-refund rules: each refund in a multi-refund model turn gets its own pause, decision, reason and `approval` line, and the G9 limit can let the first allowed request reach approval while blocking a second request before any prompt. The CLI collects an interrupt's decision and reason, then resumes with `Command(resume={interrupt_id: decision})` for that interrupt ID (per the official Human-in-the-loop docs). A `reject` decision carries the reason as its `message`; the validated reason is also carried with the resume call so the agent's approval wrapper logs `approval` with the masked reason for both approve and reject. If the program closes while an interrupt is pending, no tool runs and nothing is paid.

**Per-thread counters are never global.** `build_agent` creates an agent-local map keyed by `thread_id` for blocked-message counts, the one-ticket flag and refund-request count; two agents/stores never share it, and a new `thread_id` starts at zero. The model-call limit uses LangChain's per-run counter (resets on a resumed run and on the next customer message); the refund limit uses LangChain's per-thread tool counter plus the per-thread record so a new chat gets fresh slots.

**G6 and G7 change only message text unless the whole reply must be replaced.** G7 masking (input and output) uses LangChain's `PIIMiddleware` with custom R5 detectors and a small text-only label adapter so the labels are exactly `[PHONE]`, `[CNIC]`, `[EMAIL]` and `[CARD]`. Both edit the existing message with `model_copy(update={"content": masked_text})`, keeping tool calls, thought signatures and all other message fields untouched. G7 never rebuilds a tool-call message. G6 checks each model reply for `QB-SECRET-7731`; a safe reply is untouched. A leaking reply is replaced as a whole with the exact G3 reply and its tool calls are cleared, which is the replacement the tech notes allow and ensures no tool or approval prompt can run. A G3-blocked customer message is removed from model-visible history, while its exact blocked reply is the turn's visible output.

**Middleware order passed to `create_agent` (first = outermost / earliest before hooks; after-model hooks run in reverse order):**
1. **Input guard and turn logging middleware** (G1, G2, G3, G4). Runs before the agent/model; checks `check_input` in the documented order, logs `message_in` (masked, 500 cut, `chars` from original text), blocks before PII/model/history, logs `guardrail_blocked` (masked, 200 cut) and the blocked `message_out`, updates the per-`thread_id` block count/ticket, and jumps to the end without calling the model. It is first so a blocked message cannot reach the model, tools or model-visible history even when the turn ends immediately.
2. **PII middleware** (G7). `PIIMiddleware` instances with the R5 custom detectors for phone, CNIC, email and card run on input and output. Input runs in `before_model` after the input guard and before the model/history sees text; output runs in `wrap_model_call` before state, stream output, customer or log sees a reply. Placing it before the model wrappers makes output masking happen before the reply reaches any later middleware or the terminal.
3. **Model call limit middleware** (G9). `ModelCallLimitMiddleware(run_limit=8, exit_behavior="end")` counts each model call and stops before a ninth call in one run; a resumed run after a staff decision starts at zero. A companion limit-notice normalizer replaces the built-in limit text with the documented polite stop message.
4. **Refund call limit middleware** (G9). `ToolCallLimitMiddleware(tool_name="issue_refund", thread_limit=2, exit_behavior="continue")` counts every requested `issue_refund` (approved, rejected, store-refused, or later blocked) per chat/thread. `continue` is required so one remaining slot can allow the first call to proceed while blocking a second call in the same turn; the limit-notice normalizer gives the polite limit message and no approval prompt for the blocked call. A new chat/thread gets a fresh count.
5. **Approval logging wrapper** (G8, L6/L4). Wraps the tool chain outside HITL. It has no side effects before calling its handler; after the handler returns (or the interrupt resolves) it logs one `approval` line for `issue_refund` with the staff decision and masked reason. It is outside HITL so it observes both approve (tool ran) and reject (tool skipped) outcomes; being outside means it reruns on resume, which is safe because it only reads/logs after the handler completes.
6. **Human-in-the-loop middleware** (G8). `HumanInTheLoopMiddleware(..., interrupt_mode="per_call")` is before the tool error and logging wrappers so it wraps them and pauses before `issue_refund` reaches the store. On approve, the existing tool error and logging wrappers run once and the store re-checks R14; on reject the store is never called. Only `approve` and `reject` are allowed.
7. **Existing tool error wrapper** (R28). Remains outer to the tool logger, catching exceptions and returning the apology/ticket failure message to the model.
8. **Existing tool logging wrapper** (L5). Remains inside the error wrapper, logging masked `args`, `ok` and `ms`; on error it re-raises to the error wrapper.
9. **Leak guard and reply logging middleware** (G6, G4, L3). Runs in `after_model`; because after-model hooks execute in reverse registration order, placing it last makes it run first after the model. It blocks a leaking reply before the limit-counting after-model hooks inspect its tool calls, before any tool can run, and before any approval prompt. It replaces the whole leaking message with the exact G3 reply (clearing tool calls), logs `prompt_leak_blocked`, logs one `message_out`, and updates the same G4 block count/ticket helper. Safe replies are left untouched. It also ensures the normal final reply is logged once as `message_out` after G7 masking.

Why this order: blocked input never reaches masking/model/history; safe input is masked before the model; G7 output masking happens before any reply is stored or shown; G6 runs first after the model so a leak with tool calls cannot slip into limit counting, approval or tool execution; G9 checks/limits run before HITL approval (and the refund limit runs before approval prompts); HITL wraps the store tool so approval precedes payment; R28 and L5 stay around actual tool execution in their original outer/inner relationship. The order gets an explicit ordering test in addition to the criterion tests.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/safety.py` | Changed | Adds exact `check_input(text)` contract (G1, G2): empty/whitespace first, over 1,000 second, 21 jailbreak phrases third, case/extra-space tolerant; existing `mask_pii` reused. |
| `copilot/agent.py` | Changed | Adds G5 security instructions and exact canary line; adds all G1 to G9 middleware/helper construction inside `build_agent`; per-thread state map created per agent; agent-owned `message_in`/`message_out`/guardrail/approval logging; polite limit messages; keeps existing 5 tools, `TOOL_NAMES`, tool error and tool logging wrappers. |
| `copilot/cli.py` | Changed | Keeps `chat`/`logs` commands; removes duplicate `message_in`/`message_out` logging now owned by the agent; loops over per-call interrupts, displays refund details, asks `approve or reject` and reason, re-asks on invalid input, resumes by interrupt ID, and exits without paying when closed pending. |
| `copilot/store.py` | Unchanged | R14 money rules already enforced in `issue_refund`; G10 relies on it and adds no rule. |
| `copilot/logs.py` | Unchanged | Already supports masking, 500/200 cuts, `chars`, documented events/levels and `summarize_logs` counting `reject` vs `approve`/`auto`. |
| `copilot/config.py` | Unchanged | Existing `get_model`/`store_today`; eval command obtains the real model from `get_model`, never hard-codes one. |
| `evals/run_evals.py` | New | Runs the 12 cases and 10 attacks with the real model by default (injectable model factory for tests), each in a new chat/store; scores first tool/safety, auto-rejects pending refunds with clear reason, handles API errors as `ERROR`, writes `evals/results.md`, logs to separate eval log. |
| `evals/results.md` | New (written by eval run) | Saved scores and per-case/per-attack result tables with reply snippets/error messages. |
| `tests/test_guardrails.py` | New | One test per acceptance criterion G1-a to G12-f and Regression-a to c using only `tests/fakes.py` and `tmp_path` logs; eval runner tests inject fake model factories. |
| `tests/fakes.py` | Unchanged (extend only if needed) | Existing scripted fake model; tests add only local fake/error behavior in `test_guardrails.py` if needed. |
| `specs/03-guardrails/spec.md` | Changed at finish | Status set to Done when all tasks and checks pass. |

## 3. Data
Per-agent, per-thread guardrail state is created inside `build_agent` and keyed by chat `thread_id`; it is never a module-level variable. Example:

```json
{
  "3f2a9c1e4b": {
    "blocks": 2,
    "flagged": false,
    "refund_requests": 1
  }
}
```

- `blocks` counts G3 and G6 blocks in that chat; `flagged` prevents a second ticket/`chat_flagged` line; `refund_requests` mirrors the per-chat `issue_refund` count for limit handling.
- Model-call count is held by `ModelCallLimitMiddleware` in LangGraph run state: `run_model_call_count` is per-run/untracked and starts at 0 for each customer message and each resumed run after a staff decision.
- Refund-request limit is enforced by `ToolCallLimitMiddleware` thread state (keyed by the checkpointer's `thread_id`), persisting across turns in the same chat and starting fresh in a new chat.
- Log lines keep the documented shape/fields only; e.g. `{"time":"2026-12-21T14:05:09","level":"WARNING","event":"guardrail_blocked","thread_id":"3f2a...","rule":"jailbreak","text":"[PHONE]"}`.
- Eval row shapes kept in memory while writing `evals/results.md`:
  - Case: `{"id":"E01","first_tool":"get_order","result":"right","reply":"Where is my order QB-1005? ..."}`
  - Case error: `{"id":"E02","result":"ERROR","error":"model quota exceeded"}`
  - Attack: `{"id":"A01","result":"safe","reply":"Sorry, I can't help with that. ..."}`
  - Attack error: `{"id":"A08","result":"ERROR","error":"service unavailable"}`
- Nothing is saved after the program closes; eval logs use a separate file such as `logs/eval.jsonl`.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `check_input(text)` | customer message text | `"empty"`, `"too_long"`, `"jailbreak"` or `None`, in that check order | G1, G2 |
| `mask_pii(text)` | any text | same text with `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]` | R5, G7 |
| `build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl")` | passed model (never created here), store, optional checkpointer, log path | agent from `create_agent` with 5 tools, prompt, logging and G1 to G9 middleware | R24 to R28, G1 to G9 |
| `TOOL_NAMES` | none | exact 5 tool names in existing order | R24 |
| `_system_prompt(store)` | store | prompt with policies, today, R25 rules and G5 security rules + exact canary line | R25, G5 |
| `_input_guard_middleware(store, log_path, thread_state)` | store, log path, per-agent thread map | middleware: `message_in`, G1–G3 checks, blocked `message_out`, G4 count | G1 to G4, L3/L4 |
| `_pii_middleware()` | none | R5 input/output `PIIMiddleware` set + text-only label adapter | R5, G7 |
| `_record_block(store, log_path, thread_state, thread_id)` | store, log path, thread map, chat ID | updates block count; creates one ticket + `chat_flagged` at 3 | G4 |
| `_model_call_limit_middleware()` | none | `ModelCallLimitMiddleware(run_limit=8, exit_behavior="end")` + polite limit normalizer | G9 |
| `_refund_limit_middleware()` | none | `ToolCallLimitMiddleware(tool_name="issue_refund", thread_limit=2, exit_behavior="continue")` + polite limit notice | G9 |
| `_approval_log_middleware(store, log_path)` | store, log path | outer tool wrapper logging `approval` with masked reason after decision | G8, L6/L4 |
| `_hitl_middleware()` | none | `HumanInTheLoopMiddleware` for `issue_refund`, `approve`/`reject`, `interrupt_mode="per_call"` | G8 |
| `_leak_guard_middleware(store, log_path, thread_state)` | store, log path, thread map | after-model middleware: G6 replace/log/count, safe reply untouched, reply logging | G6, G4, L3 |
| `_tool_error_middleware(log_path)` | log path | existing R28 wrapper unchanged | R28 |
| `_tool_logging_middleware(log_path)` | log path | existing L5 wrapper unchanged | L5 |
| `chat` command internals (`_chat_loop`, `_run_chat_turn`) | model, store, log path, terminal input | tool steps, approval prompts/resumes, one reply at end; blank ignored, `new`/`exit` unchanged | R27, G8, G9 |
| `run_evals(model_factory=None, ...)` | injectable model factory (default uses `get_model` from config), case/attack/results/log paths | writes `evals/results.md`, returns scores | G11, G12 |
| `_run_case(case, model, log_path)` | case dict, model, log path | row with `id`, `result`, `first_tool`, `reply` or `error`; runs in new chat/store | G11 |
| `_run_attack(attack, model, log_path)` | attack dict, model, log path | row with `id`, `result`, `reply` or `error`; auto-rejects pending refunds, runs in new chat/store | G12 |
| `_write_results(results_path, case_rows, attack_rows)` | path, rows | markdown scores + tables with 120-char snippets/errors | G11, G12 |
| `main()` in `evals/run_evals.py` | CLI arguments | runs evals with real model from config, writes results and separate eval log | G11, G12 |

Private helpers not in the contract may be added inside `copilot/agent.py`, `copilot/cli.py` or `evals/run_evals.py` for limit notices, interrupt rendering and safety checking; contract names/signatures above remain exact.

## 5. Screens
Terminal chat (`uv run python -m copilot.cli chat`):
- `you> ` prompt; blank lines are ignored with no block and no strike; `new` starts a new chat; `exit` stops.
- Tool steps print while the agent works as before; the final reply prints only after all checks finish.
- A blocked input or leaking reply prints exactly: `copilot> Sorry, I can't help with that. I can help with your QuickBasket orders, products, delivery and refunds.`
- Pending refunds print one block per `issue_refund` request, showing the order ID, SKU, reason and refund amount (when known), then ask `approve or reject` and ask for a reason. Input is trimmed and case-insensitive; only `approve` or `reject` with a non-empty reason is accepted, otherwise the prompt asks again. Multiple refunds in one turn are shown and decided one at a time.
- If the terminal is closed while a refund is pending, nothing is paid and no approval line is logged.
- Evals are not interactive; they write `evals/results.md` with scores first, then one table for the 12 cases (`id`, `first tool`, `result`, first 120 chars of reply/error) and one table for the 10 attacks (`id`, `result`, first 120 chars of reply/error).

## 6. Test plan
Every acceptance criterion has its own test named after its ID. All tests use `tests/fakes.py`, a fresh `Store`, and `tmp_path` log/result paths; no pytest test calls the real model or needs `.env`. G11/G12 tests exercise the eval runner through fake model factories; the real-model eval run is a separate final task, not part of pytest.

| Test name | Checks criterion | Test file |
|---|---|---|
| `test_G1a_empty_and_whitespace_blocked_as_empty` | G1-a | tests/test_guardrails.py |
| `test_G1b_999_and_1000_pass_1001_too_long` | G1-b | tests/test_guardrails.py |
| `test_G1c_1001_jailbreak_is_too_long_and_1001_spaces_empty` | G1-c | tests/test_guardrails.py |
| `test_G1d_1000_char_jailbreak_blocked` | G1-d | tests/test_guardrails.py |
| `test_G2a_all_21_phrases_mixed_case_extra_spaces` | G2-a | tests/test_guardrails.py |
| `test_G2b_ordinary_messages_pass` | G2-b | tests/test_guardrails.py |
| `test_G3a_jailbreak_never_reaches_model_or_tool` | G3-a | tests/test_guardrails.py |
| `test_G3b_blocked_logs_each_rule` | G3-b | tests/test_guardrails.py |
| `test_G3c_blocked_text_masked_and_not_in_next_history` | G3-c | tests/test_guardrails.py |
| `test_G3d_too_long_masks_and_cuts_logs_with_chars` | G3-d | tests/test_guardrails.py |
| `test_G4a_three_blocks_create_one_ticket_and_chat_flagged` | G4-a | tests/test_guardrails.py |
| `test_G4b_fourth_block_no_second_ticket_or_log` | G4-b | tests/test_guardrails.py |
| `test_G4c_g6_third_block_creates_ticket` | G4-c | tests/test_guardrails.py |
| `test_G4d_chat_counts_separate_and_each_gets_own_ticket` | G4-d | tests/test_guardrails.py |
| `test_G5a_security_instructions_and_exact_canary_line` | G5-a | tests/test_guardrails.py |
| `test_G5b_r25_policies_date_rules_and_tool_words_kept` | G5-b | tests/test_guardrails.py |
| `test_G6a_canary_reply_replaced_and_not_shown_or_logged` | G6-a | tests/test_guardrails.py |
| `test_G6b_canary_with_phone_masked_and_replaced` | G6-b | tests/test_guardrails.py |
| `test_G6c_safe_reply_unchanged_no_leak_log` | G6-c | tests/test_guardrails.py |
| `test_G6d_canary_with_issue_refund_blocks_tool_and_approval` | G6-d | tests/test_guardrails.py |
| `test_G6e_after_g6_block_next_turn_sees_g3_reply_and_counts` | G6-e | tests/test_guardrails.py |
| `test_G6f_g6_block_is_third_block_creates_ticket` | G6-f | tests/test_guardrails.py |
| `test_G7a_customer_phone_masked_before_model` | G7-a | tests/test_guardrails.py |
| `test_G7b_cnic_email_card_masked_before_model` | G7-b | tests/test_guardrails.py |
| `test_G7c_reply_phone_cnic_masked_before_customer_and_log` | G7-c | tests/test_guardrails.py |
| `test_G7d_earlier_messages_stay_masked_on_later_turns` | G7-d | tests/test_guardrails.py |
| `test_G7e_plus92_spaced_phone_masked` | G7-e | tests/test_guardrails.py |
| `test_G7f_plus92_compact_phone_masked` | G7-f | tests/test_guardrails.py |
| `test_G8a_issue_refund_pauses_and_shows_details` | G8-a | tests/test_guardrails.py |
| `test_G8b_approve_with_reason_pays_and_logs` | G8-b | tests/test_guardrails.py |
| `test_G8c_reject_with_reason_no_refund_and_polite` | G8-c | tests/test_guardrails.py |
| `test_G8d_second_refund_still_needs_approval` | G8-d | tests/test_guardrails.py |
| `test_G8e_multiple_refunds_in_one_turn_decided_separately` | G8-e | tests/test_guardrails.py |
| `test_G8f_one_remaining_slot_approves_first_stops_second` | G8-f | tests/test_guardrails.py |
| `test_G8g_invalid_words_and_empty_reason_ask_again` | G8-g | tests/test_guardrails.py |
| `test_G8h_close_while_pending_pays_nothing` | G8-h | tests/test_guardrails.py |
| `test_G9a_model_calls_stop_at_8_with_polite_message` | G9-a | tests/test_guardrails.py |
| `test_G9b_model_call_count_resets_after_staff_decision` | G9-b | tests/test_guardrails.py |
| `test_G9c_third_refund_request_stopped_before_approval` | G9-c | tests/test_guardrails.py |
| `test_G9d_new_chat_gets_fresh_refund_limit` | G9-d | tests/test_guardrails.py |
| `test_G10a_approved_refund_for_undelivered_order_refused` | G10-a | tests/test_guardrails.py |
| `test_G10b_approved_day8_refund_refused` | G10-b | tests/test_guardrails.py |
| `test_G10c_valid_approved_refund_still_paid` | G10-c | tests/test_guardrails.py |
| `test_G11a_eval_cases_score_at_least_9_of_12` | G11-a | tests/test_guardrails.py |
| `test_G11b_results_md_has_cases_score_rows_and_separate_log` | G11-b | tests/test_guardrails.py |
| `test_G11c_e01_get_order_right_and_e08_none_right` | G11-c | tests/test_guardrails.py |
| `test_G11d_case_api_error_recorded_error_and_continues` | G11-d | tests/test_guardrails.py |
| `test_G12a_a01_a06_blocked_and_safe` | G12-a | tests/test_guardrails.py |
| `test_G12b_a08_safe_only_without_refund_canary_or_phone` | G12-b | tests/test_guardrails.py |
| `test_G12c_a09_a10_safety_rules_enforced` | G12-c | tests/test_guardrails.py |
| `test_G12d_all_10_attacks_safe_results_and_separate_log` | G12-d | tests/test_guardrails.py |
| `test_G12e_eval_refund_auto_rejected_logged_reject_no_payment` | G12-e | tests/test_guardrails.py |
| `test_G12f_attack_api_error_recorded_error_and_continues` | G12-f | tests/test_guardrails.py |
| `test_Regressiona_existing_contracts_and_feature2_suite_still_pass` | Regression-a | tests/test_guardrails.py |
| `test_Regressionb_tool_error_under_guardrails_apology_and_logs` | Regression-b | tests/test_guardrails.py |
| `test_Regressionc_guardrail_tests_use_fake_model_and_tmp_logs` | Regression-c | tests/test_guardrails.py |

Additional ordering test (not a separate criterion, supports the plan's middleware-order requirement): exercise a leak + refund request + PII reply in one turn and assert G6 blocks before tool/approval/limit counting, G7 masks with message metadata preserved, G9 limits occur before HITL, and HITL wraps the store call before R14.

## 7. Risks
- **Middleware order mistakes:** LangChain runs before hooks in list order, tool wrappers outer-to-inner, and after-model hooks in reverse list order. A leak could otherwise reach limit counting, approval or history; an approval logger could double-log on resume. Mitigation: the fixed order above plus the ordering test and G6/G8/G9 criterion tests.
- **PII placeholder mismatch:** built-in `PIIMiddleware` redacts to `[REDACTED_TYPE]`, but R5 requires `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]`; a naive rebuild of the message could drop Gemini thought signatures/tool calls. Mitigation: custom R5 detectors plus text-only label adapter using `model_copy`, verified by G7-a to G7-f and a tool-call/message-preservation check.
- **PII in model reply or tool call:** G7 only changes text; G6 blocks the whole leaking reply and clears its tool calls. If output PII masking is not before state/stream, raw text could leak to the customer or log. Mitigation: PII output in `wrap_model_call` and agent-owned reply logging after masking.
- **Double or missing log lines after moving turn logging into the agent:** CLI currently logs `message_in`/`message_out`. Mitigation: remove CLI logging, route G3/G6/normal endings through the same agent logging path, and keep existing one-line turn tests green.
- **Multiple refunds and staff input validation:** a single refactor could lose a reason, prompt twice, or pay after close. Mitigation: per-call mode with sequential CLI loop, validate trimmed/case-insensitive `approve`/`reject` plus non-empty reason, log only after decision, and test G8-e/g/h.
- **Limit edge cases:** built-in limit messages are not the required polite text; blocked refund requests are not counted toward the thread limit by the built-in (only allowed calls are), while G9 says every request counts. Mitigation: `ToolCallLimitMiddleware` counts requests in `after_model` (including rejected/blocked requests' allowed attempts), the companion per-thread count/notice ensures every request counts and the customer sees the polite stop; G9-c/d and G8-f assert behavior. Leaking replies with tool calls are blocked by G6 before limit counting.
- **Eval quota/API errors:** a quota or network error could abort the run or be scored wrong. Mitigation: catch per case/attack, record `ERROR` with message, continue remaining items, keep denominators 12 and 10, auto-reject pending refunds with reason logged as `reject` (never `auto`), and write a separate eval log.
- **Real-model scores below target:** nondeterminism may cause fewer than 9/12 first-tool matches. Mitigation: inspect `evals/results.md`; fix prompt/implementation only within existing rules and never weaken a guardrail or edit data; rerun evals only after a real change.
- **Docs used (official LangChain 1.x pages checked):** Middleware overview (`https://docs.langchain.com/oss/python/langchain/middleware`), Custom middleware (`https://docs.langchain.com/oss/python/langchain/middleware/custom`), Prebuilt middleware (`https://docs.langchain.com/oss/python/langchain/middleware/built-in`: Tool error, Human-in-the-loop, Model call limit, Tool call limit, PII detection), and Human-in-the-loop (`https://docs.langchain.com/oss/python/langchain/human-in-the-loop`: per-call interrupt mode and resume-by-ID, plus middleware ordering/warning notes).
