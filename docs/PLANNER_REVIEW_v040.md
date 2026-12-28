# Planner v0.4.0: review for Akhil

Checked on 28 December 2026 with the planner pinned to commit `1e9e20d` (tag `v0.4.0`), on MySQL 8.4. File paths are in the planner repository unless they say "store".

v0.4.0 installs cleanly and store prices (C12) work. This file lists three mismatches with `docs/INTEGRATION.md` and one question. Nothing in the planner was changed.

**Akhil has answered.** The three mismatches are agreed and go into planner v0.5.0. He confirmed the rounding rule, which QNC still has to confirm. His answers are under each point.

| # | Contract | Subject | What we asked for | Status |
|---|---|---|---|---|
| 1 | Section 5 | The editor's preview does GST maths | Remove it, or agree an exception with us | **Agreed, planner v0.5.0** |
| 2 | C12 | The catalogue list doesn't show "Not available" | Mark these products in the list | **Agreed, planner v0.5.0** |
| 3 | C12 | No fallback for a unit that can't be worked out | Treat it as "Not available" | **Agreed, planner v0.5.0** |
| 4 | C12 | Rounding of `rft` and `sqft` | Confirm the rule, so it can go to QNC | Confirmed by Akhil; to be confirmed by QNC |

## 1. The editor's preview does GST maths

**Contract:** section 5 says the store and the planner both use only `core.tax.calculate_gst`.

**What we found:** `beforeTax()` in `frontend/src/engine/estimatePreview.ts` (line 115) takes the GST out of store prices that include it, with its own copy of the `calculate_gst` rounding. The result is the subtotal shown while an estimate is updating. `docs/PRICING_RULES.md` section 1 describes this as an exception, but `INTEGRATION.md` doesn't have one.

The effect is small. The server's figures replace the preview, and all GST on the server comes from `calculate_gst`. The risk is that a later change to the store's rounding would not reach this copy.

**Request:** one of these:

- Remove the calculation. For example, keep the last server subtotal, muted, until the new one arrives, as the panel already does for GST and the total.
- Or propose the exception as a change to `INTEGRATION.md`, limited to the preview subtotal.

**Answer (Agreed, planner v0.5.0):** the browser stops working out any money. Figures come only from the estimate API (`calculate_gst`). While a new estimate is on its way, the last figures stay dimmed with "Updating…".

## 2. The catalogue list doesn't show "Not available"

**Contract:** C12 says an item whose `store_sku` is missing from the store's result, or has `is_available` False, shows "Not available".

**What we found:** the estimate does this correctly: "Tall unit 600: Not available in the store right now", left out of the total. The catalogue list does not. `ProductList` in `frontend/src/app/CatalogueSection.tsx` shows each product's name, size and "Add" button, and doesn't use the `available` value that `catalogue/` already returns. Customers can add a product and only then learn that it can't be bought.

The list also shows no prices, although the planner's `docs/PRD.md` (CAT-01) says it has a price excluding GST.

**Request:**

- Show "Not available" on these products in the list, and tell us whether "Add" should still work for them.
- Tell us whether prices in the list are planned, and for which release. Store prices include GST, so CAT-01's "price excluding GST" needs a decision too.

**Answer (Agreed, planner v0.5.0):** the catalogue list shows the store price. Unavailable items (unknown SKU, out of stock, samples off) are greyed with "Not available" and can't be added.

## 3. No fallback for a unit that can't be worked out

**Contract:** C12 says that if the store's unit can't be worked out for an item type, the item shows "Not available".

**What we found:** `_quantity()` in `backend/planner/services/pricing.py` (line 531) handles `sqft` and `rft`, and counts everything else per piece. The four agreed units all work, so nothing is wrong today. If a new unit is ever added, or a wrong value arrives, the item would be priced per piece without a warning.

**Request:** accept only `nos`, `set`, `sqft` and `rft`, and give any other unit the `not_available` warning, with a test.

**Answer (Agreed, planner v0.5.0):** a store unit that the planner can't work out for that item type shows "Not available". It was a bug.

## 4. Question: rounding of `rft` and `sqft`

**Contract:** C12 says `rft` is worked out from the length and `sqft` from the visible face area. It doesn't mention rounding.

**What we found:**

| Unit | What the planner does | Example |
|---|---|---|
| `rft` | Adds up the length of identical items, then rounds up to the next half foot (`running_feet()` in `backend/planner/services/worktops.py`) | One 600 mm unit (1.969 ft) is charged as 2.0 ft. Two (3.937 ft) are charged as 4.0 ft. A 100 mm filler (0.328 ft) is charged as 0.5 ft |
| `sqft` | Rounds the face of each item up to 3 decimals, then multiplies by the number of items (`square_feet()` in `backend/planner/models/catalogue.py`) | A 600 × 2100 mm front is 13.563 sq ft. Two are 27.126 sq ft |

The same `rft` rule applies to items at the store's price, so the customer can pay for up to half a foot more than the length.

**Request:** tell us where the half-foot rule comes from (the client, or your own choice), and whether you mean it to apply to store prices as well as worktops. We have added it to C12 as an open question for QNC to confirm.

**Answer:** Akhil confirmed the rule as described above. It is written in C12 of `INTEGRATION.md`, and QNC still has to confirm it.
