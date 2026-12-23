# Planner v0.2.0: review for Akhil

Checked on 23 December 2026 on the store branch `feature/planner-v020` (from `develop`), with the planner pinned to commit `07e37d9` (tag `v0.2.0`), on MySQL 8.4. File paths are in the planner repository unless they say "store".

v0.2.0 installs cleanly and works with the store. This file lists one risk and four mismatches with `docs/INTEGRATION.md`. Nothing in the planner was changed.

## Risk: `planner_load_placeholders` can run on production

`backend/planner/management/commands/planner_load_placeholders.py` creates or resets 17 products, 4 finishes and 2 worktop materials. All are active, with made-up prices, HSN code and GST rate.

- The command checks no setting. In a test database it ran with `SHOW_SAMPLE_CONTENT` and `DEBUG` both False.
- The changelog says not to run it on production, but nothing enforces that. The products would show in the editor and be priced in real estimates.

**Request:** make the command stop with an error, before it writes anything, unless it runs in local development (for example, unless `settings.DEBUG` is True). Until then the store's rule is never to run it on any server, staging included (store: `docs/DEPLOYMENT.md`). The v0.2.0 changelog suggests running it on staging, so please change that line too, or agree with us how staging gets its test data.

## Mismatches with INTEGRATION.md

| # | Contract | What we found | Who acts |
|---|---|---|---|
| 1 | Header: "The planner repo keeps an identical copy" | The planner's `docs/INTEGRATION.md` has no C11 (login `next` parameter) and no change-log row for it. The code does follow C11 | Akhil: copy the store's file again |
| 2 | Section 10: the planner reads the store's settings, including `SELLER_STATE_CODE` | The estimate's default place of supply is a fixed `"32"` (`DEFAULT_PLACE_OF_SUPPLY` in `backend/planner/api/views.py`). The estimate panel's text, "GST shown for delivery in Kerala", is fixed too (`frontend/src/app/EstimatePanel.tsx`). The result is right today, because the seller state is Kerala | Akhil: use `settings.SELLER_STATE_CODE` as the default |
| 3 | Section 9: the product page shows a 3D view when `planner.services.get_model_url(sku)` returns a URL | The store's product page does not call it yet, so no 3D view shows | Store |
| 4 | Section 9: the planner may link its 3D items to a store SKU. Where planner prices come from is not written down | Prices come from the planner's own tables (`CatalogueItem.price`, `Finish.surcharge`, `WorktopMaterial.rate_per_rft`), not from store products. `store_sku` links only the 3D model, so a product sold in both places could show two different prices | Both: confirm this is intended, and write it in the contract |

## What was checked and matches

- **Migrations:** 0001 depends only on the user model; 0002 and 0003 only on earlier planner migrations.
- **C1 and C2:** all GST comes from `core.tax.calculate_gst`, rounded on each line. No GST maths was found in the planner's backend or editor source. Lines send `price_includes_tax=False`, a `code_type`, and the units `nos`, `rft`, `sqft` and `set`.
- **C8 and C10:** the four rooms are accepted and unknown ones ignored. Page and API URLs do not appear under both prefixes.
- **C11:** the editor sends people to `/accounts/login/?next=...` with the address URL-encoded, and logging in returns to the full address. The editor's part was checked by reading its code, not in a browser.
- **Page, static files and admin:** the editor uses `base_fullscreen.html`, its files load from the store's static path with no name clashes, and its models are under "3D Planner".
- **Tests:** the planner's 131 backend tests ran with 128 passed and 3 skipped, because those need the planner's repository. That test file passes when run from a copy of the tag. The store's 1349 tests pass with the planner on, and with it off while installed.

Not checked: the editor in a browser, and the planner's frontend tests. C3 to C7 (orders and payments) are still proposals, and v0.2.0 has no code for them.
