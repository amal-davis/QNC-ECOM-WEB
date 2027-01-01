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

The store owns `PLANNER_ENABLED`, `SELLER_STATE_CODE`, `SHOW_SAMPLE_CONTENT`, storage, email, Celery and Redis. The planner reads them and never defines its own.

`SHOW_SAMPLE_CONTENT` (bool) says whether made-up sample content may show. It is True on dev and staging and False on production, and production refuses to start if it is True. The planner treats a missing setting as False. From planner v0.4.0, its sample-data command refuses to run when it is False.

### 11. Migrations and admin

- Planner migrations depend only on the initial migration of `accounts`.
- The planner registers its models in the store's Unfold admin under a "3D Planner" group.

### 12. Store functions the planner may call

Python functions for code on the server. None of them has a public URL. `calculate_gst` (section 5) and `create_order` (section 6) are described above.

**`core.tax.state_name(code: str) -> str`** returns the state or union territory for a GST state code, so `"32"` gives `"Kerala"`. It raises `ValueError` for an unknown code. The store's checkout uses the same function.

**`catalog.pricing.get_variant_prices(skus: list[str]) -> dict[str, VariantPrice]`** returns today's price and tax details for store variants, by SKU. `VariantPrice` is a frozen dataclass:

| Field | Type | Meaning |
|---|---|---|
| `unit_price` | `Decimal`, 2 places | What the customer pays today |
| `price_includes_tax` | bool | As in C1 |
| `hsn_code` | str | HSN or SAC code |
| `code_type` | str | `hsn` or `sac` |
| `gst_rate` | `Decimal` | A percentage |
| `unit` | str | `nos`, `rft`, `sqft` or `set` (C2) |
| `is_available` | bool | False when the variant is inactive, or tracked and out of stock. Made to order counts as available |

- Pass all the SKUs in one call: it makes one lookup for the whole list.
- It accepts up to 500 SKUs. More than that, or anything that isn't a list of strings, raises `ValueError`.
- SKUs must match exactly. Unknown SKUs are left out of the result.
- Coupons and delivery are never applied. They belong to the cart.
- Until the store's phase S2 it reads the sample catalogue, with placeholder tax codes, and only while `SHOW_SAMPLE_CONTENT` is True. With it False the result is empty. S2 replaces the inside with real products; the signature and the output stay the same.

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
| C12 | Planner prices from the store | Planner: v0.4.0, by 2026-12-31. Store: S2, date to be confirmed | **Agreed** | 2026-12-23 |
| C13 | 3D model details for the product page | The product 3D viewer (S4) | **Agreed** | 2026-12-23 |
| C14 | 3D model upload processing | The first planner release with 3D model uploads | **Agreed with amendments, pending Akhil's OK** | |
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

### C12. Planner prices from the store

**Status: Agreed on 2026-12-23.** Reviewed by Akhil.

- The planner's `CatalogueItem` gets an optional, unique `store_sku`. `CatalogueItemFinish` may also have a `store_sku`, for a finish sold as a separate store variant.
- The planner calls `catalog.pricing.get_variant_prices(skus)` (section 12) once per estimate, with all the `store_sku` values in the design.
- The planner also calls it for the catalogue list (`catalogue/?room=`), so the list shows store prices. Estimate figures come only from the estimate API (`estimate/`), which works them out with `core.tax.calculate_gst`.
- An item with a `store_sku` uses the store's `unit_price`, `price_includes_tax`, `hsn_code`, `code_type`, `gst_rate` and `unit`, and ignores the planner's own price fields. If its finish has its own `store_sku`, that variant's price is used and no planner surcharge is added.
- If an item has a `store_sku` but its chosen finish has none, the planner's finish surcharge is sent as a separate estimate line, with `price_includes_tax` False and the item's `hsn_code`, `code_type` and `gst_rate`. The store-priced line stays at the store's price.
- Quantities for store-priced items are worked out in the store's unit by the planner's pricing rules: `sqft` from the visible face area (end panels are priced by their side face), `rft` from the length, `nos` per piece, and `set` counted per set, like `nos`. A filler sold per piece counts as 1 per filler. If the store's unit can't be worked out for that item type, the item shows "Not available".
- A `store_sku` that is missing from the result, or has `is_available` False, shows "Not available", is left out of the estimate total and blocks issuing a quotation.
- Items without a `store_sku` (interior-only items, such as finishes and worktops priced per sqft or rft) keep the planner's own catalogue prices.
- **C1 note:** lines priced by the store send `price_includes_tax` as the store gives it. The rule "the planner always sends False" now covers only lines priced by the planner.
- Prices are fixed when a quotation is issued (P3). Later store price changes do not alter an issued quotation.
- The default place of supply comes from `settings.SELLER_STATE_CODE`, and its name from `core.tax.state_name`.
- The planner's next migration turns a blank `store_sku` into NULL before making it unique. SKUs are sent exactly as stored: they are case-sensitive.
- **Rounding:** `rft` is rounded up to the next 0.5 ft on the total length of identical items (600 mm = 2.0 ft); `sqft` is the exact area rounded up to 3 decimal places for each item, then multiplied by the number of items (600 × 2100 mm = 13.563 sq ft). Confirmed by Akhil; to be confirmed by QNC.
- Items that don't fit the room (outside the walls or above the ceiling) are left out of the estimate total with a `doesnt_fit` warning, together with their fittings and any hob or sink in them; issuing a quotation with a `doesnt_fit` item is refused (P3). Overlap between items is a P3 check.
- **Needed before:** the planner side in v0.4.0, by 31 December 2026. The store side (real products, phase S2): date to be confirmed.

