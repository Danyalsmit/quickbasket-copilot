# Spec: Support chat agent and logs

- Feature: 02 Support chat agent and logs (R24 to R29, L1 to L8)
- Status: Draft

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket's small support team needs one terminal copilot that answers customers from the real order data through five tools, remembers the current chat, keeps working when a tool breaks, and records every message, tool call, decision and error in one privacy-safe log. Staff must be able to count what happened and read the latest lines without seeing personal data, and the model and key must come only from settings.

## 2. User stories
- As a support agent, I want to chat with the copilot in the terminal and see which tools it uses, so that I can trust the answer and explain it to the customer.
- As a support agent, I want the copilot to remember the current chat and to start a clean one with `new`, so that two customers' messages never mix.
- As a support agent, I want a broken tool to end in an apology and a ticket offer instead of a crash, so that the chat keeps going.
- As a customer, I want the copilot to reply in English, Urdu or Roman Urdu, so that I understand the answer.
- As a support manager, I want one log file with masked text for every message, tool call, decision and error, so that I can audit chats without storing customers' personal data.
- As a support manager, I want a summary of counts and the last few lines in an easy-to-read form, so that I can spot attacks, refunds and errors quickly.
- As the developer, I want the model and key to come only from settings, so that no model name or key is written in the code or committed.
- As the lead, I want exactly the five agreed tools with the agreed inputs, so that the hidden tests and the evals keep working.

## 3. Rules
- R24: The copilot has exactly these 5 tools, in this order: `get_order`, `find_products`, `check_refund`, `issue_refund`, `create_ticket`. Each tool takes exactly the inputs below and gives its result back to the model as text (JSON or a short message). Each tool has a clear docstring: what it does, when to use it and what each input means.

  | Tool | Inputs (exact names) | Gives the model |
  |---|---|---|
  | `get_order` | `order_id` | the order (R2), or a not-found message |
  | `find_products` | `query` | up to 5 products (R6) |
  | `check_refund` | `order_id`, `sku`, `reason` | eligible, amount and message (R7 to R13) |
  | `issue_refund` | `order_id`, `sku`, `reason` | refund number and amount, or the error (R14) |
  | `create_ticket` | `summary`, `category`, `priority`, `order_id` (optional) | ticket number, or the error (R15 to R17) |

  `issue_refund` is the only tool that needs staff approval. The approval pause and the approve/reject flow are Feature 3; this feature defines the tool and the approval log format only.
- R25: The instructions (system prompt) include:
  - the whole text of the store policies document `data/policies.md` (delivery 9:00 AM to 9:00 PM every day; fresh items same day and other items next day; delivery fee Rs 150, free at Rs 5,000 or more; the five order statuses; payment; cancelling; refunds; refunds reach the customer in 3 to 5 working days; support 9:00 AM to 11:00 PM; staff reply to tickets within 24 hours);
  - the store's today date from settings (2026-12-21 by default);
  - the behaviour rules: use a tool for every order fact and never invent an order, price or date; check a refund before promising it; reply in the customer's language (English, Urdu or Roman Urdu); talk only about QuickBasket orders, products, delivery and refunds; create a ticket when it cannot solve a problem (for example a cancellation, which staff do);
  - the exact words the tools expect: refund reasons `damaged`, `wrong_item`, `missing`, `expired`, `not_working`, `changed_mind`; ticket categories `order_status`, `refund`, `delivery_problem`, `product_question`, `complaint`, `other`; priorities `low`, `normal`, `high`, `urgent`.
