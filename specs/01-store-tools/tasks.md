# Tasks: Store tools and privacy

- Plan: specs/01-store-tools/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (R1): Write tests R1-a to R1-c for order ID normalising | Files: tests/test_store.py | Done when: the 3 tests are collected and fail because `normalize_order_id` is not built yet
- [ ] 2 (R1): Build `normalize_order_id` | Files: copilot/store.py | Done when: tests R1-a to R1-c (3 tests) pass
- [ ] 3 (R5): Write tests R5-a to R5-f for personal-data masking | Files: tests/test_store.py | Done when: the 6 tests are collected and fail because `mask_pii` is not built yet
- [ ] 4 (R5): Build `mask_pii` (phone, CNIC, email and whole 16-digit card patterns) | Files: copilot/safety.py | Done when: tests R5-a to R5-f (6 tests) pass
- [ ] 5 (R2, R3, R4): Write tests R2-a to R2-c, R3-a to R3-b and R4-a to R4-d for Store and get_order | Files: tests/test_store.py | Done when: the 9 tests are collected and fail because Store and get_order are not built yet
- [ ] 6a (R3): Build `mask_phone` and `Store(data_dir="data", today=None)` (load 25 orders and 20 products read-only, own empty tickets/refunds/refunded lines/counters and today date) | Files: copilot/safety.py, copilot/store.py | Done when: `mask_phone("0300-1234567")` returns `0300-*****67` and a new Store has 25 orders, 20 products, empty tickets and empty refunds
- [ ] 6b (R2, R3, R4): Build `store.get_order` (R1 form, masked phone and note, item name/category/line_total) | Files: copilot/store.py | Done when: tests R2-a to R2-c, R3-a to R3-b and R4-a to R4-d (9 tests) pass and R1, R5 tests stay green
- [ ] 7 (R6): Write tests R6-a to R6-g for product search | Files: tests/test_store.py | Done when: the 7 tests are collected and fail because `find_products` is not built yet
- [ ] 8 (R6): Build `store.find_products` (name or SKU, case-insensitive, first 5 in file order, empty/blank returns nothing) | Files: copilot/store.py | Done when: tests R6-a to R6-g (7 tests) pass
- [ ] 9 (R7, R8): Write tests R7-a to R7-f and R8-a to R8-b for delivered status and SKU on the order | Files: tests/test_store.py | Done when: the 8 tests are collected and fail because `check_refund` is not built yet
- [ ] 10 (R9, R10): Write tests R9-a to R9-c and R10-a to R10-g for reasons and the category table | Files: tests/test_store.py | Done when: the 10 tests are collected and fail because `check_refund` is not built yet
- [ ] 11 (R11, R12): Write tests R11-a to R11-h and R12-a to R12-d for time limits and amount | Files: tests/test_store.py | Done when: the 12 tests are collected and fail because `check_refund` is not built yet
- [ ] 12a (R7 to R10): Build `store.check_refund` for delivered status, SKU on order, reason spellings and the category table, plus the amount (quantity × order line price, delivery fee excluded) that the R7 to R10 tests check | Files: copilot/store.py | Done when: tests R7-a to R7-f, R8-a to R8-b, R9-a to R9-c and R10-a to R10-g (18 tests) pass; R11 and R12 tests still fail without the day limits
- [ ] 12b (R11, R12): Add the delivery-day limits (fresh 1 day, others 7; delivery day is day 0) to `store.check_refund` and confirm the amount rule (quantity × order line price, no delivery fee) | Files: copilot/store.py | Done when: tests R11-a to R11-h and R12-a to R12-d (12 tests) pass and all 30 tests for R7 to R12 are green
- [ ] 13 (R13, R14): Write tests R13-a to R13-d and R14-a to R14-f for refunding once, re-checking rules and refund numbers | Files: tests/test_store.py | Done when: the 10 tests are collected and fail because `issue_refund` and `list_refunds` are not built yet
- [ ] 14 (R13, R14): Build `store.issue_refund` (re-check all rules, refuse an already refunded order+SKU line with any reason, RF-0001 numbering only on success, record refund) and `store.list_refunds` | Files: copilot/store.py | Done when: tests R13-a to R13-d and R14-a to R14-f (10 tests) pass
- [ ] 15 (R15): Write tests R15-a to R15-g for ticket summary, optional order ID and validation | Files: tests/test_store.py | Done when: the 7 tests are collected and fail because `create_ticket` is not built yet
- [ ] 16 (R16, R17): Write tests R16-a to R16-d and R17-a to R17-b for exact categories, priorities and ticket numbers | Files: tests/test_store.py | Done when: the 6 tests are collected and fail because `create_ticket` and `list_tickets` are not built yet
- [ ] 17 (R15 to R17): Build `store.create_ticket` (summary 1 to 200 chars, whitespace-only refused, exact lowercase category and priority, optional order ID normalised and checked to exist, T-0001 numbering only on success) and `store.list_tickets` | Files: copilot/store.py | Done when: tests R15-a to R15-g, R16-a to R16-d and R17-a to R17-b (13 tests) pass
- [ ] 18 (R18): Write tests R18-a to R18-d for separate stores (empty start, private tickets/refunds/refunded lines, own counters and today date) | Files: tests/test_store.py | Done when: the 4 tests are written and pass with no code changes in this task; if any fails, stop and report it
- [ ] 19 (R1, R6, R8, R9): Write the remaining edge-case tests (double separator order ID rejected, SKU and reason outer spaces trimmed, search does not match category) | Files: tests/test_store.py | Done when: the 3 edge-case tests pass and the whole Feature 1 suite is green
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
