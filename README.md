# QuickBasket Support Copilot

## What it does
A customer support assistant for QuickBasket. Customers log in, chat about
their orders and help topics, and track support tickets.

## Live demo
- Web chat: https://web-nine-green-85.vercel.app
- Backend health: https://quickbasket-copilot-seven.vercel.app/api/health

Demo logins (sample data):
- Customer `C-101`, last 4 phone digits `4567`
- Customer `C-103`, last 4 phone digits `6789`

Note: login sessions are kept in memory, so you may need to log in again.

## Features
- [x] Project setup
- [x] Feature 1: Store tools and privacy
- [x] Feature 2: Support chat agent and logs
- [x] Feature 3: Guardrails and evals
- [x] Bonus: ticket triage
- [ ] Bonus: client change card
- [x] Bonus: backend (FastAPI)
- [x] Bonus: frontend
- [ ] Bonus: tracing (LangSmith)
- [x] Bonus: GitHub test check

## How to run it (Windows)

Add this line to the `.env` file in the repository root:

```text
FRONTEND_ORIGIN=http://localhost:3000
```

Start the backend from the repository root:

```powershell
uv run uvicorn copilot.api:create_app --factory --reload
```

Start the web chat in a second terminal:

```powershell
cd web
npm install
npm run dev
```

Open <http://localhost:3000> and use a demo login.

Staff replies (third terminal, repository root):

```powershell
uv run python -m copilot.cli staff tickets
uv run python -m copilot.cli staff reply T-0001 "Please send a photo"
```

Open **My tickets** in the web chat to see the reply.

## How to run the tests
```powershell
uv run pytest
```

## Guardrails
- The customer ID comes from the login token, not from the chat message.
- 5 wrong login attempts in 10 minutes lock the ID for 10 minutes.
- Chat messages are rate limited per customer.
- Some messages are automatically handed over to the support team as tickets.

## Eval scores
See `evals/results.md`.

## Made by
Danyal Khan, 03169367630. SMIT BootCamp 8.0