**Addition to C12: prices shown before the estimate. Status: Agreed on 2026-12-28.** Reviewed by Akhil.

- Every price the planner shows outside the estimate includes GST and is labelled "incl. GST", the same as the shop. This covers the catalogue list, finish surcharges on swatches (shown as "+ ₹1,416 incl. GST"), fittings, sliding systems, lofts and every per-unit rate.
- Store-priced items show `unit_price` as `get_variant_prices` returns it.
- Planner-priced amounts are worked out on the server with `core.tax.calculate_gst`; the browser never works out money (C1).
- Per-unit rates read like "₹420 per sq ft incl. GST".
- The estimate keeps the full breakdown (taxable value, CGST and SGST or IGST).
- GST in the estimate is rounded per line, so "rate × quantity" can differ from the estimate line by a rupee or so; the estimate is the correct figure.
- This replaces the "price excluding GST" wording in the planner PRD (CAT-01).

### C13. 3D model details for the product page

**Status: Agreed on 2026-12-23.** Reviewed by Akhil.

- `planner.services.get_model_info(skus: list[str])` returns a dict from SKU to model details. The store passes the product's SKU and all its variants' SKUs in one call. Only active planner catalogue items with a processed model are returned; other SKUs are left out.
- Each result has `url`, `poster_url`, `size_bytes`, `matched_sku`, `ar_glb_url` and `ar_usdz_url`.
- `poster_url` is a 512 × 512 `.webp` thumbnail on a transparent background, used while the model loads.
- `ar_glb_url` and `ar_usdz_url` are `None` when there is no AR file, not `""`.
- The store uses the variant's own result, or else the product's. `matched_sku` shows which one it was.
- Models are 5 MB or less after compression. The planner refuses larger files instead of only warning.
- Models are at `planner/models/<sha256>.glb` and thumbnails at `planner/thumbs/<sha256>.webp` in the store's public media storage.
- The planner uploads them with the right content type (`.glb`: `model/gltf-binary`, `.usdz`: `model/vnd.usdz+zip`, `.webp`: `image/webp`) and `Cache-Control: public, max-age=31536000, immutable`.
- Textures inside the models are WebP (`EXT_texture_webp`), not KTX2. The viewer needs only the Meshopt decoder.
- The store's bucket needs a CORS rule that allows `GET` from the store's own domains (`docs/DEPLOYMENT.md` in the store repository).
- `get_model_url(sku)` stays until the store has moved to `get_model_info`.
- **Needed before:** the product 3D viewer, phase S4 (`docs/VIEWER_PLAN.md` in the store repository).

### C14. 3D model upload processing

**Status: Agreed with amendments, pending Akhil's OK.** The text below is the store's draft. It follows the planner repository at `a3432f8` (`docs/ARCHITECTURE.md` sections 8 and 9), because the store repository has no copy of Akhil's own C14 text. Akhil: please check it against yours.

**Uploads**

