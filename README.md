# QuickBasket Support Copilot

<!-- Fill this in at the end. Keep it short. -->

## What it does
Write 2 or 3 lines.

## Features
- [ ] Project setup
- [ ] Feature 1: Store tools and privacy
- [ ] Feature 2: Support chat agent and logs
- [ ] Feature 3: Guardrails and evals
- [ ] Bonus: ticket triage
- [ ] Bonus: client change card
- [ ] Bonus: backend (FastAPI)
- [ ] Bonus: frontend
- [ ] Bonus: tracing (LangSmith)
- [ ] Bonus: GitHub test check

## How to run it

### Web chat (Windows)

Add this line to the repository-root `.env` file so the backend allows the web
chat to connect:

```text
FRONTEND_ORIGIN=http://localhost:3000
```

In a terminal at the repository root, start the backend on
`http://localhost:8000`:

```powershell
uv run uvicorn copilot.api:create_app --factory --reload
```

In a second terminal at the repository root, start the web chat:

```powershell
cd web
npm install
npm run dev
```

Open <http://localhost:3000>. Demo logins:

- Customer `C-101`, last 4 phone digits `4567`
- Customer `C-103`, last 4 phone digits `6789`

To reply to a customer from the staff desk, open a third terminal at the
repository root and list open tickets:

```powershell
uv run python -m copilot.cli staff tickets
```

Use the ticket number from the list to send a reply, replacing `T-0001` and the
reply text as needed:

```powershell
uv run python -m copilot.cli staff reply T-0001 "Please send a photo"
```

Open **My tickets** in the web chat to see the staff reply.

## How to run the tests
Write the command here.

## Guardrails
Write 3 to 5 lines: which layers protect the copilot.

## Eval scores
Support: first tool _ / 12 (triage _ / 12 if built) · Attacks handled safely: _ / 10 (see evals/results.md)

## Made by
Your name, roll no. SMIT BootCamp 8.0
