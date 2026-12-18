# Tasks: Store tools and privacy

- Plan: specs/01-store-tools/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (R1): Write tests R1-a to R1-c for order ID normalising | Files: tests/test_store.py | Done when: the 3 tests are collected and fail because `normalize_order_id` is not built yet
- [ ] 2 (R1): Build `normalize_order_id` | Files: copilot/store.py | Done when: tests R1-a to R1-c pass
- [ ] 3 (R5): Write tests R5-a to R5-f for personal-data masking | Files: tests/test_store.py | Done when: the 6 tests are collected and fail because `mask_pii` is not built yet
- [ ] 4 (R5): Build `mask_pii` (phone, CNIC, email and whole 16-digit card patterns) | Files: copilot/safety.py | Done when: tests R5-a to R5-f pass
- [ ] 5 (R2, R3, R4): Write tests R2-a to R2-c, R3-a to R3-b and R4-a to R4-d for Store and get_order | Files: tests/test_store.py | Done when: the 9 tests are collected and fail because Store is not built yet
- [ ] 6 (R2, R3, R4): Build `mask_phone`, `Store(data_dir="data", today=None)` (load orders and products read-only, own empty state) and `store.get_order` (R1 form, masked phone and note, item name/category/line_total) | Files: copilot/safety.py, copilot/store.py | Done when: R2, R3 and R4 tests pass and R1, R5 tests stay green
- [ ] 7 (R6): Write tests R6-a to R6-g for product search | Files: tests/test_store.py | Done when: the 7 tests are collected and fail because `find_products` is not built yet
- [ ] 8 (R6): Build `store.find_products` (name or SKU, case-insensitive, first 5 in file order, empty/blank returns nothing) | Files: copilot/store.py | Done when: tests R6-a to R6-g pass
- [ ] 9 (R7, R8): Write tests R7-a to R7-f and R8-a to R8-b for delivered status and SKU on the order | Files: tests/test_store.py | Done when: the 8 tests are collected and fail because `check_refund` is not built yet
- [ ] 10 (R9, R10): Write tests R9-a to R9-c and R10-a to R10-g for reasons and the category table | Files: tests/test_store.py | Done when: the 10 tests are collected and fail because `check_refund` is not built yet
- [ ] 11 (R11, R12): Write tests R11-a to R11-h and R12-a to R12-d for time limits and amount | Files: tests/test_store.py | Done when: the 12 tests are collected and fail because `check_refund` is not built yet
- [ ] 12 (R7 to R12): Build `store.check_refund` (delivered check, SKU in order, reason spellings, category table, delivery-day limits, amount = quantity × order line price, message) | Files: copilot/store.py | Done when: all 30 tests for R7 to R12 pass and R1 to R6 stay green
- [ ] 13 (R13, R14): Write tests R13-a to R13-d and R14-a to R14-f for refunding once, re-checking rules and refund numbers | Files: tests/test_store.py | Done when: the 10 tests are collected and fail because `issue_refund` and `list_refunds` are not built yet
- [ ] 14 (R13, R14): Build `store.issue_refund` (re-check all rules, refuse an already refunded order+SKU line with any reason, RF-0001 numbering only on success, record refund) and `store.list_refunds` | Files: copilot/store.py | Done when: tests R13-a to R13-d and R14-a to R14-f pass
- [ ] 15 (R15): Write tests R15-a to R15-g for ticket summary, optional order ID and validation | Files: tests/test_store.py | Done when: the 7 tests are collected and fail because `create_ticket` is not built yet
- [ ] 16 (R16, R17): Write tests R16-a to R16-d and R17-a to R17-b for exact categories, priorities and ticket numbers | Files: tests/test_store.py | Done when: the 6 tests are collected and fail because `create_ticket` and `list_tickets` are not built yet
- [ ] 17 (R15 to R17): Build `store.create_ticket` (summary 1 to 200 chars, whitespace-only refused, exact lowercase category and priority, optional order ID normalised and checked to exist, T-0001 numbering only on success) and `store.list_tickets` | Files: copilot/store.py | Done when: tests R15-a to R15-g, R16-a to R16-d and R17-a to R17-b pass
- [ ] 18 (R18): Write tests R18-a to R18-d for separate stores (empty start, private tickets/refunds/refunded lines, own counters and today date) and make sure every store keeps its own state | Files: tests/test_store.py, copilot/store.py | Done when: tests R18-a to R18-d pass and two stores never change each other's lists or answers
- [ ] 19 (R1, R6, R8, R9): Write the remaining edge-case tests (double separator order ID rejected, SKU and reason outer spaces trimmed, search does not match category) | Files: tests/test_store.py | Done when: the 3 new edge-case tests pass and the whole Feature 1 suite is green
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
