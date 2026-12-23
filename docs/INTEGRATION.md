# Integration contract: store and 3D Room Planner

Between the store track (this repo, owns the Django project and its deployment) and the planner track (Akhil, `planner` app).

**Master copy:** `docs/INTEGRATION.md` in the store repo. The planner repo keeps an identical copy.
**Changes:** by pull request, with Akhil's review. Nobody edits this file directly on `develop` or `main`.

- **Part A** is the base contract.
- **Part B** lists proposed changes. A proposal counts only when its status is Agreed. Where an agreed proposal and Part A differ, the proposal wins.

---

## Part A: Base contract

### 1. Users

The store creates `accounts.User` (email login and phone) as `AUTH_USER_MODEL` in the very first migration, before anything else.

### 2. Login

- Same-domain Django sessions.
- The login and register pages belong to the store and must support `?next=`.
- The planner API uses session authentication with CSRF.

### 3. Templates

- `base.html` has the blocks `title`, `meta`, `extra_head`, `content` and `extra_scripts`.
- `base_fullscreen.html` has the header only, no footer. It is for the 3D editor page.

### 4. Reserved URLs

- `/planner/` and `/api/planner/` belong to the planner.
- The store includes `planner.urls` there only when `settings.PLANNER_ENABLED` is True, so the store runs without the planner during early development.

### 5. GST

`core.tax.calculate_gst(lines, place_of_supply_state_code)` returns each line's taxable value, CGST, SGST and IGST, and the totals.

- Kerala to Kerala: CGST and SGST, half each. Kerala to another state: IGST.
- The seller state comes from `settings.SELLER_STATE_CODE` (Kerala is 32).
- Every line carries `hsn_code` and `gst_rate`.
- The store and the planner both use only this function. It has unit tests from week 1.

### 6. Orders

`orders.services.create_order(user, lines, source, external_ref, shipping_address, amount_due=None)` returns an unpaid `Order`.

