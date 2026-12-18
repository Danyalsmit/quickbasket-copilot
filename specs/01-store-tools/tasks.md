# Tasks: Store tools and privacy

- Plan: specs/01-store-tools/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (R1): Write tests R1-a to R1-c, then build `normalize_order_id` | Files: tests/test_store.py, copilot/store.py | Done when: the 3 tests fail before the code, then pass after it
- [ ] 2 (R5): Write tests R5-a to R5-f, then build `mask_pii` | Files: tests/test_store.py, copilot/safety.py | Done when: the 6 tests fail before the code, then pass after it
- [ ] 3 (R2, R3, R4): Write tests R2-a to R2-c, R3-a to R3-b and R4-a to R4-d, then build `mask_phone`, `Store(data_dir="data", today=None)` and `get_order` | Files: tests/test_store.py, copilot/safety.py, copilot/store.py | Done when: the 9 tests fail before the code, then pass after it
- [ ] 4 (R6): Write tests R6-a to R6-g, then build `find_products` | Files: tests/test_store.py, copilot/store.py | Done when: the 7 tests fail before the code, then pass after it
- [ ] 5 (R7 to R10): Write tests R7-a to R7-f, R8-a to R8-b, R9-a to R9-c and R10-a to R10-g, then build `check_refund` with delivered status, SKU on order, reason spellings and the category table | Files: tests/test_store.py, copilot/store.py | Done when: the 18 tests fail before the code, then pass after it
- [ ] 6 (R11, R12): Write tests R11-a to R11-h and R12-a to R12-d, then add the delivery-day limits (fresh 1 day, others 7; delivery day is day 0) and the amount (quantity × order line price) to `check_refund` | Files: tests/test_store.py, copilot/store.py | Done when: the 12 tests fail before the code, then pass after it
- [ ] 7 (R13, R14): Write tests R13-a to R13-d and R14-a to R14-f, then build `issue_refund` (re-check all rules, refund each order+SKU line once, RF-0001 numbering only on success) and `list_refunds` | Files: tests/test_store.py, copilot/store.py | Done when: the 10 tests fail before the code, then pass after it
- [ ] 8 (R15 to R17): Write tests R15-a to R15-g, R16-a to R16-d and R17-a to R17-b, then build `create_ticket` and `list_tickets` (summary 1 to 200 chars, whitespace-only refused, exact categories and priorities, optional order ID normalised and checked, T-0001 numbering only on success) | Files: tests/test_store.py, copilot/store.py | Done when: the 13 tests fail before the code, then pass after it
- [ ] 9 (R18): Write tests R18-a to R18-d and make sure each `Store` has its own tickets, refunds, refunded lines, counters and today date | Files: tests/test_store.py, copilot/store.py | Done when: the 4 tests pass and two stores never change each other's lists or answers
- [ ] 10 (R1, R6, R8, R9): Write the remaining edge-case tests (double separator order ID rejected, SKU and reason outer spaces trimmed, search does not match category) | Files: tests/test_store.py | Done when: the 3 edge-case tests pass and the whole Feature 1 suite is green
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
