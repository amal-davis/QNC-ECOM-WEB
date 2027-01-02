# Data model: Furniture store and website

Status: draft for review
Read with: `PRD.md` (requirement IDs such as PAY-03) and `INTEGRATION.md` (planner contract)

Covers accounts, core, catalog, cart, orders, payments and content, plus the few tables in notifications. Planner tables (`planner_*`) belong to Akhil.

---

## 1. Conventions

| Topic | Rule |
|---|---|
| Database | MySQL 8.4 LTS, `utf8mb4`, collation `utf8mb4_0900_ai_ci`, InnoDB, strict mode |
| Primary keys | `BigAutoField`. Anything in a public URL uses a separate `uuid` field |
| Money | `DecimalField(max_digits=12, decimal_places=2)` in rupees. Never float. Convert to paise only when calling Razorpay |
| GST rate | `DecimalField(5, 2)` as a percentage, so 18% is `18.00` |
| Quantity | `PositiveIntegerField` in the cart. `DecimalField(10, 3)` on order lines, because planner items can be sold by area or length |
| Dates | Timezone-aware, stored in UTC |
| Timestamps | Every table has `created_at` and `updated_at` (from `core.TimeStampedModel`). Not repeated below |
| Choices | `TextChoices`, stored as lower-case strings |
| State | Two-digit GST state code as text, such as `"32"`. Never a state name |
| Phone | Stored as `+91XXXXXXXXXX` |

### MySQL points that affect the models

1. **No conditional unique constraints.** Django skips `UniqueConstraint(condition=...)` on MySQL. "One default address per user" and "one default variant per product" are enforced in a service function inside a transaction, with a test.
2. **Collation ignores case.** Good for emails and SKUs. Wrong for gateway IDs, so every Razorpay ID column uses `db_collation="utf8mb4_bin"`.
3. **Unique text columns stay at 255 characters or less.** Longer values, such as push tokens, get a SHA-256 hash column that carries the unique constraint.
4. **Migrations don't roll back.** A failed migration can leave half its changes behind. Back up before every production migrate, and keep migrations small.
5. **Unique columns allow many NULLs.** Several constraints below rely on this.

### App dependencies

```
core  <-  accounts  <-  catalog  <-  orders  <-  payments
                           ^            ^
                           |            +----- cart, notifications
                           +------------------ content, cart, notifications

planner  ->  accounts (initial migration only), core.tax, catalog.pricing, orders.services, orders.signals
```

Imports follow the arrows only. To react in the other direction, use signals. The one exception: the pay view in `orders` calls `payments.services`.

---

## 2. core

No customer data. Shared tools and settings.

### SiteSettings (one row)

| Field | Type | Notes |
|---|---|---|
| business_name, legal_name | char 150 | Legal name appears on invoices |
| gstin | char 15, blank | May be blank until the client supplies it. If filled: valid GSTIN format and check character, and the first two digits must equal `settings.SELLER_STATE_CODE`. Checked on save |
| address fields | char | line1, line2, city, district, pincode |
| phone, whatsapp_number, email | char, email | Used site-wide. `whatsapp_number` may be blank |
| opening_hours | char 120, blank | Short text, such as "Monday to Saturday, 9:30 am to 8 pm". Shown in "Visit our showroom"; hidden when blank. Free text, so it is not in the structured data; **S2** adds hours for each day for that. Added in S1 (migration `core/0002`) |
| google_maps_url | url 1000, blank | "Google Maps link": the showroom's own link, opened by "Get directions". Blank: a Google Maps search for the business name and address. Only `https` links on `google.com/maps`, `google.co.in/maps`, `maps.google.com`, `goo.gl/maps` or `maps.app.goo.gl` are accepted (with or without `www.`). Added in S1 (migration `core/0003`) |
| map_embed_url | url 1000, blank | Not used: no page embeds a map (Contact page decision, 29 December 2026) |
| facebook_url, instagram_url, youtube_url | url, blank | |
| order_alert_emails, enquiry_alert_emails, careers_alert_emails | JSON list | Who gets shop emails |
| delivery_hsn_code, delivery_gst_rate | char 8, decimal | For the delivery order line (CA to confirm) |
| delivery_code_type | `hsn` or `sac`, blank | Says whether `delivery_hsn_code` is an HSN or a SAC code |
| office_address, branches | text 500, text 2000, blank | The head office, only if it is not the showroom (`office_lines` falls back to the showroom address), and every other branch, one per line (`branch_lines`). Added in S1 (migration `core/0004`), like every row below |
| care_landline, care_mobile, care_email | char 20, char 20, email, blank | Customer care, on `/contact/#grievance` |
| grievance_name, grievance_designation, grievance_landline, grievance_mobile, grievance_email | char 100, char 100, char 20, char 20, email, blank | The grievance officer. On production they show only with the name and at least one way to reach them |
| delivery_info | text 2000, blank | "Delivery and installation" on every product page. No promises the client has not given. Blank: hidden, and with `SHOW_SAMPLE_CONTENT` True a box marked "For the client to fill in" names it. The same for the next three |
| returns_info | text 2000, blank | A short version of the refund policy, for product pages |
| return_shipping | text 500, blank | Who pays to send a product back, and how much. On product pages and in the refund policy |
| ways_to_pay | char 200, blank | On product pages and in the Terms |
| audit_date, audit_signed_by | date null, char 150 blank | The yearly dark patterns self-audit, on its certificate page |

The three delivery fields are all filled or all blank (blank until the CA confirms). When filled, the code and rate follow the `core.tax` rules below.

`SiteSettings.load()` reads the row through the Redis cache, and saving clears the cache. If Redis is down, it reads the database and logs the error.

`SELLER_STATE_CODE` stays in Django settings because the contract says so.

### NumberSequence

| Field | Type | Notes |
|---|---|---|
| key | char 40, unique | Such as `INV:26-27` |
| last_value | positive int | |