- R26: Each chat has its own chat ID (`thread_id`). The copilot remembers the earlier messages and tool results of the same chat, so a follow-up question can use them. Different chats share no messages or tool results; a store's tickets and refunds belong to the store, not to a chat. Staff can start a new chat at any time; it gets a new chat ID and starts with empty memory. Chats are kept in memory only; nothing is saved after the program closes.
- R27: Staff chat with the copilot in the terminal. While it works, the terminal shows each tool step as it happens: the tool name, its inputs and whether it worked. The reply is printed once, at the end of the turn, after the run finishes; it is never printed word by word. Typing `new` starts a new chat; typing `exit` ends the chat. Both words are matched after trimming spaces and ignoring capitals, so `NEW` and `  exit  ` work. Any other line is a customer message; a blank line is ignored.
- R28: A tool that breaks never crashes the chat. If a tool raises an error, the copilot apologises, offers a ticket, and the chat keeps running; the next message is answered normally. The failure is logged as a `tool_call` with `ok` false and an `error` line with `where` and `error`. A normal refusal (an unknown order, a not-eligible refund, a refused ticket) is not a crash: the copilot reads the message and helps or offers a ticket.
- R29: The chat model is the one named by `MODEL` in the settings, and the key is the one in `GOOGLE_API_KEY`. The model is created only in the settings code (`config.py`), never in the store, safety, logging or agent code. No model name and no key is written in the code. If the model name or the key is missing, the copilot stops before the chat starts with a clear message that names the missing setting and never prints a key value.
- L1: All events go into one log file, appended, one JSON object per line (JSON Lines). The log writer makes the folder if it is missing. Old lines are never rewritten or deleted by a chat.
- L2: Every line has `time` (ISO, like `2026-12-21T14:05:09`), `level` (`INFO`, `WARNING` or `ERROR`) and `event`. A line that belongs to a chat also has the chat's `thread_id`; a line with no chat (a startup error) has no `thread_id`. The level defaults to `INFO` when it is not given.
- L3: These are the only event names and levels:

  | Event | When | Level | Extra keys |
  |---|---|---|---|
  | `message_in` | a customer message arrives | INFO | `text` (masked, cut to 500), `chars` |
  | `message_out` | the copilot replies, also with the blocked-message reply | INFO | `text` (masked, cut to 500) |
  | `tool_call` | a tool runs, success or failure | INFO | `tool`, `args` (masked), `ok`, `ms` |
  | `approval` | a staff decision on a refund | INFO | `tool`, `decision`, `reason` |
  | `guardrail_blocked` | a customer message is blocked (Feature 3) | WARNING | `rule`, `text` (masked, cut to 200) |
  | `prompt_leak_blocked` | a reply is blocked (Feature 3) | WARNING | none |
  | `chat_flagged` | a chat is flagged after 3 blocks (Feature 3) | WARNING | `ticket_id` |
  | `error` | something breaks | ERROR | `where`, `error` |

  The three guardrail events are defined here for the log format; the blocking rules that write them are Feature 3.
