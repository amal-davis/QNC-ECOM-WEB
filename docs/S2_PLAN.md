# S2 plan: real product database

Status: agreed on 2 January 2027. Read with `PRD.md`, `DATA_MODEL.md` and `INTEGRATION.md`. The models are described in `DATA_MODEL.md` section 4; this file says what is built, in which order, and what was decided.

## Decisions (2 January 2027)

| # | Subject | Decision |
|---|---|---|
| 1 | Sub-categories | One main sub-category for each product, plus "also in" for others |
| 2 | New product fields | `unit`, `code_type`, `option_label`, `size_text`, `returns_note` |
| 3 | Inactive SKUs in `get_variant_prices` | As C12: returned with `is_available` False. Unknown SKUs are left out |
| 4 | Excel files | New package `openpyxl`, added in milestone 4 |
| 5 | SKUs | QNC's own codes if they fit our rules. Otherwise we assign them once |
| 6 | Products sold by `rft` or `sqft` | For the 3D planner only, hidden from the shop for now |
| 7 | Product pictures | Under 1200 px: refused. 1200 to 1999 px: accepted with a warning, and a smaller zoom. 2000 px and up: accepted |
| 8 | Price history | Prior prices count from the shop's opening day. Lawyer to confirm |
| 9 | Offer prices | Rounded down to whole rupees |
| 10 | Page texts | Plain headed sections with paragraphs and lists. No rich text |
| 11 | Enquiries | Kept for 12 months. Lawyer to confirm |
| 12 | Offers, Careers and reviews | After S3 |
| 13 | MRP | Stored only. Never struck through, never used for a discount |
| 14 | Missing sizes | A product with no sizes has no Dimensions section |
| 15 | `get_model_info` (C13) | Stays in S4 |

## 1. Milestones

Hours are Claude's working time, with tests and both full suites. They leave out reviews and waiting for QNC.

| # | Delivers | Depends on | Hours |
|---|---|---|---|
| 1 | Catalogue models, migrations, the five categories, SKU rules, price history | Decisions 1 to 3 | 1 |
| 2 | Product pictures: checks, sizes, storage | 1 | 0.75 |
| 3 | Product admin in Unfold: variants, pictures, publish checks, archive | 1, 2 | 1 |
| 4 | Spreadsheet template; check, import and export commands | 1, 2 | 1.25 |
| 5 | `CATALOGUE_SOURCE`; listing, sub-categories and menu from the database | 1, 2 | 1.25 |
| 6 | Product page and search | 5 | 1 |
| 7 | Cart, checkout, home page products, `get_price` and `get_variant_prices` | 6 | 1 |
| 8 | Prior-price display with `PriceReduction` and the opening day, built but switched off | 1, 5, 6; the lawyer to switch it on | 0.75 |
| 9 | `HomePicture` and `HomeSlide`: upload, crop, order, dates | 2 | 1 |
| 10 | Policy, About and room page texts and photos; menu, category and Contact pictures | 2 | 1.25 |
| 11 | Enquiries saved and emailed, with a rate limit, retries, an email log and the 12-month deletion | None | 0.75 |
| 12 | Site settings (hours for each day), staff roles, `launch_check` on real rows, the first real import on staging | 1 to 11, QNC's data | 1 |

Milestones 9 to 11 can move earlier if QNC's texts and photos arrive first. Cart and order tables are S3.

**Order (changed 2 January 2027):** 1, 2, 4, 3, then 5 to 12. The spreadsheet (4) comes before the admin (3), so that the template can go to QNC sooner.

**For milestone 5:** a category's address includes its parent, such as `/shop/steel/bunk-beds/` and `/shop/kids/bunk-beds/`, because slugs are unique only within a parent. Find a category by `Category.path`, never by its slug alone.

## 2. Models

Fields: `DATA_MODEL.md` section 4. How they map to the pages:

| Field | Where it shows |
|---|---|
| `category`, `also_in` | The breadcrumb uses the first; listings and filters use both |
| `name`, `slug`, `sku` | Title, address, structured data |
| `short_description`, `description`, `key_features`, `in_the_box`, `care_instructions` | Product page sections. Blank hides the section |
| `material`, `size_text` | The card's line, "Fabric · 3 seater", and search |
| `colour`, `family`, `finish` | "Also available in", details, search |
| Sizes and `ProductDimension` rows | The Dimensions table and drawing, in cm |
| `option_label`; the variants' `size_label` | The variant choice |
| `hsn_code`, `code_type`, `gst_rate`, `unit` | GST in the cart and checkout; the planner |
| `country_of_origin`, `importer` | Product details |
| `warranty`, `returns_note` | Returns and warranty, above the shop's general text |
| `is_active`, `is_featured` | On the website or archived; the home page and the "Featured" order |
| Variant `price` | Every price |
| `track_stock`, `stock_qty`, `lead_time_days` | In stock, Out of stock or Made to order |

