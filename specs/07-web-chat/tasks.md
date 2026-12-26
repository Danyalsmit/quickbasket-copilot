# Tasks: Customer web chat

- Plan: specs/07-web-chat/plan.md

> Each task takes 30 minutes or less. Feature 7 has no automated web tests; the manual checklist below is the verification. Tick [x] only when the check passes.

- [x] 1 (W8): Create the Next.js + TypeScript app skeleton in `web/` — `package.json`, `tsconfig.json`, `next.config.js`, `app/layout.tsx` and `components/ChatContext.tsx`, styled for a 360px phone-sized screen with real CSS in `app/globals.css`, no component library and no state library. Also update `.gitignore` to ignore `node_modules`, `.next`, `web/.env.local` and `*.tsbuildinfo`. Files: `web/package.json`, `web/tsconfig.json`, `web/next.config.js`, `web/app/layout.tsx`, `web/components/ChatContext.tsx`, `web/app/globals.css`, `web/.env.example`, `.gitignore`. Done when: dependencies install, TypeScript compiles, `layout.tsx` wraps all screens, `ChatContext.tsx` provides conversation state, `globals.css` has all needed CSS classes, no key or secret is present anywhere in `web/`, and `.gitignore` ignores `node_modules/`, `.next/`, `web/.env.local` and `*.tsbuildinfo`.

- [x] 2 (W2, W8): Build the thin API client before the login screen — `web/lib/api.ts` calling only `GET /api/health`, `POST /api/login`, `POST /api/logout`, `POST /api/chat`, `GET /api/tickets` on `http://localhost:8000`, with Bearer token from sessionStorage. A 401 from `POST /api/login` shows an error on the login screen; a 401 from any other call clears the token and returns to the login screen. Files: `web/lib/api.ts`. Done when: every request uses one of the five endpoints only, the token header is sent for chat/logout/tickets, login 401 is shown as an error (not a redirect), other-call 401 clears the token and returns to login, and no key or secret is read or sent.

- [x] 3 (W1): Build the login screen using the API client — customer ID, last 4 phone digits, Log in button and a clear failure message for a 401 from `POST /api/login`. Files: `web/app/page.tsx`. Done when: entering `C-101`/`4567` calls `POST /api/login` with `{"customer_id": "C-101", "last4": "4567"}` and opens the chat screen on 200; wrong ID or wrong digits show the single shared 401 message without revealing which was wrong; a new unique chat ID is created on each login.

- [x] 4 (W2, W3, W4): Build the chat screen using the API client — conversation, message box and Send button; empty/whitespace messages do not call `POST /api/chat` and show nothing new; if the backend is unreachable the chat shows an apology only and does not invent an answer or ticket; disable Send and show "typing…" while `POST /api/chat` runs; show a "From: …" source line under sourced answers and no source line under unsourced answers; show ticket number and status when a ticket is created — the page must **not** append "Our team replies within 24 hours." because the backend already does. Files: `web/app/chat/page.tsx`. Done when: sending a message disables Send, shows typing…, re-enables Send on reply, shows both messages, shows/hides the source line correctly for sourced vs unsourced answers, shows ticket number/status without duplicating the 24-hour sentence, ignores empty messages, and shows an apology (not a crash or invented ticket) when the backend is unreachable.

- [x] 5 (W5): Build the My tickets view listing only the logged-in customer's tickets with ticket number, status, summary, order ID and staff reply; never internal notes or another customer's tickets. Opening My tickets and coming back to chat keeps the conversation. Files: `web/app/tickets/page.tsx`, `web/app/layout.tsx`. Done when: `GET /api/tickets` returns C-101's ticket `T-0001` and the view shows only its five public fields with no internal notes or other customers' tickets; navigating back to chat preserves the full conversation.

- [x] 6 (W6, W7): Wire the header buttons — "Talk to a person" sends "I want to talk to a person" through `POST /api/chat` so the backend sets reason `asked_for_human` and reuses an open ticket number when one exists; "New chat" clears the conversation and starts a new unique chat ID; "Log out" clears the token and returns to the login screen. Files: `web/components/Header.tsx`. Done when: clicking "Talk to a person" sends the exact phrase and the chat shows the returned ticket number and status; New chat clears the conversation and uses a new chat ID; Log out clears the token and shows the login screen; an invalid/missing token on any chat/tickets/logout call returns 401, clears the token and shows the login screen.