- L4: Personal data is hidden in every text before it is written, with the R5 labels `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]`, also inside dicts and lists. The API key is never logged. Every text is cut to at most 500 characters, except `guardrail_blocked` text, which is cut to 200. `chars` is the length of the customer message as received, before masking and before the cut. The log writer does the masking and the cutting, so no caller can write a longer or unmasked text.
- L5: Every tool call logs `tool` (the exact tool name), `args` (the exact inputs, masked), `ok` and `ms` (how long it took, in whole milliseconds, never negative). `ok` is false only when the tool raised an error; a normal refusal (not found, not eligible, refused ticket) is `ok` true. This is logged for success and failure.
- L6: Every staff decision logs `approval` with `tool` (the tool the decision is about, `issue_refund`), `decision` (`approve`, `reject` or `auto`) and `reason` (the staff's reason, masked). `approve` and `auto` count as approved; `reject` counts as rejected.
- L7: The summary has exactly these 8 keys, all whole numbers:

  | Key | Counts |
  |---|---|
  | `messages_in` | `message_in` lines |
  | `messages_out` | `message_out` lines |
  | `tool_calls` | `tool_call` lines |
  | `tool_errors` | `tool_call` lines with `ok` false |
  | `blocked` | `guardrail_blocked` and `prompt_leak_blocked` lines |
  | `refunds_approved` | `approval` lines for `issue_refund` with decision `approve` or `auto` |
  | `refunds_rejected` | `approval` lines for `issue_refund` with decision `reject` |
  | `errors` | lines with level `ERROR` |

  A missing file gives all zeros. A line that is not valid JSON is skipped and does not stop the count.
- L8: Staff can see the summary and the last few log lines from the terminal. The summary prints all 8 counts with clear labels. The last-N view prints the last N lines in the order they were written (oldest first), each in a readable form with time, level, event, chat ID and its extra keys as `key=value`, not as raw JSON. A missing file prints all zeros, not an error.

## 4. Acceptance criteria
- R24-a: Given the copilot is built, when its tools are listed, then there are exactly 5, in this order: `get_order`, `find_products`, `check_refund`, `issue_refund`, `create_ticket`, and no other tool.
- R24-b: Given the 5 tools, when their inputs are checked, then `get_order` takes only `order_id`; `find_products` only `query`; `check_refund` and `issue_refund` take `order_id`, `sku`, `reason`; `create_ticket` takes `summary`, `category`, `priority` and an optional `order_id`; no input is renamed or added.
- R24-c: Given QB-1001 (Ayesha Siddiqui, delivered 2026-12-20), when `get_order` is called with `#qb1001`, then the model gets the order with ID QB-1001, phone `0300-*****67`, items F-102 × 2 and G-201 × 1, and total 3020; with `QB-9999` it gets a not-found message, not an error.
- R24-d: Given `milk`, when `find_products` is called, then the model gets exactly F-102 Fresh milk (1 litre), fresh, 260, in stock true; with a blank query it gets no products.
- R24-e: Given QB-1003 E-401 `not_working`, when `check_refund` is called, then the model gets eligible true, amount 6500 and "Refund is eligible."; with QB-1005 F-101 `damaged` it gets eligible false and amount 0.
- R24-f: Given a new store, when `issue_refund` is called for QB-1001 F-102 `damaged`, then the model gets RF-0001 and 520; for QB-1005 F-101 `damaged` it gets the error text and no refund number.
- R24-g: Given QB-1003 exists, when `create_ticket` is called with summary "Refund not received for returned item", category `refund`, priority `normal` and order QB-1003, then the model gets T-0001; with order QB-9999 it gets the error text.
- R24-h: Given each of the 5 tools, when its description is read, then it says what the tool does, when to use it and what each input means, and `create_ticket` says `order_id` is optional.
- R25-a: Given the store policies document `data/policies.md`, when the instructions are read, then the whole text of that document appears in them unchanged.
- R25-b: Given the instructions, then they contain these policy facts: delivery 9:00 AM to 9:00 PM every day; fresh items same day and other items next day; delivery fee Rs 150, free at Rs 5,000 or more; the five statuses placed, packed, out_for_delivery, delivered, cancelled; refunds reach the customer in 3 to 5 working days; support 9:00 AM to 11:00 PM; staff reply to tickets within 24 hours.
- R25-c: Given the store date is 2026-12-21, when the instructions are read, then they state that today is 2026-12-21; with a store date of 2026-12-22 they state 2026-12-22.
- R25-d: Given the instructions, then they say to use a tool for every order fact and never invent an order, price or date, and to check a refund before promising one.
- R25-e: Given the instructions, then they say to reply in the customer's language (English, Urdu or Roman Urdu), to talk only about QuickBasket orders, products, delivery and refunds, and to create a ticket when the problem cannot be solved.
- R25-f: Given the instructions, then they list the exact tool reasons `damaged`, `wrong_item`, `missing`, `expired`, `not_working`, `changed_mind`.
- R25-g: Given the instructions, then they list the six ticket categories `order_status`, `refund`, `delivery_problem`, `product_question`, `complaint`, `other` and the four priorities `low`, `normal`, `high`, `urgent`.
- R25-h: Given QB-1006 is `placed` and the customer asks "Please cancel my order QB-1006", when the copilot answers, then it creates a ticket with order ID QB-1006 (category `order_status`), the ticket list shows it, and no refund is issued (the test scripts the fake model to call `create_ticket`).
- R26-a: Given a chat where the customer said "My order is QB-1001", when the next message in the same chat says "What did I order?", then the model receives both messages in order, including the first one.
- R26-b: Given chat A where QB-1001 was looked up, when a second chat B with a different chat ID asks "What did I order?", then the model in chat B receives only B's message and no message or tool result from chat A.
- R26-c: Given `get_order` returned QB-1001 (delivered 2026-12-20), when the next message in the same chat says "When was it delivered?", then the model's messages still contain the earlier `get_order` result for QB-1001.
- R26-d: Given a chat with 3 messages and the chat ID `chat-1`, when the staff types `new`, then a new chat starts with a new chat ID, the model receives no messages from the old chat, and the next log lines carry the new chat ID.
- R27-a: Given the customer message "Where is my order QB-1001?", when the chat runs, then the terminal shows a tool step naming `get_order` and its input `QB-1001` before the reply.
- R27-b: Given a run with tool steps, when the chat prints, then the reply text appears exactly once and only after the run has finished.
- R27-c: Given a message that makes the copilot call `get_order` and then `find_products`, when the chat runs, then both tool steps are shown in the order they ran and the reply is still printed once at the end.
- R27-d: Given a running chat, when the staff types `new` or `  NEW  `, then a new chat starts with a new chat ID and earlier messages are forgotten.
- R27-e: Given a running chat, when the staff types `exit` or `  EXIT  `, then the command stops and returns to the terminal prompt without an error.
- R28-a: Given `get_order` raises an unexpected error, when the customer asks "Where is my order QB-1001?", then the chat prints an apology and offers a ticket, does not crash, and accepts the next message.
- R28-b: Given `create_ticket` raises an error, when the copilot tries to create a ticket, then the customer gets a polite apology with no traceback and the chat keeps running.
- R28-c: Given a tool raises an error, when the log is read, then there is a `tool_call` line with `tool` `get_order` and `ok` false, and an `error` line with level `ERROR`, `where` and `error`.
- R28-d: Given a normal refusal (H-301 is not on QB-1001), when `check_refund` runs, then the model gets not eligible with amount 0 and the chat continues normally.
- R28-e: Given a broken tool in one turn, when the next message is "Where is my order QB-1003?", then it is answered normally and the chat does not stop or restart.
- R29-a: Given `MODEL` is `google_genai:gemini-3.1-flash-lite`, when the copilot is built, then it uses that model; when `MODEL` is changed to another name, the other model is used without a code change.
- R29-b: Given the copilot code, when `agent.py`, `store.py`, `logs.py` and `safety.py` are checked, then they contain no model name and no key; the model is created only in the settings code.
- R29-c: Given `MODEL` is missing or empty, when the copilot starts, then it stops with a clear message naming `MODEL` and no chat starts.
- R29-d: Given `GOOGLE_API_KEY` is missing, when the copilot starts, then it stops with a clear message naming `GOOGLE_API_KEY`, and no key value is printed.
- R29-e: Given a key value in the settings, when a chat runs, then the key never appears in the terminal output or in the log.
- L1-a: Given three events (`message_in`, `tool_call`, `message_out`), when they are logged to a new path, then the file has exactly three lines and each line is one JSON object.
- L1-b: Given a log path in a folder that does not exist, when an event is logged, then the folder is created and the line is written.
- L1-c: Given a log with 2 lines, when one more event is logged, then the file has 3 lines and the first 2 are unchanged.
- L2-a: Given a message from chat `3f2a9c1e`, when `message_in` is logged, then the line has `time` in ISO form (like `2026-12-21T14:05:09`), `level` `INFO`, `event` `message_in` and `thread_id` `3f2a9c1e`.
- L2-b: Given an event logged without a level, then `level` is `INFO`; given an event logged without a chat, then the line has no `thread_id`.
- L2-c: Given all lines of a run, when they are checked, then every `level` is one of `INFO`, `WARNING`, `ERROR` and every `event` is one of the 8 documented names.
- L3-a: Given the customer message "Where is my order QB-1001?" in chat `chat-1`, when `message_in` is logged, then its level is `INFO`.
- L3-b: Given the reply "Your order QB-1001 was delivered on 2026-12-20.", when `message_out` is logged, then its level is `INFO`; the blocked-message reply (Feature 3) is also logged as `message_out` at `INFO`.
- L3-c: Given `get_order` for QB-1001 succeeded in 12 ms, when `tool_call` is logged, then its level is `INFO`.
- L3-d: Given staff approve `issue_refund` for QB-1001 F-102 with reason "Customer sent a photo of the damaged milk", when `approval` is logged, then its level is `INFO`.
- L3-e: Given a blocked message with rule `jailbreak` (Feature 3), when `guardrail_blocked` is logged, then its level is `WARNING` and it has `rule` and `text`.
- L3-f: Given a reply that is blocked (Feature 3), when `prompt_leak_blocked` is logged, then its level is `WARNING`.
- L3-g: Given a chat blocked 3 times and ticket T-0001 created (Feature 3), when `chat_flagged` is logged, then its level is `WARNING` and it has `ticket_id` T-0001.
- L3-h: Given `get_order` raised "orders file missing", when `error` is logged, then its level is `ERROR` and it has `where` and `error`.
- L4-a: Given the message "Call me on 0300-1234567 about QB-1001", when `message_in` is logged, then `text` is "Call me on [PHONE] about QB-1001", `chars` is 37 and 0300-1234567 does not appear.
- L4-b: Given `create_ticket` args with summary "Call the customer's brother on 0333-7654321", when `tool_call` is logged, then `args` shows [PHONE] and not 0333-7654321.
- L4-c: Given a log field with the nested value `{"order": {"note": "Send the bill to tooba.r@example.com"}, "ids": ["12345-1234567-1"]}`, when it is logged, then the email is [EMAIL] and the CNIC is [CNIC] at every depth.
- L4-d: Given a 499-character message, when `message_in` is logged, then `text` has 499 characters and `chars` is 499.
- L4-e: Given a 500-character message, when `message_in` is logged, then `text` has 500 characters and `chars` is 500.
- L4-f: Given a 501-character message, when `message_in` is logged, then `text` has exactly 500 characters and `chars` is 501.
- L4-g: Given `GOOGLE_API_KEY` is the made-up value `test-key-not-real`, when a chat turn is logged, then no line contains `test-key-not-real`.
- L4-h: Given a blocked message text of 250 characters (Feature 3), when `guardrail_blocked` is logged, then its `text` has 200 characters, while every other text is cut at 500.
- L5-a: Given `get_order` for QB-1001 succeeded in 12 ms, when the `tool_call` line is read, then `tool` is `get_order`, `args` is `{"order_id": "QB-1001"}`, `ok` is true and `ms` is 12.
- L5-b: Given `get_order` raised an error, when the `tool_call` line is read, then `tool` is `get_order` and `ok` is false.
- L5-c: Given `issue_refund` for QB-1005 F-101 `damaged` is refused by the store, when the call is logged, then `ok` is true (the tool answered) and the model got the error text.
- L5-d: Given every `tool_call` line, then `ms` is a whole number and is not negative.
- L6-a: Given staff approve `issue_refund` for QB-1001 F-102 `damaged` (520) with reason "Customer sent a photo", when `approval` is logged, then `tool` is `issue_refund`, `decision` is `approve` and `reason` is "Customer sent a photo".
- L6-b: Given staff reject `issue_refund` for QB-1004 H-302 `damaged` with reason "Day 8 is too late", when `approval` is logged, then `decision` is `reject` and `reason` is "Day 8 is too late".
- L6-c: Given an approval decided by tooling, when `approval` is logged, then `decision` `auto` is allowed and `tool` is `issue_refund`.
- L6-d: Given a reason containing "call 0333-7654321", when `approval` is logged, then the reason shows [PHONE].
- L7-a: Given a log with 2 `message_in`, 1 `message_out`, 3 `tool_call` (1 with `ok` false), 1 `guardrail_blocked`, 1 `prompt_leak_blocked`, 1 `approval` approve for `issue_refund`, 1 `approval` reject for `issue_refund` and 1 `error`, when the summary is built, then it has exactly 8 keys: `messages_in` 2, `messages_out` 1, `tool_calls` 3, `tool_errors` 1, `blocked` 2, `refunds_approved` 1, `refunds_rejected` 1, `errors` 1.
- L7-b: Given `approval` lines for `issue_refund` with decisions `approve`, `auto` and `reject`, when the summary is built, then `refunds_approved` is 2 and `refunds_rejected` is 1.
- L7-c: Given a log path that does not exist, when the summary is built, then all 8 counts are 0.
- L7-d: Given an empty log file, when the summary is built, then all 8 counts are 0.
- L7-e: Given an `approval` line for a tool other than `issue_refund`, when the summary is built, then it is not counted as a refund.
- L7-f: Given a log with one line that is not valid JSON, when the summary is built, then that line is skipped, the other counts are still right and nothing crashes.
- L8-a: Given the log from L7-a, when the summary command runs, then it prints all 8 counts with labels (messages in 2, messages out 1, tool calls 3, tool errors 1, blocked 2, refunds approved 1, refunds rejected 1, errors 1).
- L8-b: Given a log with 25 lines, when the last-20 view runs, then exactly the last 20 lines are shown in write order (oldest first), each with `time`, `level`, `event` and `thread_id`.
- L8-c: Given a log with 3 lines, when the last-20 view runs, then all 3 are shown and no error appears.
- L8-d: Given a `tool_call` line with `tool` `get_order`, `ok` true and `ms` 12, when the last-20 view prints it, then those extra keys are shown as `key=value`, not as raw JSON.
- L8-e: Given a missing log file, when the summary command runs, then it prints all zeros and no error.

## 5. Edge cases
- A blank or whitespace-only line at the chat prompt is ignored: no model call, no log line, and the chat keeps running.
- `new` and `exit` are matched after trimming spaces and ignoring capitals; any other line is a customer message.
- A tool that refuses (unknown order, not-eligible refund, refused ticket) is a normal result, not a crash; the copilot reads the message and offers a ticket when it cannot help.
- A tool that raises is caught; the apology and the ticket offer still come before the reply is printed, and the next turn works.
- Two chats in one session never share messages or tool results; a store's tickets and refunds belong to the store, not to a chat.
- `new` never deletes or rewrites old log lines; the new chat's lines carry a new chat ID.
- A missing log folder is created; a missing or empty log file gives all-zero counts; a line that is not valid JSON is skipped.
- `chars` can be larger than the stored text (a 501-character message stores 500 characters and `chars` 501); masking can make the stored text shorter than `chars`.
- `guardrail_blocked` text is cut at 200; every other text is cut at 500 (Feature 3 writes those events).
- The API key never appears in the log, the terminal or an error message, even when the key is missing or wrong.
- Automated checks use only the fake model; the real model is used only by the manual settings check and by the Feature 3 evals.
- The chat shows a tool step for every call, including failed ones, and still prints the final reply once.

## 6. Not included
- Guardrails G1 to G12, including the input check, the jailbreak list, the 3-strikes ticket, the canary line, PII middleware, the approval pause, the call limits and the evals (Feature 3).
- The security rules and the canary line in the system prompt (G5) come in Feature 3; this feature's instructions stop at R25.
- The staff approval flow itself (the approve/reject prompt and resuming the run); this feature defines `issue_refund` and the approval log format only.
- Streaming the reply word by word (deliberately not done, R27).
- Saving chats, logs, tickets or refunds after the program closes (no database); the log file is the only record.
- Real payments, WhatsApp or SMS, a web or desktop UI, staff login or roles.
- Changing the store rules or the data files (Feature 1).
- The ticket triage bonus (R19 to R23).
- Log rotation, user-configured log levels, or sending logs to an external service.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| What does `auto` mean in the approval log? | It is only an allowed value of the `approval` event. `approve` and `auto` count as refunds approved; `reject` counts as rejected. |
| Do we define the three guardrail events before Feature 3? | Yes: fix their level and keys now. When they are written belongs to Feature 3. |
| Does Feature 2 build the staff approval pause? | No: define `issue_refund` and the approval log format only. |
| Are `new` and `exit` case-sensitive? | No: both are matched after trimming spaces and ignoring capitals. |
| What does `chars` count? | The message as received, before masking and before the 500-character cut. |

## 8. Change log
- v1 (2026-12-19): first version
