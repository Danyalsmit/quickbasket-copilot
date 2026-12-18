# Tasks: Store tools and privacy

- Plan: specs/01-store-tools/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.
> Every task is tests-first overall: no code task comes before Task 1.

- [ ] 1 (R1 to R18): Write ALL tests in tests/test_store.py: one test for every acceptance criterion R1-a to R18-d in spec.md section 4, plus the 3 edge-case tests. Name each test with its ID. | Files: tests/test_store.py | Done when: every criterion has a test, all tests fail (red), committed as "Tests: store tools (failing)"
- [ ] 2 (R1): Build normalize_order_id. | Files: copilot/store.py | Done when: R1 tests pass. Commit after this task.
- [ ] 3 (R5): Build mask_pii (match card before phone, CNIC before phone). | Files: copilot/safety.py | Done when: R5 tests pass. Commit after this task.
- [ ] 4 (R2, R3, R4): Build mask_phone, Store(data_dir="data", today=None) and get_order. | Files: copilot/safety.py, copilot/store.py | Done when: R2, R3, R4 tests pass. Commit after this task.
- [ ] 5 (R6): Build find_products. | Files: copilot/store.py | Done when: R6 tests pass. Commit after this task.
- [ ] 6 (R7 to R10, R12): Build check_refund with delivered status, SKU on order, reason spellings, category table, and the amount (quantity x order line price, delivery fee never included). | Files: copilot/store.py | Done when: R7 to R10 tests and R12 tests pass. Commit after this task.
- [ ] 7 (R11): Add only the delivery-day limits (fresh 1 day, others 7, delivery day is day 0, today before delivery is refused) to check_refund. | Files: copilot/store.py | Done when: R11 tests pass and R7 to R10, R12 stay green. Commit after this task.
- [ ] 8 (R13, R14): Build issue_refund and list_refunds. | Files: copilot/store.py | Done when: R13, R14 tests pass. Commit after this task.
- [ ] 9 (R15 to R17): Build create_ticket and list_tickets. | Files: copilot/store.py | Done when: R15 to R17 tests pass. Commit after this task.
- [ ] 10 (R18): Check each Store keeps its own state. | Files: copilot/store.py | Done when: R18 tests pass and the whole suite is green. Commit after this task.
- [ ] Last: run `uv run pytest`, set the spec Status to Done. | Done when: all tests are green.