`core.numbering.next_number(prefix, date)` locks the row with `select_for_update`, adds one and returns `INV/26-27/00001`. It must run in the same transaction that saves the document. If that transaction rolls back, so does the number, which is what keeps the series without gaps.

### core.tax

```python
calculate_gst(lines, place_of_supply_state_code) -> GstResult
```

Each input line: `unit_price`, `quantity`, `hsn_code`, `code_type` (`hsn` or `sac`), `gst_rate`, `price_includes_tax`.
Each output line: `taxable_value`, `cgst`, `sgst`, `igst`, `line_total`.
The result also has `taxable_total`, `cgst_total`, `sgst_total`, `igst_total`, `tax_total`, `total`.

Input rules. A broken rule raises an error that names the line and field. Input is never rounded.

| Input | Rule |
|---|---|
| `lines` | A list with at least one line. Extra keys in a line are ignored |
| All six line fields | Required, no defaults. A missing or `None` value is an error |
| `unit_price` | `Decimal` or int, 0 or more, at most 2 decimal places. Floats are rejected |
| `quantity` | `Decimal` or int, more than 0, at most 3 decimal places. Floats are rejected |
| `gst_rate` | `Decimal` or int, a percentage: 0, or from 1 to 100, at most 2 decimal places. A rate between 0 and 1 is rejected ("use 18, not 0.18") |
| `hsn_code` with `code_type` `hsn` | 4, 6 or 8 digits, not starting with 99 |
| `hsn_code` with `code_type` `sac` | 4 or 6 digits, starting with 99 |
| `price_includes_tax` | `True` or `False` |
| `place_of_supply_state_code` | A two-digit string from `core.states` |

`calculate_gst` makes no database queries, and the caller's decimal settings don't affect it.

Rounding is per line, to the paisa, half up. With `r` as the rate in percent and `gross = round(unit_price x quantity)`:

| Case | Same state as seller | Different state |
|---|---|---|
| Price excludes GST | `cgst = sgst = round(gross x r / 200)`; `taxable = gross` | `igst = round(gross x r / 100)`; `taxable = gross` |
| Price includes GST | `cgst = sgst = round(gross x r / (2 x (100 + r)))`; `taxable = gross - cgst - sgst` | `igst = round(gross x r / (100 + r))`; `taxable = gross - igst` |

`line_total` is always `taxable + cgst + sgst + igst`. For inclusive prices it equals `gross` exactly, so the customer pays the price on the tag. CGST always equals SGST.

Test values:

| unit_price | qty | rate | Includes GST | State | taxable | cgst | sgst | igst | line_total |
|---|---|---|---|---|---|---|---|---|---|
| 24999.00 | 1 | 18 | yes | 32 | 21185.60 | 1906.70 | 1906.70 | 0.00 | 24999.00 |
| 24999.00 | 1 | 18 | yes | 29 | 21185.59 | 0.00 | 0.00 | 3813.41 | 24999.00 |
| 24999.00 | 3 | 18 | yes | 32 | 63556.78 | 5720.11 | 5720.11 | 0.00 | 74997.00 |
| 10000.00 | 2 | 18 | no | 32 | 20000.00 | 1800.00 | 1800.00 | 0.00 | 23600.00 |
| 10000.00 | 2 | 18 | no | 29 | 20000.00 | 0.00 | 0.00 | 3600.00 | 23600.00 |
| 999.99 | 1 | 5 | no | 32 | 999.99 | 25.00 | 25.00 | 0.00 | 1049.99 |
| 1499.00 | 1 | 5 | yes | 32 | 1427.62 | 35.69 | 35.69 | 0.00 | 1499.00 |

The 5% and 18% rates here are test inputs, not tax advice. Real rates come from the CA (PRD D8).

---

## 3. accounts

### User

`AbstractUser` with `username` removed. `AUTH_USER_MODEL = "accounts.User"`.

**Migration rule:** `accounts/0001_initial` contains only `User`. The planner depends on it, so it is never edited after the first deploy.

| Field | Type | Notes |
|---|---|---|
| email | email, unique | `USERNAME_FIELD`. Trimmed and lower-cased on save |
| phone | char 15, indexed, blank | Required by the registration form. May be blank in the database, as an empty string and never NULL. Not unique, because families share numbers |
| first_name, last_name | char 150 | From AbstractUser |
| email_verified_at | datetime, null | Recorded, but not required at launch |
| anonymised_at | datetime, null | Set on a deletion request (ACC-08) |

Needs a custom manager with `create_user(email, password, **extra)` and `create_superuser`.

### Address (migration 0002, phase S3)

| Field | Type | Notes |
|---|---|---|
| user | FK User, cascade | |
| label | char 30, blank | "Home", "Office" |
| name, phone | char 150, char 15 | Who receives the delivery |
| line1, line2, landmark | char 200 | line2 and landmark optional |
| city, district | char 80 | |
| state_code | char 2 | From `core.states` |
| pincode | char 6 | Six digits, not starting with 0 |
| is_default | bool | One per user, enforced in `accounts.services.set_default_address` |

---

## 4. catalog

### Category

| Field | Type | Notes |
|---|---|---|
| parent | FK self, null, protect | Two levels at most |
| name, slug | char 100, slug 100 | The slug is unique within its parent: both Steel and Kids have `bunk-beds` |
| path | char 201, unique | Worked out on save: `steel`, `steel/bunk-beds`. What keeps addresses unique, and how pages find a category |
| intro | text, blank | |
| image, banner_image | image | Added in S2 milestone 10, with the other page pictures |
| sort_order, is_active | int, bool | |
| menu_group | char 60, blank | For sub-categories: the heading they sit under in the header's mega menu and the phone drawer, such as "Storage" or "By size". Blank puts them in a group with no heading. Added for S2 (the S1 menu uses `core/nav_sample.py`) |
| menu_order | int, default 0 | Order within the mega menu: groups take the lowest `menu_order` of their sub-categories, and links follow it within a group |
| seo_title, seo_description | char 70, char 160 | Blank uses the name and intro |