- An order line can exist without a store product. Each line has: `product` (nullable FK), `sku`, `title`, `description`, `quantity`, `unit_price`, `hsn_code`, `gst_rate`, `meta` (JSON).
- The order has: `source` (`"store"` or `"planner"`), `external_ref` (the planner's quote number) and `amount_due` (for a booking advance, such as 20% of the total).

### 7. Payment

The URL name `orders:pay` (`/checkout/pay/<order-uuid>/`) takes any unpaid order through Razorpay. Store orders and planner orders use the same payment flow.

### 8. Signals

- `orders.signals.order_paid(order)` is sent exactly once, after the Razorpay webhook verifies payment. It is never sent on the browser callback alone.
- `order_status_changed(order, old, new)` is sent on every status change.

### 9. SKUs and 3D views

- Product and variant SKUs are unique and never reused.
- The planner may link its 3D items to a store SKU.
- The product page shows a 3D view when `planner.services.get_model_url(sku)` returns a URL, and only when `PLANNER_ENABLED` is True.

### 10. Settings

The store owns `PLANNER_ENABLED`, `SELLER_STATE_CODE`, storage, email, Celery and Redis. The planner reads them and never defines its own.

### 11. Migrations and admin

- Planner migrations depend only on the initial migration of `accounts`.
- The planner registers its models in the store's Unfold admin under a "3D Planner" group.

---

## Part B: Proposed changes

C1 to C9 use the same numbers as `DATA_MODEL.md` section 12.

| # | Subject | Needed before | Status | Agreed on |
|---|---|---|---|---|
| C1 | GST-inclusive or exclusive prices | S0 merge | **Agreed** | 2026-12-17 |
| C2 | Decimal quantities, units, HSN and SAC codes | S0 merge | **Agreed with changes** | 2026-12-17 |
| C10 | Separate page and API URL files | S0 merge | **Agreed** | 2026-12-17 |
| C9 | Stub planner release | End of week 2 | **Agreed, moved earlier** | 2026-12-17 |
| C8 | Room parameter in planner links | Week 4 | **Agreed, with dining added** | 2026-12-21 |
| C11 | Login next parameter | Login pages | **Agreed** (Akhil's request) | 2026-12-22 |
| C3 | One order per quote | S3 | Proposed | |
| C4 | Address format, billing address, GSTIN | S3 | Proposed | |
| C5 | Balance payments | S3 | Proposed | |
| C6 | What `order_paid` receivers may do | S3 | Proposed | |
| C7 | Payment confirmation when a webhook is missed | S3 | Proposed | |

### C1. Prices with or without GST

Every line passed to `calculate_gst` and `create_order` carries `price_includes_tax` (True or False). There is no default, and a missing value raises an error.

- The store always sends True.
- The planner always sends False, because the client's planner prices exclude GST.

**Rounding.** Tax is rounded to 2 decimals on each line, half up. Totals are the sum of the rounded lines. CGST and SGST are each rounded separately, so they are always equal.

### C2. Quantities, units and tax codes

| Line field | Rule |
|---|---|
| `quantity` | `Decimal`, up to 3 decimal places. Floats and longer values are rejected, not rounded |
| `unit` | One of `nos`, `rft`, `sqft`, `set`. Default `nos`. Used by `create_order` |
| `hsn_code` | The one code field. Holds an HSN or a SAC code |
| `code_type` | `hsn` or `sac`. Required, no default |

- The field keeps the name `hsn_code` from Part A, so nothing is renamed.
- `calculate_gst` ignores extra keys, so the same list of lines can go to both functions.
- Adding a unit to the list is a contract change.

### C3. One order per quote

`(source, external_ref)` is unique. Calling `create_order` again with the same lines and amount returns the existing unpaid order. Different lines or a different amount raises an error, so a changed quote needs a new revision number.

### C4. Addresses

`shipping_address` is a dict with the keys `name`, `phone`, `line1`, `line2`, `landmark`, `city`, `district`, `state_code`, `pincode`. `line2` and `landmark` may be blank.

`create_order` gets three optional arguments: `billing_address=None`, `company_name=""`, `customer_gstin=""`.

### C5. Balance payments

- `amount_due` means the amount payable now.
- `order_paid` is sent on the first payment only, so a planner order with a 20% advance sends it when the advance is paid.
- A new signal, `payment_received(order, payment)`, is sent for every payment.
- At launch, staff record the balance as an offline payment.

### C6. Receivers of `order_paid`

The signal runs inside a database transaction. Receivers do database work only. Emails, API calls and Celery tasks go through `transaction.on_commit`. If a receiver raises an error, its changes are undone and the signal is sent again later. The payment itself is not affected.

### C7. Missed webhooks

Payment may be confirmed by a verified webhook, or by our server checking the Razorpay API directly. The browser callback alone still never counts.

### C8. Room parameter

The planner accepts `/planner/?room=kitchen`, `?room=living`, `?room=bedroom` and `?room=dining`, and ignores unknown values. Dining uses free placement, as living does.

### C9. Stub release

By the end of week 2, Akhil tags `v0.1.0` with:

- the app skeleton and first migration
- both URL files (C10)
- `planner.services.get_model_url()` returning None
- a placeholder editor page
- a read-only deploy key on the repo

The store installs it on staging to test login, URLs, migrations and admin early.

### C10. Planner URL files

The planner provides two URL files, so page routes and API routes don't appear under both prefixes:

| File | Included at | Contains | `app_name` |
|---|---|---|---|
| `planner.urls` | `/planner/` | Editor and other pages | `planner` |
| `planner.api_urls` | `/api/planner/` | REST API only | `planner_api` |

Both are included only when `PLANNER_ENABLED` is True. This replaces the single `planner.urls` in section 4.

### C11. Login next parameter

The planner sends people to the login URL (`settings.LOGIN_URL`, `/accounts/login/`) with `next` set to where they were, URL-encoded, for example `next=%2Fplanner%2F%3Froom%3Dkitchen%26restore%3Ddraft` for `/planner/?room=kitchen&restore=draft`.

- Login and register keep the whole `next` value, including its query string, and send the person there once they are logged in. Register carries `next` through to the logged-in redirect.
- Only same-site paths are allowed (PRD ACC-02), checked with Django's `url_has_allowed_host_and_scheme`: no other hosts, no protocol-relative `//host`, no `javascript:`. Anything else falls back to the home page.

---

## Change log

| Date | Change | Approved by |
|---|---|---|
| 2026-12-17 | First version: base contract, with C1 to C10 proposed | |
| 2026-12-17 | C1, C9 and C10 agreed. C2 agreed with a fixed unit list and `code_type`. C9 moved to the end of week 2 | Akhil, by message |
| 2026-12-21 | C8 agreed, with `dining` added (free placement, as for living) | Akhil, by message |
| 2026-12-22 | C11 added at Akhil's request | Akhil, by message |
| 2026-12-23 | v0.2.0 (07e37d9) installed and checked on store develop | |
