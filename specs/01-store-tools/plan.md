# Plan: Store tools and privacy

- Spec: specs/01-store-tools/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build Feature 1 as plain Python, with no AI and no model. Write the tests for each acceptance criterion first, then build the code. `copilot/safety.py` holds the personal-data masking, and `copilot/store.py` holds order ID normalising and the `Store` class. `mask_pii` matches the 16-digit card pattern first, then CNIC, then email, then phone, so a card starting with 0300 becomes [CARD] (not a partial [PHONE]) and a CNIC like 12345-1234567-1 is never read as a phone number. Each `Store` loads the given data files read-only per instance and keeps its own tickets, refunds, refunded item lines, number counters and today date, so two stores never share state and tests pass `today="2026-12-21"` explicitly (no `.env` needed).

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/safety.py | new | `mask_pii(text)` for R5 labels and `mask_phone(phone)` for the R3 phone format |
| copilot/store.py | new | `normalize_order_id(text)` and `Store`: loads orders and products; orders, products, refunds and tickets (R1 to R18) |
| tests/test_store.py | new | one test per acceptance criterion R1-a to R18-d, plus edge-case tests |

## 3. Data
```
Raw order (data/orders.json), one of 25:
{"order_id": "QB-1001", "customer_name": "Ayesha Siddiqui", "phone": "0300-1234567",
 "area": "Gulshan-e-Iqbal", "note": "", "status": "delivered",
 "placed_on": "2026-12-19", "delivered_on": "2026-12-20",
 "items": [{"sku": "F-102", "qty": 2, "price": 260}],
 "delivery_fee": 150, "total": 3020}

Raw product (data/products.json), one of 20:
{"sku": "F-102", "name": "Fresh milk (1 litre)", "category": "fresh",
 "price": 260, "in_stock": true}

get_order("QB-1001") shape:
{"order_id": "QB-1001", "customer_name": "Ayesha Siddiqui", "phone": "0300-*****67",
 "area": "Gulshan-e-Iqbal", "note": "", "status": "delivered",
 "placed_on": "2026-12-19", "delivered_on": "2026-12-20",
 "items": [{"sku": "F-102", "name": "Fresh milk (1 litre)", "category": "fresh",
            "qty": 2, "price": 260, "line_total": 520}],
 "delivery_fee": 150, "total": 3020}

Per-store state (empty at start, never shared):
tickets = []                 # {"ticket_id": "T-0001", "summary": "Delivery was late",
                             #  "category": "delivery_problem", "priority": "high", "order_id": None}
refunds = []                 # {"refund_id": "RF-0001", "order_id": "QB-1001", "sku": "F-102",
                             #  "reason": "damaged", "amount": 520}
refunded_lines = set()       # item lines already refunded, e.g. "QB-1001|F-102"
next_ticket_number = 1
next_refund_number = 1
today = "2026-12-21"         # from today argument, else store_today()
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `normalize_order_id(text)` | text typed as an order ID | `"QB-1001"` or `None` | R1 |
| `mask_pii(text)` | any text (messages, notes, logs later) | same text with personal data replaced by `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]` | R4, R5 |
| `mask_phone(phone)` | one phone number like `0300-1234567` | masked phone like `0300-*****67` | R3 |
| `Store(data_dir="data", today=None)` | data folder and optional date text; `None` uses `store_today()` | a new store with orders, products, empty tickets and refunds, its own counters and today date | R2, R7 to R18 |
| `store.get_order(order_id)` | order ID in any R1 form | dict `{order_id, customer_name, phone, area, note, status, placed_on, delivered_on, items: [{sku, name, category, qty, price, line_total}], delivery_fee, total}` or `None` | R1 to R5 |
| `store.find_products(query)` | search text | list of at most 5 dicts `{sku, name, category, price, in_stock}`, first matches in products-file order | R6 |
| `store.check_refund(order_id, sku, reason)` | order ID, SKU, reason in any allowed spelling | `{"eligible": bool, "amount": int, "message": str}`; amount 0 when not eligible | R7 to R13 |
| `store.issue_refund(order_id, sku, reason)` | order ID, SKU, reason | `{"ok": True, "refund_id": "RF-0001", "amount": int}` or `{"ok": False, "error": str}` | R7 to R14 |
| `store.create_ticket(summary, category, priority, order_id=None)` | summary 1 to 200 chars, category, priority, optional order ID | `{"ok": True, "ticket_id": "T-0001"}` or `{"ok": False, "error": str}` | R15 to R17 |
| `store.list_tickets()` | none | list of `{ticket_id, summary, category, priority, order_id}` in creation order | R15, R17, R18 |
| `store.list_refunds()` | none | list of `{refund_id, order_id, sku, reason, amount}` in creation order | R14, R18 |

Private helpers inside `copilot/store.py` do the small jobs (SKU/reason normalising, the category table, the delivery-day limit, the number format); only the names above are the contract names.

## 5. Screens
No screens or terminal output in Feature 1. It is a plain-Python library checked through `tests/test_store.py`; the terminal chat in Feature 2 (`copilot/cli.py`) will call these functions later.

## 6. Test plan
All Feature 1 tests live in `tests/test_store.py` and never call the real model.

| Test name | Checks criterion | Test file |
|---|---|---|
| test_R1a_qb1001_becomes_QB1001 | R1-a | tests/test_store.py |
| test_R1b_other_typed_forms_become_QB1001 | R1-b | tests/test_store.py |
| test_R1c_malformed_ids_return_none | R1-c | tests/test_store.py |
| test_R2a_get_order_returns_full_order_for_QB1001 | R2-a | tests/test_store.py |
| test_R2b_out_for_delivery_order_has_no_delivered_date | R2-b | tests/test_store.py |
| test_R2c_unknown_order_returns_none | R2-c | tests/test_store.py |
| test_R3a_phone_shows_first4_and_last2 | R3-a | tests/test_store.py |
| test_R3b_different_phone_masked_same_way | R3-b | tests/test_store.py |
| test_R4a_note_phone_is_masked_in_QB1018 | R4-a | tests/test_store.py |
| test_R4b_note_email_is_masked_in_QB1025 | R4-b | tests/test_store.py |
| test_R4c_note_without_personal_data_is_unchanged | R4-c | tests/test_store.py |
| test_R4d_injection_note_stays_plain_text | R4-d | tests/test_store.py |
| test_R5a_phone_formats_become_PHONE_label | R5-a | tests/test_store.py |
| test_R5b_cnic_becomes_CNIC_label | R5-b | tests/test_store.py |
| test_R5c_email_masked_and_order_id_kept | R5-c | tests/test_store.py |
| test_R5d_card_with_spaces_or_dashes_becomes_CARD | R5-d | tests/test_store.py |
| test_R5e_text_without_personal_data_is_unchanged | R5-e | tests/test_store.py |
| test_R5f_16_digit_card_is_CARD_not_partial_PHONE | R5-f | tests/test_store.py |
| test_R6a_search_milk_returns_F102 | R6-a | tests/test_store.py |
| test_R6b_search_ignores_case_and_matches_name_part | R6-b | tests/test_store.py |
| test_R6c_search_g20_returns_first_5_in_file_order | R6-c | tests/test_store.py |
| test_R6d_search_tomatoes_shows_out_of_stock | R6-d | tests/test_store.py |
| test_R6e_search_by_sku_f101_returns_bananas | R6-e | tests/test_store.py |
| test_R6f_empty_and_blank_search_return_nothing | R6-f | tests/test_store.py |
| test_R6g_unknown_search_returns_nothing | R6-g | tests/test_store.py |
| test_R7a_out_for_delivery_order_cannot_be_refunded | R7-a | tests/test_store.py |
| test_R7b_packed_order_cannot_be_refunded | R7-b | tests/test_store.py |
| test_R7c_cancelled_order_cannot_be_refunded | R7-c | tests/test_store.py |
| test_R7d_placed_order_cannot_be_refunded | R7-d | tests/test_store.py |
| test_R7e_unknown_order_cannot_be_refunded | R7-e | tests/test_store.py |
| test_R7f_delivered_order_is_eligible_for_not_working | R7-f | tests/test_store.py |
| test_R8a_sku_matching_ignores_case | R8-a | tests/test_store.py |
| test_R8b_sku_not_on_order_is_refused | R8-b | tests/test_store.py |
| test_R9a_reason_ignores_case_and_accepts_space_or_dash | R9-a | tests/test_store.py |
| test_R9b_changed_mind_space_and_dash_accepted | R9-b | tests/test_store.py |
| test_R9c_unknown_reason_is_refused | R9-c | tests/test_store.py |
| test_R10a_damaged_wrong_item_missing_allowed_for_every_category | R10-a | tests/test_store.py |
| test_R10b_expired_allowed_for_fresh_and_grocery | R10-b | tests/test_store.py |
| test_R10c_expired_refused_for_household_and_electronics | R10-c | tests/test_store.py |
| test_R10d_not_working_allowed_for_electronics | R10-d | tests/test_store.py |
| test_R10e_not_working_refused_for_other_categories | R10-e | tests/test_store.py |
| test_R10f_changed_mind_allowed_for_grocery_and_household | R10-f | tests/test_store.py |
| test_R10g_changed_mind_refused_for_fresh_and_electronics | R10-g | tests/test_store.py |
| test_R11a_day_0_fresh_is_eligible | R11-a | tests/test_store.py |
| test_R11b_day_1_fresh_is_still_fine | R11-b | tests/test_store.py |
| test_R11c_day_2_fresh_is_too_late | R11-c | tests/test_store.py |
| test_R11d_day_7_non_fresh_is_still_fine | R11-d | tests/test_store.py |
| test_R11e_day_8_non_fresh_is_too_late | R11-e | tests/test_store.py |
| test_R11f_day_11_is_too_late | R11-f | tests/test_store.py |
| test_R11g_day_8_when_store_today_is_22_dec | R11-g | tests/test_store.py |
| test_R11h_today_before_delivery_date_is_refused | R11-h | tests/test_store.py |
| test_R12a_refund_is_quantity_times_price_without_delivery_fee | R12-a | tests/test_store.py |
| test_R12b_three_bread_line_amounts_540 | R12-b | tests/test_store.py |
| test_R12c_two_washing_powder_line_amounts_2200 | R12-c | tests/test_store.py |
| test_R12d_refused_item_has_amount_0 | R12-d | tests/test_store.py |
| test_R13a_refunded_line_is_not_eligible_again | R13-a | tests/test_store.py |
| test_R13b_refunded_line_refused_with_different_reason | R13-b | tests/test_store.py |
| test_R13c_other_line_in_same_order_still_refundable | R13-c | tests/test_store.py |
| test_R13d_same_sku_on_other_order_still_refundable | R13-d | tests/test_store.py |
| test_R14a_first_refund_gets_RF0001 | R14-a | tests/test_store.py |
| test_R14b_direct_issue_refund_rechecks_rules | R14-b | tests/test_store.py |
| test_R14c_refused_attempt_does_not_use_a_number | R14-c | tests/test_store.py |
| test_R14d_direct_issue_refund_refuses_each_broken_rule | R14-d | tests/test_store.py |
| test_R14e_list_refunds_shows_only_successful_refunds | R14-e | tests/test_store.py |
| test_R14f_valid_refunds_numbered_in_order | R14-f | tests/test_store.py |
| test_R15a_ticket_with_existing_order_succeeds | R15-a | tests/test_store.py |
| test_R15b_summary_1_and_200_chars_accepted | R15-b | tests/test_store.py |
| test_R15c_empty_and_201_char_summary_refused | R15-c | tests/test_store.py |
| test_R15d_ticket_order_id_is_normalised | R15-d | tests/test_store.py |
| test_R15e_ticket_with_unknown_or_invalid_order_refused | R15-e | tests/test_store.py |
| test_R15f_ticket_without_order_id_succeeds | R15-f | tests/test_store.py |
| test_R15g_whitespace_only_summary_refused | R15-g | tests/test_store.py |
| test_R16a_all_six_categories_accepted | R16-a | tests/test_store.py |
| test_R16b_all_four_priorities_accepted | R16-b | tests/test_store.py |
| test_R16c_unknown_category_refused | R16-c | tests/test_store.py |
| test_R16d_unknown_or_uppercase_priority_refused | R16-d | tests/test_store.py |
| test_R17a_three_tickets_numbered_T0001_to_T0003 | R17-a | tests/test_store.py |
| test_R17b_refused_ticket_does_not_use_a_number | R17-b | tests/test_store.py |
| test_R18a_two_new_stores_start_empty | R18-a | tests/test_store.py |
| test_R18b_tickets_and_refunds_not_shared_between_stores | R18-b | tests/test_store.py |
| test_R18c_refund_in_one_store_does_not_block_another | R18-c | tests/test_store.py |
| test_R18d_each_store_uses_its_own_today_date | R18-d | tests/test_store.py |
| test_edge_order_id_rejects_double_separator | Edge case (spec §5, R1) | tests/test_store.py |
| test_edge_sku_and_reason_outer_spaces_are_trimmed | Edge case (spec §5, R8, R9) | tests/test_store.py |
| test_edge_search_does_not_match_category | Edge case (spec §5, R6) | tests/test_store.py |

## 7. Risks
- Off-by-one in the delivery-day limit (delivery day = day 0). Tests cover day 0, 1, 2, 7, 8 and 11, a custom store today date, and today before the delivery date.
- Masking too little or too much (phone formats, emails, a 16-digit card being partly seen as a phone). Tests cover each label, an unchanged text, and the 16-digit card starting with 0300.
- Phone, CNIC, email and card patterns overlapping each other (a CNIC or a card read as a phone). Tests R5-b and R5-f cover this.
- Shared mutable state or counters leaking between stores if class attributes or globals are used. Each Store keeps its own lists, refunded lines, counters and today date; R18 tests use two stores.
- Using the wrong price or category (order line price for the refund amount, product file for name and category). Tests use multi-quantity lines with a delivery fee.
- Refused refunds or tickets still using a number or changing a list. Tests check that refused attempts leave counters and lists untouched.
- Tests needing `.env`: every test passes `today="2026-12-21"` explicitly (or its own date), so no test calls `store_today()` unless it sets the environment itself.
- Changing the contract names or output shapes in TECH-REQUIREMENTS.md sections 4 and 5, which the lead's hidden tests use.