A data migration creates the five top categories, with the slugs `steel`, `wooden`, `kids`, `accessories` and `sofas`. The footer already links to them at `/shop/<slug>/` (`catalog:category`).

Reserved slug: `search` can never be a category slug, because `/shop/search/` is taken by search. The slug validation added in S2 must reject it. The product page is at `/product/<slug>/`, outside the shop path, so it reserves no category slug.

Products go in sub-categories, never straight in a top category.

### Material, Colour

Small lookup tables so filters stay clean. Material: `name`, `slug`. Colour: `name`, `slug`, `hex`.

### SkuRegistry

| Field | Type | Notes |
|---|---|---|
| code | char 64, unique | Upper-case letters, digits and hyphens |
| kind | `product`, `variant` or `reserved` | `reserved` is for codes such as `DELIVERY` |

This is how "unique across products and variants, never reused" is enforced. Saving a product or variant first inserts its code here in the same transaction. Rows are never deleted, even if the product is.

**Reserved prefixes.** Product and variant SKUs must not start with `PH-` or `SAMPLE-`: they are reserved for the planner's sample data, which `planner_load_placeholders --remove` finds by these prefixes. `catalog.skus.sku_error` refuses them, in any mix of capitals, wherever a product or variant is saved.

**Typing and matching.** Small letters, spaces and anything else outside the pattern are refused, never corrected, because the planner sends SKUs exactly as stored. MySQL ignores capitals when it compares, so every lookup checks the match again in Python (`ProductVariant.objects.by_sku`). QNC's own codes are used if they fit these rules; otherwise we assign them once.

### Product

| Field | Type | Notes |
|---|---|---|
| category | FK Category, protect | One main category, which must be a sub-category. The breadcrumb uses it |
| also_in | many-to-many Category | **S2 addition** (S2 plan, agreed 2 January 2027). Other sub-categories that list the product too: a three seater fabric sofa is in "3 seater sofas" and "Fabric sofas" |
| name, slug | char 200, slug unique | |
| sku | char 64, unique | Identifies the design, such as `SOF-0012`. Read-only after creation |
| short_description, description | char 250, text | |
| material | FK Material, null, protect | |
| width_mm, depth_mm, height_mm | positive int, null | Shown in cm. Other sizes (seat height, inner sizes) are ProductDimension rows |
| size_text | char 50, blank | **S2 addition** (S2 plan, agreed 2 January 2027). The size on the card, such as "3 seater" |
| option_label | char 50, blank | **S2 addition** (S2 plan, agreed 2 January 2027). What the customer chooses between, such as "Height" or "Bed size" |
| finish | char 100, blank | **S2 addition** (product page, agreed 22 December 2026). Such as "Powder-coated, navy" or "Natural teak, matt" |
| in_the_box | text, blank | **S2 addition** (product page, agreed 22 December 2026). One item per line, shown as a list |
| key_features | text, blank | **S2 addition** (product page, agreed 22 December 2026). One feature per line, about the item itself (such as "Lockable inner locker with its own key" or "Powder-coated steel body"). No durability periods, certifications or awards. Shown as a list in the product page's "Key features" section; blank hides the section |
| colour | FK Colour, null, protect | **S2 addition** (product page, agreed 22 December 2026). The product's colour, for "Also available in" |
| family | slug 100, blank | **S2 addition** (product page, agreed 22 December 2026). Products that are the same item in other colours share a family (such as `three-seater-fabric-sofa`). The product page shows the family's other products as colour squares (their `colour.hex`) linking to their pages. Blank: none |
| warranty, care_instructions | text, blank | The warranty shows only when filled in: the page never invents a warranty period |
| country_of_origin | char 100, blank | **S2 addition** (policy pages, 29 December 2026). Shown in "Product details"; blank is hidden. Whether it is required to publish a product: lawyer to confirm |
| importer | text, blank | **S2 addition** (the same). The importer's name and address, for imported goods only |
| hsn_code | char 8 | HSN or SAC code. Required to publish |
| code_type | `hsn` or `sac`, blank | **S2 addition** (S2 plan, agreed 2 January 2027). Which kind of code it is. Filled in together with `hsn_code`, by the `core.tax` rules |
| unit | `nos`, `rft`, `sqft` or `set` | **S2 addition** (S2 plan, agreed 2 January 2027). From `core.units`, default `nos`. Products sold by `rft` or `sqft` are for the planner only and hidden from the shop for now |
| returns_note | text, blank | **S2 addition** (S2 plan, agreed 2 January 2027). Only when this product's returns differ from the shop's general text |
| gst_rate | decimal 5,2, null | Required to publish. Null means "not set", never 0% |
| is_active, is_featured | bool | `is_active`: on the website. Changed only through `catalog.publishing` |
| archived_at | datetime, null | **S2 addition** (milestone 3, 2 January 2027). Set while the product is archived: hidden, and out of the admin's ordinary list. An archived product can't be on the website (database check) |
| seo_title, seo_description | char | |

**Publishing.** `catalog.publishing` has `publish`, `hide`, `archive` and `restore`. `publish` needs a tax code and its type, a GST rate, a unit, one ready picture and one active variant, and says everything that is missing at once. While a product is on the website the admin refuses a change that would leave it without one of these. Products and variants are never deleted.

Indexes: `(category, is_active)`, `(is_featured, is_active)`.

### ProductVariant

The thing that is sold. Every product has at least one.