To publish, a product needs a tax code and its type, a GST rate, a unit, one picture that is ready and one active variant (`catalog/publishing.py`, milestone 3).

**The product admin** (`catalog/admin.py`, built 2 January 2027):

- A product is hidden, on the website or archived. Archived products (`Product.archived_at`) leave the ordinary list, and the "State" filter shows them. Products and variants are never deleted.
- The buttons under the form save first, then publish, hide, archive or restore. If something is missing, the changes are saved, the product stays hidden, and the page lists what to do. The list can do the same for several products.
- While a product is on the website, a change that would leave it without a tax code, a GST rate, an active variant or a ready picture is refused, and its address can't be changed.
- SKUs can't be changed once saved. A new price goes into the price history.
- Sizes are typed in centimetres and stored in millimetres.
- Top categories can't be deleted, because the menu and the footer link to them. A category with products can't be deleted either.
- Staff roles come in milestone 12. Until then only a superuser, or staff given the permissions by hand, can use it.

## 3. What the planner relies on

- `get_variant_prices` keeps its signature and output: one query for up to 500 SKUs, `Decimal` prices with 2 places, units from C2.
- `get_model_url` does not change. It belongs to the planner and takes only a SKU.
- `get_model_info` (S4): the store passes `Product.sku` and its variants' SKUs in one call, and uses the variant's result first, then the product's.
- `get_model_url` also matches the planner's own item codes. With the planner on, the import reports any store SKU that equals one.

## 4. Spreadsheet for QNC

One `.xlsx` file with three sheets:

1. **Products:** one row for each variant. The product's columns may be blank on its later rows, which means "same as the first row".
2. **How to fill in:** every column, whether it is required, what to write, and one filled example product.
3. **Lists:** the values behind the dropdowns: category, unit, GST rate, code type, Yes or No, material and colour.

The blank file is `docs/QNC_product_template.xlsx`. The code is in `catalog/spreadsheet/`.

| Group | Columns |
|---|---|
| Product | Code, name, category, other categories, suggested category, descriptions, features, in the box, care, material, colour, colour square, finish, family, size on the card |
| Sizes | Width, depth and height in cm; other sizes as `Seat height: 44; Seat depth: 56` |
| Tax and legal | Tax code and type, GST rate, unit, country, importer, warranty, returns |
| Variant | Option label (one for the product), SKU, size, its own width, depth and height if they differ, price, MRP, stock, made to order, days, default, active |
| Pictures | File names in order, or found by SKU (`SOF-0012_1.jpg`); alt text |

| Command | What it does |
|---|---|
| `product_template` | Writes the blank file |
| `check_products FILE --pictures FOLDER` | Lists every problem with its row and column, and every change an import would make. Saves nothing |
| `import_products FILE --pictures FOLDER` | Runs the same check, and stops at any error. Then saves all the product data or none of it |
| `export_products` | Writes the products now in the shop in the same format |

- It checks for repeated, reserved or sample SKUs, product columns that differ between rows, 18% read by Excel as 0.18, an MRP below the price, unknown dropdown values, and pictures that are missing, too small, not square or not used.
- Importing again updates by SKU and never duplicates. Products that are not in the file stay as they are.
- A blank cell keeps the old value. The word `CLEAR` empties it.
- New products are saved hidden. Staff publish them (milestone 3), and an import never hides or publishes a product.
- **Categories:** the dropdown has the sub-categories in the database, and those of the preview menu that are not there yet. An import adds the ones that are used. Any other name is an error. When QNC's final list is in, the preview menu's are no longer offered (milestone 5).
- **Suggested category:** for a new product when no listed category fits. `check_products` warns with the row number, and `import_products` refuses the file until staff have added the category. Then the product goes in it, by its full name (`Steel furniture > Shoe racks`) or its own if only one category has it.
- **Materials and colours:** a new material is added, with a warning to check its spelling. A new colour outside the standard list needs its square (`#26364F`).
- **Pictures:** the Pictures column wins over file names. `CODE_1.jpg` belongs to the product and `SKU_1.jpg` to that variant. A photo that is already there, with the same content, is kept. Without `--pictures`, new file names are left for later with a warning.
- Formulas, dates made by Excel and headings that are not in the template are errors. At most 5,000 rows.
- Stock is set only for new variants, unless `--with-stock` is given, so an old file can't undo sales.

## 5. Sample mode

