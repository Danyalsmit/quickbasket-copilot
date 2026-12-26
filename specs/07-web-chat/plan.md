# Plan: Customer web chat

- Spec: specs/07-web-chat/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build Feature 7 as a small Next.js app with TypeScript in `web/`, served on `http://localhost:3000` (FRONTEND_ORIGIN), calling the existing FastAPI backend on `http://localhost:8000`. No UI library, no state library, no Tailwind and no hand-written HTML pages. Styling uses real CSS in `web/app/globals.css`. The frontend is a thin client over the five existing endpoints — `GET /api/health`, `POST /api/login`, `POST /api/logout`, `POST /api/chat`, `GET /api/tickets` — with no backend changes needed except setting `FRONTEND_ORIGIN=http://localhost:3000` in `.env` for CORS (confirmed in `copilot/api.py` lines 227-252). The session token is kept only for the browser tab session (sessionStorage) and cleared on logout or a 401. No API keys or secrets are read or embedded in `web/`; every frontend setting is a non-secret URL. Each screen is built once and wired to the backend client; Feature 7 has no automated web tests, so a manual checklist in `tasks.md` verifies every acceptance criterion and edge case.

Backend behaviour the frontend must respect:
- The backend already appends the ticket number, status and "Our team replies within 24 hours." to the reply when a ticket is created or found. The page must **not** append that sentence again.
- A 401 from `POST /api/login` is shown as an error on the login screen. A 401 from any other call (`POST /api/chat`, `POST /api/logout`, `GET /api/tickets`) clears the token and returns to the login screen.
- Each new chat and each new login gets a unique chat ID (the `chat-1` example in the spec is illustrative only).
- The conversation is kept when the customer opens My tickets and comes back to the chat.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `web/package.json` | new | Next.js + TypeScript app metadata and scripts (dev/build/start) |
| `web/tsconfig.json` | new | TypeScript configuration for the Next.js app |
| `web/next.config.js` | new | Next.js configuration, no backend proxy |
| `web/app/layout.tsx` | new | Root layout shared by all screens; server component exporting metadata, wraps children in ChatProvider |
| `web/components/ChatContext.tsx` | new | Client-side conversation context provider (ChatProvider, useChat) so conversation survives navigation between screens |
| `web/app/globals.css` | new | Real CSS replacing all Tailwind utility classes; page container fills small screens, centred on desktop |
| `web/.env.example` | new | Non-secret example frontend settings only (`NEXT_PUBLIC_API_URL=http://localhost:8000`), no keys or secrets |
| `web/app/page.tsx` | new | Login screen: customer ID, last 4 phone digits, Log in button and a clear failure message (W1) |
| `web/app/chat/page.tsx` | new | Chat screen: conversation, message box, Send button, typing… while the assistant works, sources under each answer, ticket number/status; does **not** append the 24-hour sentence (backend does that) (W2, W3, W4) |
| `web/app/tickets/page.tsx` | new | My tickets view: ticket number, status, summary, order ID and staff reply for the logged-in customer only, no internal notes; returning to chat keeps the conversation (W5) |
| `web/components/Header.tsx` | new | Talk to a person, New chat and Log out buttons (W6, W7) |
| `web/lib/api.ts` | new | Thin client calling only the five existing backend endpoints on http://localhost:8000; Bearer token read from sessionStorage; 401 handling per rule above; no keys or secrets |
| `specs/07-web-chat/tasks.md` | changed | Manual checklist: one item per acceptance criterion (W1-a to W8-b) and per edge case |
| `.gitignore` | changed | Adds `node_modules`, `.next`, `web/.env.local`, `*.tsbuildinfo` |
| `README.md` | changed | Documents how to start the backend and the Next.js web chat |

Backend: no code change. The five endpoints and `frontend_origin` CORS parameter already exist in `copilot/api.py`; only `FRONTEND_ORIGIN=http://localhost:3000` must be set in `.env` for the browser to call the backend. `FRONTEND_ORIGIN` is confirmed to be read from `.env` in `copilot/api.py` lines 227-230 and applied as `allow_origins=[origin]` at lines 245-252; when empty, no CORS middleware is added. Report before starting if this is not wired as expected rather than changing the backend mid-feature.

## 3. Data
All frontend state is per-tab and never persisted to disk or logged:

Session token (sessionStorage only):
```
{"token": "<random from login>", "customer_id": "C-101"}
```
Current chat ID (component state; a new unique ID is created on every new chat and every new login):
```
chat-101
```
Conversation (component state, kept when navigating to My tickets and back):
```
[{"role": "customer", "text": "Where is my order QB-1001?"},
 {"role": "assistant", "text": "...", "sources": ["Refund policy › Fresh items"], "ticket": {"ticket_id": "T-0001", "status": "open"}}]
```
API settings (environment, non-secret):
```
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `apiClient.request(method, path, body, needsToken)` | HTTP method, path, optional body, token flag | Fetch result or throws; on 401 clears token and returns to login unless the call was `POST /api/login` (then shows login error) | W1, W2, W7-b, W8 |
| `login(customerId, last4)` | Customer ID and last 4 phone digits | Token from `POST /api/login`; stored for the browser tab session; creates a new unique chat ID | W1, W6 |
| `sendMessage(chatId, message)` | Chat ID and message text | Refuses empty/whitespace messages without calling the API; on backend unreachable shows an apology only; otherwise `POST /api/chat` result: reply, sources, ticket; disables Send and shows typing… while waiting | W2, W3, W4 |
| `fetchTickets()` | none | `GET /api/tickets` ticket list shown in My tickets view | W5 |
| `logout()` | none | `POST /api/logout`, then clears token and returns to login | W7 |
| `newChat()` | none | Clears conversation and starts a new unique chat ID | W7 |

## 5. Screens
Login screen: fields for customer ID and last 4 phone digits, a Log in button, and a clear failure message when `POST /api/login` returns 401 (W1).
Chat screen: the full conversation (kept when returning from My tickets), a message box and Send button; empty/whitespace messages do not call the API; while `POST /api/chat` runs the button is disabled and "typing…" shows; under each answer with sources a "From: …" line appears; answers without sources show no source line; when a ticket is created the chat shows its number and status — the page must **not** append "Our team replies within 24 hours." because the backend already does; if the backend is unreachable the chat shows an apology only and does not invent an answer or ticket (W2, W3, W4).
Talk to a person button: sends "I want to talk to a person" through `POST /api/chat`; the backend sets reason `asked_for_human` and reuses an open ticket number when one exists (W6).
My tickets view: lists only the logged-in customer's tickets with ticket number, status, summary, order ID and staff reply; never internal notes or another customer's tickets; opening it and coming back keeps the chat conversation (W5).
New chat button: clears the conversation and starts a new unique chat ID. Log out button: clears the token and returns to the login screen (W7).
All screens work on a 360px wide phone-sized screen (W8-b).

## 6. Test plan
No automated web tests; the manual checklist in `tasks.md` covers every acceptance criterion and edge case from the spec. Backend behaviour (endpoints, tokens, CORS, 401/429) is verified by existing Phase 2 tests in `tests/` through FastAPI's `TestClient`, not by web tests.

| Checklist item | Checks criterion | Files |
|---|---|---|
| 1 | W1-a | web/app/page.tsx, web/lib/api.ts |
| 2 | W1-b | web/app/page.tsx |
| 3 | W2-a | web/app/chat/page.tsx, web/lib/api.ts |
| 4 | W3-a | web/app/chat/page.tsx |
| 5 | W4-a | web/app/chat/page.tsx |
| 6 | W5-a | web/app/tickets/page.tsx, web/lib/api.ts |
| 7 | W6-a | web/components/Header.tsx, web/app/chat/page.tsx |
| 8 | W7-a | web/components/Header.tsx, web/app/chat/page.tsx |
| 9 | W7-b | web/app/chat/page.tsx, web/app/tickets/page.tsx |
| 10 | W8-a | web/ (whole page source) |
| 11 | W8-b | web/app/page.tsx, web/app/chat/page.tsx, web/app/tickets/page.tsx |
| 12 | Tool error edge case | web/app/chat/page.tsx |
| 13 | Backend unreachable edge case | web/app/chat/page.tsx, web/lib/api.ts |
| 14 | Rate limit edge case | web/app/chat/page.tsx (after Feature 8) |
| 15 | Locked account edge case | web/app/page.tsx (after Feature 8) |
| 16 | Empty message edge case | web/app/chat/page.tsx |

## 7. Risks
- **Token in sessionStorage survives refresh but not tab close:** acceptable for the pretend login; cleared on logout and 401 (W7-b).
- **CORS:** the frontend on `http://localhost:3000` must match `FRONTEND_ORIGIN` in the backend `.env`; otherwise `POST /api/chat` etc. are blocked by the backend. Confirmed `FRONTEND_ORIGIN` is read from `.env` in `copilot/api.py` and applied as `allow_origins`; when empty, no CORS middleware is added.
- **No backend change assumed:** all five endpoints and `frontend_origin` already exist in `copilot/api.py`; if any endpoint or CORS behaviour is missing, report before starting rather than changing the backend mid-feature.
- **No keys or secrets in `web/`:** only non-secret `NEXT_PUBLIC_API_URL` is read from environment; never commit `web/.env.local`.
- **Per-tab state:** a new tab starts with no token and no conversation; that matches "token kept only for the browser tab session".
- **Duplicate 24-hour sentence:** the backend already appends it; the page must not add it again or the customer sees it twice.
- **360px phone screen:** layout must be verified on a narrow screen, not just desktop.
- **Unique chat IDs:** every new chat and every new login must create a new unique chat ID; reusing `chat-1` across logins would mix conversations.