| Field | Type | Notes |
|---|---|---|
| product | FK Product, protect | |
| sku | char 64, unique | Such as `SOF-0012-GRY-3S`. A product with no options gets `-STD`. Read-only after creation |
| name | char 100 | "Grey, 3 seater" |
| colour | FK Colour, null, protect | |
| size_label | char 50, blank | |
| price | money | Includes GST (PRD D1) |
| mrp | money, null | Optional. Whole rupees, GST inclusive, at least `price`. Stored only: it is never struck through and never makes a discount. The prior price does that (see "Prior price and price history") |
| track_stock | bool, default True | False means made to order |
| stock_qty | positive int, default 0 | |
| lead_time_days | positive small int, null | The client's real lead time. Made-to-order items show the number of days only when it is filled in; otherwise "We'll confirm the delivery date after your order" (PRD CAT-08) |
| width_mm, depth_mm, height_mm | positive int, null | **S2 addition** (product page, agreed 22 December 2026). Sizes that differ from the product's, such as a King bed's width. Blank uses the product's |
| is_default, is_active | bool | One default per product, enforced in `ProductVariant.save()`, with the product's row locked |
| sort_order | int | |

Indexes: `(product, is_active)`, `price`.
Checks: `price > 0`, and `mrp` null or at least `price`. The admin form refuses an `mrp` lower than the price with a clear message (S2). The sample catalogue uses sample MRPs in `catalog/sample.py`, shown only while `SHOW_SAMPLE_CONTENT` is True.

### ProductDimension

**S2 addition** (product page, agreed 22 December 2026). The other sizes on the product page's Dimensions table, after width, depth and height: `product` (FK, cascade), `variant` (FK, null, cascade: blank applies to every variant), `label` (char 60, such as "Seat height" or "Inside width, each side"), `value_mm` (positive int, shown in cm), `sort_order`.

### ProductImage

`product` (FK, cascade), `variant` (FK, null, cascade), `original` (private storage), `alt_text`, `sort_order`. The first image is the card image. Filled in by the store: `width`, `height`, `sha256` of the original, `status` (`waiting`, `ready`, `failed`), `problem`, `sizes_key` and `widths` (the sizes that exist).

**Pictures (S2 plan, agreed 2 January 2027; `core/pictures.py` and `catalog/product_pictures.py`).** JPG, PNG or WebP, square (within 1%, cut to an exact square), up to 15 MB and 8000 px a side. The type is checked from the content, not the name. HEIC is refused with a message that says how to save it as JPG.

| Smallest side | Result |
|---|---|
| Under 1200 px | Refused |
| 1200 to 1999 px | Accepted with a warning: the zoom is smaller |
| 2000 px and up | Accepted |

Sizes made from each: 400, 800, 1200 and 2000 px (never larger than the original) in AVIF and WebP, and one 1200 px JPG for link previews. They go in the public bucket as `products/<image id>-<12 letters>/<width>.<type>`. The letters change with the picture, so each file is kept for a year by browsers. Pages use the sizes up to 1200 px; only the product page's zoom loads the 2000 px one. The original stays in the private bucket. The sizes carry no location or other hidden details.

A Celery task makes them after the picture is saved, and tries three more times if that fails. In development with no broker they are made straight away. A picture counts for publishing only when its sizes are ready (`ProductImage.objects.ready()`). When a picture is replaced, the old sizes stay on the website until the new ones are ready. `manage.py make_picture_sizes` makes any that are missing.

### Offer

| Field | Type | Notes |
|---|---|---|
| title, slug | char 150, slug unique | |
| banner_desktop, banner_mobile | image | |
| description, terms | text | |
| discount_percent | decimal 5,2, null | Null means a marketing offer with no price change. Between 0 and 90 |
| starts_at, ends_at | datetime | `ends_at` after `starts_at` |
| products, categories | many-to-many | A category includes its sub-categories |
| is_active, show_on_home, sort_order | bool, bool, int | |

### Where the products come from

`CATALOGUE_SOURCE` (S2 plan, agreed 2 January 2027) is `sample` (`catalog/sample.py`) or `database` (these tables), and a site never mixes the two. Development and staging start on `sample`; the GitHub Pages preview always uses it. Production will always use `database`. `sample` needs `SHOW_SAMPLE_CONTENT` True. Since S2 milestone 5 the listings, the sub-categories, the menu and the footer's shop links follow it, since milestone 6 the product page and search, and since milestone 7 the cart, the checkout, the home page's products and `get_variant_prices`. Production refuses `database` until milestone 12.

### Pricing

`catalog.pricing.get_price(variant, at=now)` returns the list price, the selling price and the offer applied. It picks the largest live discount and rounds the result down to whole rupees (S2 plan, agreed 2 January 2027). For lists, use `get_prices(variants)`, which loads offers once and avoids a query per product.

Until there are offers, both return the variant's own price.