- Staff upload models in the admin: one `.glb` on a product's page, or a zip of several. Both need the permission "Can change catalogue item".
- One `.glb` may have 20 MB, by itself or in a zip. A zip may have 100 files and 100 MB, also when unpacked, counted while unpacking. Larger sets go in several zips.
- Only `.glb` files named after a product's SKU are used. A full path, `..`, a link or another archive anywhere in a zip refuses the whole zip. `__MACOSX/` folders, hidden files, `Thumbs.db` and `desktop.ini` are ignored.
- Originals stay in the store's `private` storage, under `planner/model-originals/`. Only a model that passes every check goes to public storage, at the addresses in C13.

**Processing**

- The Celery task `planner.tasks.process_model_asset` runs the planner's Node tool (`planner/asset_tool`) on the queue `planner`. It checks the file, then compresses it with Meshopt and WebP textures (C13).
- The check stops after 120 seconds and the file fails, with the reason. Celery ends the task after 180 seconds. Running the task twice is safe.
- The store runs a second worker for that queue, beside its usual one: `celery -A config worker -Q planner --concurrency=1 --loglevel=INFO -n planner@%h`. It needs Celery's normal pool, because `--pool=solo` has no time limits. Without this worker, uploads stay "Waiting".
- That worker's server needs Node.js 24 LTS, and `npm ci --omit=dev --ignore-scripts` in the installed `planner/asset_tool` folder after every install of the planner.

**Thumbnails**

- The server has no GPU, so a staff member's browser makes the 512 × 512 `.webp` thumbnail: on the product's page, or for all products at once under "Missing thumbnails".

**Amendments by the store**

1. **Without a broker.** "Without a configured Celery broker, the task runs inline" applies only when `DEBUG` is True. With the staging and production settings, the store refuses to start if `PLANNER_ENABLED` is True and no Celery broker is configured.
2. **Upload limit.** Nginx's `client_max_body_size` is about 110M only on the planner's admin upload URLs, never on all of the admin. The rest of the site stays at 25M. The exact paths are to be confirmed by Akhil: `<ADMIN_URL>/PLANNER-UPLOAD-PATH/` stands for them until then. Nginx's request buffering stays on, so a slow upload doesn't hold a Gunicorn worker.
3. **Memory.** The planner worker has its own systemd unit and runs with `--max-memory-per-child`. Suggested for a 4 GB server: `300000` (KiB, about 300 MB). That option counts only the Python process, and only after a task ends, so the unit also limits Python and Node together with `MemoryMax=1500M`.

**Needed before:** the first planner release with 3D model uploads.

---

## Change log

| Date | Change | Approved by |
|---|---|---|
| 2026-12-17 | First version: base contract, with C1 to C10 proposed | |
| 2026-12-17 | C1, C9 and C10 agreed. C2 agreed with a fixed unit list and `code_type`. C9 moved to the end of week 2 | Akhil, by message |
| 2026-12-21 | C8 agreed, with `dining` added (free placement, as for living) | Akhil, by message |
| 2026-12-22 | C11 added at Akhil's request | Akhil, by message |
| 2026-12-23 | v0.2.0 (07e37d9) installed and checked on store develop | |
| 2026-12-23 | C12 proposed (prices from the store); state_name and get_variant_prices added to Part A | |
| 2026-12-23 | v0.3.0 (272acc9) installed and checked on store develop | |
| 2026-12-23 | C12 final wording (catalogue prices, surcharge line, quantities); SHOW_SAMPLE_CONTENT added to Part A | |
| 2026-12-23 | C13 proposed (3D model details for the product page) | |
| 2026-12-23 | C12 agreed | Akhil |
| 2026-12-23 | C13 agreed | Akhil |
| 2026-12-28 | v0.4.0 (1e9e20d) installed and checked on store develop; C12 working | |
| 2026-12-28 | C12 addition proposed: catalogue list prices include GST | |
| 2026-12-28 | C12 addition agreed: all prices before the estimate include GST | Akhil |
| 2026-12-28 | v0.5.0 (ccbb9b0) installed and checked on store develop | |
| 2027-01-01 | C12: items that don't fit the room are left out of the estimate (`doesnt_fit`) | Proposed by Akhil |
| 2027-01-01 | C13: textures are WebP instead of KTX2; the viewer needs only the Meshopt decoder | Akhil |
| 2027-01-01 | v0.6.0 (b469115) installed and checked on store develop | |
| 2027-01-01 | C14 proposed with amendments (3D model upload processing) | |
