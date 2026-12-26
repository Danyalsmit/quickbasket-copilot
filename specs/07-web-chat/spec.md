# Spec: Customer web chat

- Feature: 07 Customer web chat (W1 to W8)
- Status: Draft
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket's customers need to chat with the customer assistant directly on the website: log in, ask about orders, products, refunds and the help center, get tickets handed to the team, and view their own tickets — all through the existing backend endpoints, with no keys or secrets on the page. The session token is kept only for the browser tab session.

## 2. User stories
- As a customer, I want to log in with my customer ID and the last 4 digits of my phone number, so that I can start a chat tied to my own account. The token is kept only for the browser tab session.
- As a customer, I want to send messages and see the assistant's replies with a typing indicator while it works, so that I know when a reply is coming.
- As a customer, I want to see the sources under each answer, so that I know where the answer came from.
- As a customer, I want to see the ticket number and status when a ticket is created for me, so that I can refer to it later.
- As a customer, I want to see my own tickets with their status and staff reply, so that I can follow up on my issues.
- As a customer, I want to hand the chat to a person with one button, so that a human can take over when needed.
- As a customer, I want to start a new chat or log out, so that I can begin fresh or end my session.
- As QuickBasket, I want the web page to contain no API keys or secrets and to talk only to our backend, and to work on a phone-sized screen, so that customer data and keys stay safe.

## 3. Rules
- W1: A login screen asks for customer ID and the last 4 phone digits, and shows a clear message when the login fails. Wrong ID and wrong digits get the same message, so nobody can guess which customer IDs exist.
- W2: A chat screen shows the conversation, a message box and a Send button. While the assistant works, the button is disabled and a "typing…" note shows.
- W3: Policy answers come only from help-center search results, and order facts come only from tools. Under each answer that has sources, the sources are shown, e.g. "From: Refund policy › Fresh items". Answers without sources show no source line.
- W4: When a ticket is created, the chat shows its number and status, and ends with "Our team replies within 24 hours."
- W5: A "My tickets" view lists the customer's own tickets with ticket number, status, summary, order ID and staff reply. Never internal notes, never another customer's tickets.
- W6: A "Talk to a person" button hands the chat to our team with reason `asked_for_human`; the assistant creates or reuses a ticket for it through `POST /api/chat`.
- W7: A "New chat" button starts a fresh chat with a new chat ID. A "Log out" button clears the token and returns to the login screen.
- W8: The page has no API keys or secrets in it and only talks to our backend on http://localhost:8000 using the existing endpoints only. It works on a phone-sized screen.

## 4. Acceptance criteria
- W1-a: Given the login screen is open, when the customer enters customer ID `C-101` and last-4 digits `4567` and clicks Log in, then the page calls `POST /api/login` with `{"customer_id": "C-101", "last4": "4567"}`, receives `200 {"token", "customer_id": "C-101", "name": "..."}`, keeps the token for the browser tab session, and the chat screen opens.
- W1-b: Given the login screen, when the customer enters a wrong customer ID or wrong last-4 digits and clicks Log in, then `POST /api/login` returns `401 {"detail": "Wrong customer ID or digits."}` and the screen shows exactly that one message — the same message whether the ID or the digits were wrong, so no customer ID can be guessed.
- W2-a: Given C-101 is logged in on the chat screen, when she types "Where is my order QB-1001?" and clicks Send, then the Send button is disabled and "typing…" shows while `POST /api/chat` runs with a new unique chat ID; when the reply arrives, the button is enabled again and both messages appear in the conversation.
- W3-a: Given C-103's answer about fresh items came from `search_help` and the reply carries sources `["Refund policy › Fresh items"]`, when the answer is shown, then directly under it the source line reads "From: Refund policy › Fresh items". And given an answer about an order that came from `get_my_orders` and carries no sources, then no source line is shown under it.
- W4-a: Given C-103 sends "I want to talk to a person" through `POST /api/chat`, when ticket `T-0001` with status `open` is created, then the chat shows "Ticket T-0001 — open" and ends with "Our team replies within 24 hours."
- W5-a: Given C-101 clicks "My tickets" and `GET /api/tickets` returns `{"tickets": [{"ticket_id": "T-0001", "status": "waiting_on_customer", "summary": "Milk was spoiled", "order_id": "QB-1001", "staff_reply": "Please send a photo"}]}`, when the view loads, then only C-101's tickets are listed with ticket number, status, summary, order ID and staff reply; internal notes and other customers' tickets are absent.
- W6-a: Given C-103 clicks "Talk to a person", when the chat sends "I want to talk to a person" through `POST /api/chat`, then the backend sets reason `asked_for_human`, creates or reuses a ticket through T7, and if C-103 already has an open `asked_for_human` ticket the same ticket number is returned; the chat shows its number and status.
- W7-a: Given C-101 is mid-chat and clicks "New chat", when the chat resets, then the conversation is cleared and a new chat ID is used for the next `POST /api/chat`; when C-101 clicks "Log out", then the token is cleared and the login screen shows again.
- W7-b: Given C-101's session token is invalid or missing, when she sends `POST /api/chat`, `POST /api/logout` or `GET /api/tickets`, then the backend returns `401` and the chat clears the token and shows the login screen again.
- W8-a: Given the page source is checked, when the web chat is inspected, then it contains no API keys or secrets (no Gemini key, no Qdrant key) and every network call goes only to the backend endpoints `GET /api/health`, `POST /api/login`, `POST /api/logout`, `POST /api/chat`, `GET /api/tickets` on http://localhost:8000.
- W8-b: Given the page is opened on a phone-sized screen, when the login screen, chat screen and My tickets view are checked on a 360px wide screen, then they fit and the message box and Send button are usable.

## 5. Edge cases
- Tool error: when a tool or the help center breaks, the backend creates a `tool_error` ticket immediately and the chat shows that reply with its ticket number and status; the page never crashes or shows a raw error.
- Backend unreachable: when `POST /api/chat` cannot reach the backend, the chat shows an apology only and does not invent an answer or a ticket.
- Rate limit: after more than 20 messages in 10 minutes (G15), `POST /api/chat` returns `429` with a polite message and the chat shows it (G15 behaviour can only be tested after Feature 8).
- Locked account: after 5 wrong logins for one customer ID within 10 minutes (G16), that ID is locked for 10 minutes and login shows a lock message (G16 behaviour can only be tested after Feature 8).
- Empty message: clicking Send with an empty or whitespace-only message does not call `POST /api/chat` and shows nothing new.

## 6. Not included
- Real payments, SMS, WhatsApp or email
- Real sign-up, passwords or password reset (the login is a pretend login)
- Uploading new help pages from the website
- A staff web page, staff login or staff roles (bonus)
- Streaming replies (bonus)
- Deploying the backend and web chat online (bonus)
- Automated web tests; Feature 7 is verified with a manual checklist in tasks.md

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Where is the session token kept? | Only for the browser tab session; cleared on logout or on a 401. |
| Are there automated web tests? | No. Feature 7 is verified with a manual checklist in tasks.md. |

## 8. Change log
- v1 (2026-12-26): first version