- [x] 7 (W8-a, W8-b): Verify no API keys or secrets in `web/` and that all three screens (login, chat, My tickets) work on a 360px wide screen — they fit and the message box and Send button are usable. Files: `web/` (all). Done when: a page-source check finds no keys/secrets and all three screens render on a 360px-wide screen with a usable message box and Send button.

- [ ] 8 (all W1–W8 + edge cases): Run the manual checklist — one item for every acceptance criterion (W1-a to W8-b) and every edge case (tool error, backend unreachable, rate limit, locked account, empty message). Files: `specs/07-web-chat/tasks.md` (below). Done when: every checklist item passes manually; rate limit (G15) and locked account (G16) can only be checked after Feature 8.

- [ ] 9 (W8): Update `README.md` with how to start the backend (`uv run uvicorn copilot.api:create_app --factory --reload` on :8000) and the Next.js web chat on :3000. Files: `README.md`. Done when: README documents both start commands.

- [ ] Last: set spec status to Done | Done when: all tasks above are ticked and the manual checklist passes.

## Manual checklist (one item per acceptance criterion and edge case)

| # | Checks | Manual verification |
|---|--------|---------------------|
| 1 | W1-a | Open login, enter `C-101` and `4567`, click Log in → `POST /api/login` returns 200 with token/customer_id/name; token kept for the browser tab session; a new unique chat ID is created; chat screen opens. |
| 2 | W1-b | Enter a wrong customer ID or wrong last-4 digits → `POST /api/login` returns 401 `{"detail": "Wrong customer ID or digits."}`; screen shows exactly that one message, identical whether the ID or digits were wrong. |
| 3 | W2-a | Type "Where is my order QB-1001?", click Send → Send disabled, "typing…" shows while `POST /api/chat` runs with a new unique chat ID; reply arrives, Send enabled, both messages appear in conversation. |
| 4 | W3-a | An answer sourced from `search_help` shows "From: Refund policy › Fresh items" under it; an answer from `get_my_orders` with no sources shows no source line under it. |
| 5 | W4-a | Send "I want to talk to a person" → ticket `T-0001` status `open` created; chat shows "Ticket T-0001 — open" and ends with "Our team replies within 24 hours." (appended by the backend, not the page). |
| 6 | W5-a | Open My tickets → `GET /api/tickets` returns only C-101's tickets (e.g. `T-0001`, status `waiting_on_customer`, summary "Milk was spoiled", order `QB-1001`, staff reply "Please send a photo"); no internal notes, no other customers' tickets. Come back to chat → conversation is preserved. |
| 7 | W6-a | Click "Talk to a person" → sends "I want to talk to a person" through `POST /api/chat`; backend sets reason `asked_for_human`; if C-103 already has an open `asked_for_human` ticket, the same ticket number is returned; chat shows number and status. |
| 8 | W7-a | Click "New chat" → conversation cleared, a new unique chat ID used for next `POST /api/chat`; click "Log out" → token cleared, login screen shows again. |
| 9 | W7-b | Send `POST /api/chat`, `POST /api/logout` or `GET /api/tickets` with invalid/missing token → backend returns 401; chat clears token and shows login screen. (A 401 from login itself shows the error instead.) |
| 10 | W8-a | Inspect page source → no API keys or secrets (no Gemini key, no Qdrant key); every network call goes only to `GET /api/health`, `POST /api/login`, `POST /api/logout`, `POST /api/chat`, `GET /api/tickets` on http://localhost:8000. |
| 11 | W8-b | Open all three screens on a 360px wide screen → login, chat and My tickets fit; message box and Send button usable. |
| 12 | Tool error edge case | A tool or the help center breaks → backend creates a `tool_error` ticket immediately; chat shows that reply with its ticket number and status; page never crashes or shows a raw error. |
| 13 | Backend unreachable edge case | `POST /api/chat` cannot reach the backend → chat shows an apology only; no invented answer or ticket. |
| 14 | Rate limit edge case | More than 20 messages in 10 minutes (G15) → `POST /api/chat` returns 429 with a polite message; chat shows it. Can only be checked after Feature 8. |
| 15 | Locked account edge case | 5 wrong logins for one customer ID within 10 minutes (G16) → that ID locked for 10 minutes; login shows a lock message. Can only be checked after Feature 8. |
| 16 | Empty message edge case | Click Send with an empty or whitespace-only message → no `POST /api/chat` call, nothing new shown. |