**`catalog.pricing.get_variant_prices(skus)` and its output (`VariantPrice`) must stay exactly as they are**, because the planner calls it (`INTEGRATION.md` section 12 and C12). Since S2 milestone 7, with `CATALOGUE_SOURCE=database`, it makes one query on the real products for the whole list, with SKUs matched exactly (MySQL's collation ignores case). `is_available` is False for an inactive variant or product, or a tracked one that is out of stock. Inactive SKUs are still returned (C12). Unknown SKUs are left out, and so are inactive products with no tax code or rate yet, which have nothing to return.

### Prior price and price history

**S2 requirement** (proposed 29 December 2026; QNC's lawyer to confirm). The Consumer Protection (E-Commerce) (Amendment) Rules, 2026, in force from 1 January 2027, add rule 4(13): whoever announces a price reduction must show the prior price beside the reduced price. The prior price is "the lowest price of a good or service thirty days prior to the announcement of price reduction". So a discount can no longer be worked out from `mrp`.

**PriceHistory:** every price a customer could have paid, one row per period.

| Field | Type | Notes |
|---|---|---|
| variant | FK ProductVariant, protect | |
| price | money | The selling price including GST, after any offer |
| starts_at, ends_at | datetime, `ends_at` null | Null: the current price. Periods of one variant never overlap |
| offer | FK Offer, null, protect | The offer behind this price, if any. Added with offers, after S3 |

Index: `(variant, starts_at)`. Rows are written in the same transaction as the change, and are never edited or deleted, except to close the open row. Offers start and end by date (OFF-04), so a scheduled task writes those rows. The lookup below must also count offers that were live in its 30 days, so a late task never gives a wrong figure.

A variant's first row starts when it is first on the website (it and its product are both active), with its price at that moment, so a draft's price is never in the history. From then on the rows follow each other without gaps or overlaps. Hiding a product changes nothing, and a price changed while it is hidden is recorded when it is shown again. `catalog.price_history` writes the rows in the transaction that saves the product or variant.

**Prior prices count from the shop's opening day** (agreed 2 January 2027; lawyer to confirm, and to say whether showroom prices count). Rows from before that day are ignored. S2 milestone 8 adds the opening day to the site settings.

**PriceReduction:** one row per variant for each announced reduction.

| Field | Type | Notes |
|---|---|---|
| variant, offer | FK protect, FK null protect | |
| announced_at | datetime | When customers were first told, which may be before the lower price starts |
| prior_price | money | The lowest `PriceHistory` price in the 30 days before `announced_at`. Fixed when announced, so the reduced price never becomes its own prior price |
| starts_at, ends_at | datetime, `ends_at` null | |

Rules:

- The struck price, "N% off" and the Discount filter all use `prior_price`: discount = floor((prior_price − price) / prior_price × 100). They show only while a reduction is live and `prior_price` is above the price. `mrp` never makes a discount.
- A second reduction soon after a first one gets its own row, so its prior price is usually the first one's reduced price.
- A variant with less than 30 days of prices uses the lowest since it was first sold; with no earlier price, no discount shows (lawyer to confirm).
- `get_price` and `get_prices` also return the prior price. `get_variant_prices` and `VariantPrice` do not change (C12).
- The sample catalogue shows sample discounts from sample MRPs, only while `SHOW_SAMPLE_CONTENT` is True.

---

## 5. cart

### Cart

| Field | Type | Notes |
|---|---|---|
| token | uuid, unique | Saved in the visitor's session |
| user | one-to-one User, null, cascade | |
| pending_order | FK orders.Order, null, set null | The unpaid order made from this cart (CHK-09) |

Keep `token` **inside** the session data. Don't look carts up by session key: Django changes the key at login, and the guest cart would be lost.

### CartItem

`cart` (FK, cascade), `variant` (FK, cascade), `quantity` (1 to 99). Unique on `(cart, variant)`. No price is stored.

Guest carts untouched for 60 days are deleted by a scheduled job.

### Coupon allocation (S3 addition)

**S3 addition** (cart page, agreed 22 December 2026; coupons are a change request pending client confirmation, PRD section 2). S1 follows this rule with sample codes in `cart/coupons.py`; no coupon model exists yet.

- One coupon per cart. It is checked again whenever the cart changes, and taken off with a message if the cart no longer qualifies (for example, below its minimum order).
- A percentage coupon takes that share of the subtotal (GST included, before the discount), **rounded down to whole rupees**. A fixed-amount coupon is whole rupees, never more than the subtotal. So totals stay in whole rupees.
- A coupon is a discount on the bill, so it lowers the taxable value. The discount is split across the lines **in paise**, in proportion to their line totals: each share is rounded down, and the paise left over go to the largest line (the next largest if it has no room). No line goes below 0, and the shares add up exactly to the discount.
- GST: each discounted line goes to `core.tax.calculate_gst` as one amount (`unit_price` = line total less its share, `quantity` 1, `price_includes_tax` True). GST is never worked out anywhere else.
- **S3 note on order lines.** That one-amount call is only how the tax is worked out, not how the line is stored. Each order line must store its **quantity**, **unit price**, **its share of the coupon discount** and its **taxable value** separately, because the GST invoice shows all four per line. `OrderLine` has no discount field yet; adding one touches the order line fields listed in `INTEGRATION.md` (planner orders use the same lines), so it is to be agreed with Akhil before S3.

---

## 6. orders

### Order

| Field | Type | Notes |
|---|---|---|
| uuid | uuid, unique | Used in URLs |
| number | char 20, unique | `ORD/26-27/00001` |
| user | FK User, protect | |
| source | `store` or `planner` | |
| external_ref | char 64, null | Planner quote number. Null for store orders |
| status | see below | |
| payment_status | `unpaid`, `part_paid`, `paid`, `part_refunded`, `refunded` | |
| seller_state_code, place_of_supply | char 2 | Copied at creation |
| shipping_address, billing_address | JSON | Copies, not links. Keys in section 12, C4 |
| customer_gstin, company_name | char 15, char 150, blank | |
| contact_email, contact_phone | email, char 15 | Copied from the user |
| taxable_total, cgst_total, sgst_total, igst_total, total | money | From `calculate_gst` |
| amount_due | money | Payable **now**. Starts as `total`, or the advance. 0 once that is paid |
| amount_paid, amount_refunded | money, default 0 | |
| placed_at, paid_at, cancelled_at | datetime | `paid_at` is the first successful payment |
| paid_signal_sent_at | datetime, null | See section 8 |
| stock_deducted_at | datetime, null | Stops stock being deducted twice |
| cancel_reason | char 200, blank | |
| courier_name, tracking_number, tracking_url, expected_delivery_date | blank or null | Entered by staff |
| customer_note, staff_note | text, blank | |
| needs_attention, attention_reason | bool, char 200 | PAY-11 |

Unique: `(source, external_ref)`. Store orders have a null `external_ref`, so they don't clash.
Indexes: `(user, placed_at)`, `(status, placed_at)`, `(needs_attention)`.
Checks: `0 <= amount_due <= total`, `amount_paid >= 0`, and either IGST is 0 or CGST and SGST are both 0.

The balance is `total - amount_paid`. It is calculated, not stored.

### Order history (S3)

`/accounts/orders/` lists `Order.objects.filter(user=request.user)`, newest first by `placed_at` (the `(user, placed_at)` index), then by `number`, 10 a page. **The orders are only ever the signed-in user's own** (ACC-07): the list, its count, its pages and every link on it start from that filter, never from an order number, an email or a phone. An order without a user is in nobody's history. Until the model exists, `orders.sample.history` keeps the same rule for sample orders, in sample mode only, and the page is empty on production.

### Status moves

| From | To | Who |
|---|---|---|
| pending_payment | confirmed | System, when payment is recorded |
| pending_payment | cancelled | Customer, staff or the 72-hour job |
| confirmed | processing, dispatched, cancelled | Staff |
| processing | dispatched, cancelled | Staff |
| dispatched | delivered | Staff |
| delivered, cancelled | none | |

Only `orders.services.set_order_status(order, new, actor, note)` changes the status. It locks the order, checks the move, writes the event, and after commit sends `order_status_changed`. The admin calls it too. Status is never edited directly.

### OrderLine

| Field | Type | Notes |
|---|---|---|
| order | FK Order, cascade | |
| product | FK Product, null, set null | As in the contract |
| variant | FK ProductVariant, null, set null | Ours. Filled from `sku`, used for stock |
| sku | char 64, blank | Copied |
| title, description | char 250, text | Copied |
| quantity, unit | decimal 10,3, char 5 | Unit is one of `nos`, `rft`, `sqft`, `set`, default `nos` (`core.units`) |
| unit_price | money | After any offer |
| price_includes_tax | bool | True for store lines |
| hsn_code, gst_rate | char 8, decimal | HSN or SAC. Copied |
| code_type | `hsn` or `sac` | Says which kind of code `hsn_code` holds. Copied |
| taxable_value, cgst, sgst, igst, line_total | money | Copied from `calculate_gst` |
| meta | JSON, default {} | Store: list price and offer title. Planner: whatever Akhil needs |
| sort_order | int | |

### OrderStatusEvent

`order` (FK, cascade), `old_status`, `new_status`, `actor` (FK User, null for system), `note`, `is_note_public`, `created_at`. Append-only. This drives the customer timeline.

### Document

| Field | Type | Notes |
|---|---|---|
| order | FK Order, protect | |
| payment | FK payments.Payment, null, protect | For receipt vouchers |
| kind | `receipt_voucher` or `tax_invoice` | |
| number | char 16, unique | `RV/26-27/00001` or `INV/26-27/00001` |
| issued_at | datetime | |
| snapshot | JSON | Everything printed on the PDF |
| pdf | file, private storage | |

The PDF is drawn only from `snapshot`, so it can be rebuilt later with identical figures. The number and snapshot are saved in one transaction, and Celery creates the PDF afterwards. A tax invoice is created once per order; the service checks this while holding the order lock.

`payments` already depends on `orders`, so this link creates a two-way migration dependency. Django handles it by adding the `payment` field in a second `orders` migration.

### DeliveryRule

`state_code` (char 2, unique, or blank for "all other states"), `is_served`, `charge`, `free_above` (null). `orders.delivery.delivery_quote(lines, address)` returns the charge (or that the state is not served), which becomes an order line with SKU `DELIVERY`. `DELIVERY` is reserved in `SkuRegistry`. It is the only place that decides delivery charges. S1 (no models): while `SHOW_SAMPLE_CONTENT` is True it returns a sample ₹1,500 an order, marked "Sample", with Lakshadweep (31) and Andaman and Nicobar (35) as sample "not served" states; otherwise it raises `DeliveryNotSetUp` and checkout asks the customer to contact us. S3 reads this table instead; its callers do not change.

### Delivery GST (placeholder)

**Placeholder until the client's CA confirms** (marked "placeholder until the client's CA confirms" in the code). `orders.delivery.delivery_tax_line(charge, product_tax_lines)` is the only place that decides how the delivery charge is taxed. For now delivery is treated as part of a composite supply with the goods: it is taxed at the highest GST rate among the order's lines, with that line's HSN code (the first such line when several share the highest rate), and the charge includes GST like the store's prices. It goes through `core.tax.calculate_gst` as its own line (CHK-06), after the coupon split, which never touches it. If the CA decides delivery is a separate supply, this function changes to use `SiteSettings.delivery_hsn_code`, `delivery_code_type` and `delivery_gst_rate` (section 2); nothing else changes.

---

## 7. payments

### GatewayOrder

One Razorpay order for one attempt to collect `amount_due`. A customer may try several payments against it.

| Field | Type | Notes |
|---|---|---|
| order | FK Order, protect | |
| razorpay_order_id | char 40, unique, binary collation | |
| amount | money | |
| status | `open`, `paid`, `abandoned` | |

Opening the pay page again reuses the open row if the amount is unchanged.

### Payment

| Field | Type | Notes |
|---|---|---|
| order | FK Order, protect | |
| gateway_order | FK GatewayOrder, null, protect | Null for offline payments |
| channel | `razorpay` or `offline` | |
| razorpay_payment_id | char 40, unique, null, binary collation | |
| amount | money | |
| status | `captured` or `failed` | `captured` never moves back to `failed` |
| method | char 20 | `upi`, `card`, `netbanking`, `bank_transfer`, `cash`, `cheque` |
| reference | char 100, blank | For offline payments |
| error_code, error_description | char, blank | |
| captured_at | datetime, null | |
| recorded_by | FK User, null | Staff member, for offline payments |

We never store card, UPI or bank account details.

### Refund

`payment` (FK, protect), `razorpay_refund_id` (unique, null, binary collation), `amount`, `status` (`pending`, `processed`, `failed`), `reason`, `processed_at`.

### WebhookEvent

| Field | Type | Notes |
|---|---|---|
| event_id | char 64, unique, binary collation | From the `x-razorpay-event-id` header |
| event_type | char 60 | |
| payload | JSON | Stored only after the signature is verified |
| processed_at | datetime, null, indexed | |
| attempts, last_error | int, text | |

---

## 8. Payment flow

The most important part of the store. Test every row of the table at the end.

**Step 1. Pay page.** Check that the order belongs to the user, isn't cancelled and has `amount_due > 0`. Create or reuse a `GatewayOrder`. Open Razorpay checkout.

**Step 2. Browser callback.** Verify the signature, then show "confirming your payment". The result page polls order status. This step changes nothing in the database.

**Step 3. Webhook.** Verify `X-Razorpay-Signature` against the raw body. Insert a `WebhookEvent`. If the `event_id` exists already, return 200. Otherwise queue the Celery task and return 200.

**Step 4. `payments.services.record_capture(...)`**, in one transaction:

1. Lock the `Order` row.
2. If a captured payment with this `razorpay_payment_id` exists, stop.
3. Check that the amount and currency match the `GatewayOrder`. If not, still record the payment, but flag the order.
4. Save the `Payment`, add to `amount_paid`, reduce `amount_due` by the amount (never below 0) and update `payment_status`.
5. If this is the first payment and the order is not cancelled: set `paid_at`, deduct stock for lines with a stock-tracked variant, and move the order to `confirmed`. If stock is short, set it to 0 and flag the order.
6. If the order was cancelled, flag it and stop there. Don't reopen it.
7. After commit, queue the receipt voucher. Queue `send_order_paid` too, unless the order is cancelled.

**Step 5. `orders.tasks.send_order_paid(order_id)`**, in its own transaction:

1. Lock the order. If `paid_at` is null or `paid_signal_sent_at` is set, stop.
2. Send `order_paid` with `Signal.send`, so an error in a receiver is raised.
3. Set `paid_signal_sent_at` and commit.

Receivers run inside this transaction, so their database changes and the timestamp are saved together or not at all. If a receiver fails, everything in step 5 is undone and retried, and the payment from step 4 is untouched. **Receivers must do database work only**, and use `transaction.on_commit` for emails and outside calls.

A cancelled order that receives money never sends `order_paid`. Staff resolve it by hand.

**Step 6. Safety jobs (Celery beat, every 10 minutes).** Ask Razorpay about `GatewayOrder` rows still open after 15 minutes, and run step 4 for any captured payment. Re-queue webhook events that were never processed. Re-queue `send_order_paid` for confirmed orders with `paid_at` set and no `paid_signal_sent_at`.

Offline payments recorded by staff go through the same service as step 4.

### Required tests

| Case | Expected |
|---|---|
| Valid webhook | Paid once, signal once, stock deducted once |
| Same webhook twice | No second effect |
| Two different events for one payment (`payment.captured`, `order.paid`) | One `Payment` |
| `payment.failed` arriving after `payment.captured` | Stays paid |
| Wrong signature | 400, nothing saved |
| Callback arrives, webhook never does | The safety job marks it paid |
| Receiver raises an error | Payment kept, signal retried |
| Two customers pay for the last unit | Both payments recorded, second order flagged |
| Payment on a cancelled order | Recorded and flagged, no signal |
| 20% advance on a planner order | `part_paid`, confirmed, signal once, balance is 80% |
| Balance paid later | `paid`, no second `order_paid` |

---

## 9. content

### HomePicture

`slot` (unique, one of the names in `core/home_pictures.py`), `image_desktop`, `image_mobile` (blank: cut from the desktop picture), `focus_x`, `focus_y` (percent: the part to keep when it is cut), `is_sample`, `updated_at`, `updated_by`.

One row for each fixed place on the home page. Staff upload, crop and replace the picture; the places, their order and their words do not change here. Until S2 the pictures are files in `static/images/home/` with a manifest, and `core.home_pictures.picture()` stays the only way a page gets one. A row with `is_sample` never shows on production.

### HomeSlide

`picture` (one-to-one with HomePicture, protect), `title`, `text`, `button_text`, `link_url`, `sort_order`, `starts_at`, `ends_at` (both may be blank), `is_active`.

The home page's banner slider (PRD CON-01). It shows the active slides whose dates include now and whose picture may show, by `sort_order`; with none, the page has no slider. Its pictures use the slots `slide-1`, `slide-2` and so on. Until S2 the slides are in `core/home_sample.py` (`SLIDES`), and `get_home_content()["slides"]` keeps the same keys. It replaces the `Banner` model of the first plan.

### Page

`slug` (unique), `title`, `body` (plain text in headed sections, with paragraphs and lists; no rich text, agreed 2 January 2027), `seo_title`, `seo_description`, `is_published`, `last_reviewed_at`. Used for About and the six policies.

**For the policies (S2).** Until then the text is in `core/policies.py`. S2 moves it here and keeps its shape: each policy has fixed sections, each with its own text, and a "last updated" date; a page is published only when every section is filled in. `core.policies.links`, `is_open` and `checkout_open` stay the only places that decide whether a page opens, is linked, or closes checkout.

**For About (S2).** Until then the text is in `content/about.py`, in the same shape: fixed sections, three of them needed before the page opens. `content.about.is_open` and `url` stay the only places that decide whether it opens and is linked.

**For orders (S3, proposed).** An order must show which text the customer agreed to. Keep every published version of the Terms, Refund and Shipping policies, never edited, and store on the order the three versions and the time the box was ticked.

### RoomPage

`room` (unique: `kitchen`, `bedroom`, `dining`, `living`), `title`, `intro`, `body`, `hero_image`, `video_url`, `planner_room` (blank, `kitchen`, `living`, `bedroom` or `dining`, as agreed in C8), `seo_title`, `seo_description`, `is_published`. The page of `living` is `/home-interior/living-room/`; the others use the room's own name.

### RoomPhoto

`room_page` (FK, cascade), `image`, `caption`, `alt_text`, `sort_order`.

### JobOpening

`title`, `slug` (unique), `location`, `employment_type`, `description`, `closes_on`, `is_published`.

### JobApplication

`job` (FK, protect), `name`, `email`, `phone`, `message`, `cv` (private storage), `status` (`new`, `shortlisted`, `rejected`, `hired`), `staff_note`, `consent_at`, `delete_after` (date). A nightly job deletes expired rows and their files.

### Enquiry

`kind` (`contact`, `product`, `interior`), `name`, `phone`, `area` (char 80, blank: "City or area"), `email` (blank), `message` (blank, up to 1,000 characters), `product` (FK, null, set null), `room`, `page_url`, `status` (`new`, `contacted`, `closed`), `staff_note`, `consent_at`. Index on `(status, created_at)`. Kept for 12 months, then deleted by a nightly job (agreed 2 January 2027; lawyer to confirm).

Planner leads live in the planner's own tables, not here.

### Testimonial (after S3)

`customer_name` (char 80), `product_or_service` (char 120, such as "Three seater fabric sofa" or "Modular kitchen"), `town` (char 80), `rating` (small int, 1 to 5, checked), `text` (text), `is_published` (bool, default False), `sort_order` (int), `consent_at` (datetime: when the customer agreed to publication; required before `is_published` can be True). Shown in the home page's "What our customers say" slider, published only, ordered by `sort_order`.

Staff add only real reviews, with the customer's permission. Never invented or edited reviews: the S1 sample reviews live in `core/home_sample.py`, are marked Sample on the page, and show only while `SHOW_SAMPLE_CONTENT` is True, which production refuses.

---

## 10. notifications

| Table | Fields |
|---|---|
| PushDevice | `user` (null), `token` (text), `token_hash` (char 64, unique), `user_agent`, `is_active`, `consent_at`, `last_seen_at` |
| PushCampaign | `offer` (FK, null), `title`, `body`, `image`, `link_url`, `status` (`draft`, `scheduled`, `sending`, `sent`), `scheduled_at`, `sent_count`, `failed_count`, `created_by` |
| EmailLog | `to`, `template`, `subject`, `order` (FK, null, added in S3), `status`, `error`, `sent_at` |

Tokens that Firebase reports as invalid are set inactive.

---

## 11. Files

| Content | Storage | Access |
|---|---|---|
| Product, banner, offer and room images; planner 3D files | `default` (public bucket with CDN) | Public URL |
| CVs, invoices, receipt vouchers, original product photos | `private` (separate bucket, no CDN) | Signed link, 5 minutes, after a permission check |
| CSS, JS, fonts | `staticfiles` | Public |

Development uses local folders for all three.

---

## 12. Contract points to agree with Akhil

Building this model showed gaps in `INTEGRATION.md`. Each needs Akhil's review on a pull request.

**C1, C2, C9 and C10 were agreed with Akhil on 2026-12-17.** The agreed wording is in `INTEGRATION.md` Part B, and that wording wins over this table. The rest are still proposals.

| # | Gap | Proposal |
|---|---|---|
| C1 | The contract doesn't say whether `unit_price` includes GST. If the two sides assume differently, an 18% error reaches customers | **Agreed 2026-12-17.** See `INTEGRATION.md` C1 |
| C2 | Interior items may be sold by area or length, and installation is a service | **Agreed with changes 2026-12-17.** See `INTEGRATION.md` C2 |
| C3 | Nothing stops a double click from creating two orders for one quote | `(source, external_ref)` is unique. Calling `create_order` again with the same lines and amount returns the existing unpaid order. Different lines or amount raises an error: issue a new quote revision number |
| C4 | `shipping_address` has no defined shape, and there is no billing address or GSTIN | A dict with `name, phone, line1, line2, landmark, city, district, state_code, pincode`. Add optional arguments `billing_address=None, company_name="", customer_gstin=""` |
| C5 | The contract covers the booking advance but not the balance | `amount_due` means "payable now". `order_paid` fires on the first payment only. Add a signal `payment_received(order, payment)` for every payment. An online balance payment can come later through the same pay page |
| C6 | "Exactly once" depends on what receivers do | Receivers of `order_paid` do database work only and use `transaction.on_commit` for the rest (section 8) |
| C7 | The contract requires a webhook to verify payment. A missed webhook would leave a paid order unpaid | Allow confirmation by webhook **or** by our server's own check with the Razorpay API. The browser callback alone still never counts |
| C8 | Interior pages need to open the right room | **Agreed by Akhil 2026-12-21.** The planner accepts `/planner/?room=kitchen`, `living`, `bedroom` or `dining`, and ignores unknown values. See `INTEGRATION.md` C8 |
| C9 | The first real merge is in week 9 | **Agreed, moved earlier, 2026-12-17.** Stub `v0.1.0` by the end of week 2. See `INTEGRATION.md` C9 |
| C10 | A single `planner.urls` included at both `/planner/` and `/api/planner/` would put every route under both prefixes | **Agreed 2026-12-17.** Separate `planner.urls` and `planner.api_urls`. See `INTEGRATION.md` C10 |

---

## 13. Build order

| Phase | Tables |
|---|---|
| S0 | accounts.User, core.SiteSettings, core.NumberSequence |
| S2 | Category, Material, Colour, SkuRegistry, Product, ProductVariant, ProductDimension, ProductImage, PriceHistory, PriceReduction, HomePicture, HomeSlide, Page, RoomPage, RoomPhoto, Enquiry, EmailLog. Order of work: `S2_PLAN.md` |
| S3 | Address, Cart, CartItem, Order, OrderLine, OrderStatusEvent, Document, DeliveryRule, GatewayOrder, Payment, Refund, WebhookEvent |
| After S3 | Offer, JobOpening, JobApplication, Testimonial |
| S4 | PushDevice, PushCampaign |