- `CATALOGUE_SOURCE` is `sample` or `database` (`DATA_MODEL.md`, "Where the products come from"). Both feed the same listing, filter and card code (`catalog/listing.py`). `sample` is the default everywhere. Production refuses to start with `database` until milestone 12.
- To switch a site: back up, import, check, set `CATALOGUE_SOURCE=database`, restart. Setting it back undoes it, and nothing is deleted.
- **Since milestone 5** the listings, sub-categories, menu and footer links follow the setting (`catalog/database.py`), **since milestone 6** the product page and search, and **since milestone 7** the cart, the checkout, "Featured furniture" on the home page and the planner's prices (`get_variant_prices`).
- **What is listed:** products on the website with an active variant, sold by number or set, in at least one category that isn't hidden. "Also in" categories list them too. Hiding a category hides its page and its menu link, and a product that is in no other category.
- **Order:** "Featured" shows featured products first, then the order in which they were added. The price is the variant shown first: the default, or the first other one that can be bought when the default has sold out. A card says "Out of stock" when every variant has sold out.
- **Discounts:** real products have none until milestone 8, so the Discount filter stays hidden. An MRP is never used.
- **Menu:** the five top categories are fixed. Staff add sub-categories, with their menu heading and order. A sub-category with no products listed is left out of the menu and the filters until it has one. Its page still opens (200, `noindex`) and says "No products here yet", with links to its top category and the shop.
- **Product page:** only products that are listed have one. The breadcrumb uses the main category, or another that lists the product when that one is hidden. Blank sections are hidden, and so are inactive variants and their pictures.
- **Choice buttons** say the variants' sizes. When those don't tell the variants apart, they say their names, or their colours. Without an option label the heading is "Option".
- **Structured data** has only what is filled in. It has no brand, because the store doesn't record who makes a product.
- **Search:** each server process keeps its own index. A word in Redis changes when a product, variant, category, material or colour is saved, and then each process indexes again. It also does so every 5 minutes. A change of stock or price doesn't need it.
- `manage.py create_test_products` makes test products on a developer's computer. It refuses on servers.
- It never switches by itself: one test product would otherwise empty the sample shop.
- **Cart:** it takes only variants that the shop lists and that can be bought now, and never more than the stock (or 10). Each time the cart or the checkout opens, every line is checked again. A product that was hidden, archived or sold out is taken out, and a quantity above the stock goes down to it. The next cart or checkout page says so, once. Stock is not reserved: that is S3, when an order is placed.
- **Home page:** the first four products in "Featured" order that can be bought. With none, the section is hidden.
- `get_price` and `get_prices` give a variant's price to the product page, the cart and the planner. There are no offers yet, so it is the variant's own price.
- The sample cart, the coupon codes, the delivery charge and the sample payment still belong to `SHOW_SAMPLE_CONTENT`. Without it, real products can be put in the cart but not paid for until S3.
- After the switch, old sample carts drop the lines they can't find and say so, and planner items linked to sample SKUs show "Not available" until they are linked to real ones.
- The sample SKUs look real (`STL-0017-183`). The admin and the import refuse them for real products.

## 6. Pictures

- The rules and sizes are in `DATA_MODEL.md` ("ProductImage"). iPhone HEIC files are refused with a clear message. Location data is removed.
- Target file sizes: 40 KB at 400 px, 100 KB at 800 px and 350 KB at 2000 px. The largest loads only for the zoom.
- Made by Celery. A picture counts for publishing only when its sizes are ready.
- If a file is lost later, cards show the "Product photo" box, the product page shows one plain box, and link previews leave the picture out.

## 7. Tests and speed

- From milestone 5, the listing, product, search, cart and checkout tests run on both sources.
- The layout check gets: names of 200 characters, 12 variants, long variant names, no discount, no pictures, 15 pictures, no sizes, prices in lakhs, and an empty category.

| Page | Most database queries | Checked with |
|---|---|---|
| Listing | 8 | 50 and 1,000 products, the same count |
| Product page | 10 | 1 and 12 variants, the same count |
| Search | 6 once its index is ready | 1,000 products |
| `get_variant_prices` | 1 | 500 SKUs |

Checked in milestone 5: a listing makes the same number of queries with 50 and 1,000 products, at most 5 with the categories in the cache. The categories for the menu are kept in Redis and cleared when one is saved. Checked in milestone 6: a product page makes the same number of queries with 1 and 12 variants, at most 10, and a search of 1,000 products at most 6 once its index is ready.

## 8. What we need from QNC

| Milestone | From QNC | Until then |
|---|---|---|
| 1, 3 | The final list of sub-categories | The sample menu |
| 2 | 5 to 10 real photos as a trial | Sample pictures |
| 4 | 10 trial rows, then the full file; tax codes and rates from the CA | Everything can be built, and the template sent |
| 5 to 7 | Nothing new | Test data |
| 8 | The lawyer's answer; earlier prices with dates | Built, switched off |
| 9 | Home page and slider photos | Samples |
| 10 | Approved policy texts, About answers, room photos | The admin for them |
| 11 | Who gets enquiry emails, the consent wording, the email account | Local testing |
| 12 | Business details, hours for each day, the staff list and roles | Roles and checks |
