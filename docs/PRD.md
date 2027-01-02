# PRD: Furniture store and website

Status: draft for review
Owner: store developer, Softverses IT Solutions
Related docs: `DATA_MODEL.md`, `INTEGRATION.md`, `DEPLOYMENT.md`

Items marked **[D1]**, **[D2]** and so on are open decisions, listed in section 8 with the default we build if nobody decides. Don't present a default to the client as something they agreed to.

---

## 1. What we are building

A website for a furniture and home-interiors business in Kerala, in three parts:

| Part | What it is | Built by |
|---|---|---|
| A. Showroom | Content pages that show the range and bring enquiries | Store track |
| B. Online store | Catalogue, cart, Razorpay checkout, orders, GST invoices | Store track |
| C. 3D Room Planner | 3D design, live estimate, quotation, booking payment | Akhil (`planner` app) |

This PRD covers A and B, plus the places where C plugs in. All three run in one Django project with one database, one login and one admin.

### Goals

1. A customer can find a product, pay for it and track it without calling the shop.
2. A customer can reach the 3D planner from any relevant page and pay for a planner quotation through the same checkout.
3. The client's staff can run products, prices, stock, offers, orders and content from the admin without a developer.
4. Every paid order produces GST documents the client's CA accepts.

### Users

| User | Needs |
|---|---|
| Visitor | Browse, see prices, contact by WhatsApp, phone or form |
| Customer (logged in) | Buy, pay, track orders, download invoices, manage addresses |
| Interior customer | See interior work, open the planner, pay a booking advance |
| Job applicant | See openings, send a CV |
| Shop staff | Update products and stock, process orders, answer enquiries |
| Shop owner | All of the above, plus offers, push campaigns and staff accounts |

---

## 2. Scope

### In scope

Sections 4 and 5 of this document.

**Change request, pending client confirmation: coupon codes** (asked for on 22 December 2026). A customer can enter one coupon code in the cart. S1 shows it on the cart page with two sample codes only, while sample content shows (docs/DESIGN.md §8.7); the discount and its effect on GST follow the coupon allocation rule in docs/DATA_MODEL.md. S3 work, once the client confirms:

- a coupon model: code, percentage or fixed amount, minimum order, start and end;
- admin to add, change and switch off coupons;
- limits: total uses, uses per customer, which products or categories it covers, and how it works with offers;
- the coupon on the order and the GST invoice (each line's share of the discount);
- refunds and cancellations of discounted orders (how much is refunded per line).

### Out of scope (store track)

- 3D editor, 3D catalogue, designs, estimates, quotations, planner leads (part C)
- Cash on delivery, EMI plans outside what Razorpay offers, wallets, loyalty points
- Product reviews and ratings, wishlist, product comparison
- Courier API integration **[D6]**, WhatsApp API messages **[D7]**
- Multiple languages, multiple currencies, multiple sellers
- Native mobile apps
- Accounting or Tally sync
- Writing content or photographing products: the client supplies all of it

Anything not listed in sections 4 and 5 is a change request.

---

## 3. Rules that apply everywhere

1. **Mobile first.** Design at 360 px, then scale up. Most traffic will be phones.
2. **One source for tax.** Only `core.tax.calculate_gst` calculates GST. No template, view or script repeats the maths.
3. **One source for price.** Only `catalog.pricing.get_price(variant)` returns a selling price.
4. **The server decides money.** Never trust a price, total or discount sent by the browser.
5. **Payment is confirmed by Razorpay, not by the browser.** See PAY-03.
6. **The store runs without the planner.** When `PLANNER_ENABLED` is False, no page links to `/planner/`, every 3D view is hidden, and nothing errors. `/planner/` and `/api/planner/` return 404. Two things stay, pointing to the store instead: the home page's "Plan your space in 3D" section (id `design-3d`), with an "Opening soon" label and a "Plan your room with us" button to the Contact page; and the "Plan your space in 3D" link in the header and phone menu, which goes to that section (`/#design-3d`). `core/planner_cta.py` is the one place that decides these labels and links.
7. **Orders are history.** Price, tax, title and address are copied onto the order. Later product edits never change an old order.
8. **Private files stay private.** CVs, invoices and receipts are never on a public or CDN URL.

---

## 4. Pages

Phase S1 builds each of these as a static template. Later phases connect them to data. Build shared components first (header, footer, product card, filter panel, form field, price block, status timeline), because most pages reuse them.

| # | Page | URL | Main content | Data phase |
|---|---|---|---|---|
| 1 | Home | `/` | Banner slider, two paths (Home interiors, Shop furniture), interiors room by room, "Plan your space in 3D" band, shop by range with the current offer and four featured products, reviews, showroom, WhatsApp help line (docs/DESIGN.md §8) | S2 |
| 2 | About Us | `/about/` | Story, what QNC makes and sells, how it works, team or values, showroom photos, business details. S1: the page, with tagged sample text until QNC sends its own; a 404 on production until the needed text exists (docs/DESIGN.md §8.16) | S2 |
| 3 | Category pages (Steel, Wooden, Sofas, Kids, Accessories) | `/shop/<category>/`, the shop listing (page 6). The old showroom URLs `/steel-furniture/`, `/wooden-furniture/` and `/sofas/` redirect permanently (301) to `/shop/steel/`, `/shop/wooden/` and `/shop/sofas/` | See page 6. There is no separate showroom category page | S2 |
| 4 | Home Interior hub | `/home-interior/` | Four room cards, process, enquiry button | S2 |
| 5 | Interior room (one template: Kitchen, Bedroom, Dining, Living) | `/home-interior/<room>/`: `kitchen`, `bedroom`, `dining` or `living-room` | Photos, details, video, planner link, enquiry form | S2 |
| 6 | Shop listing | `/shop/`, `/shop/<category>/`, `/shop/<category>/<sub-category>/` (short sub-category slugs, such as `/shop/sofas/3-seater/`). Filters, sort and page are GET parameters | Breadcrumb, intro, product grid, filters (price, product type, discount), sort, pagination, Plan in 3D band, help section (docs/DESIGN.md section 8.5) | S2 |
| 7 | Product | `/product/<slug>/`, outside the category path, so moving a product to another category never breaks its link. `?variant=<sku>` picks a variant; the canonical URL has no query | Gallery, 3D view, variants, price, stock, Add to Cart, Buy Now (from S3, with the cart and checkout), specifications | S2 (3D in S4) |
| 8 | Search results | `/shop/search/?q=<words>` | Same grid, filters, sort and pages as the listing. Searches the name, category, product type, material, colour, finish, size and SKU, and other names customers use. Never indexed. S1: the page, over the sample products (docs/DESIGN.md §8.14). S2: the real products, and suggestions while typing | S2 |
| 9 | Offers | `/offers/` | Offer slider, offer cards, push opt-in | After S3 |
| 10 | Offer detail | `/offers/<slug>/` | Offer banner, terms, products in the offer | After S3 |
| 11 | Cart | `/cart/` | Items, quantity, price, total. S1: the page, on a session cart with sample content and no models (docs/DESIGN.md §8.7) | S3 |
| 12 | Checkout | `/checkout/` | Address, billing and GSTIN, summary. S1: the page on the session cart and session data, with a sample delivery charge and sample payment, no models (docs/DESIGN.md §8.9). Needs an account (CHK-01) | S3 |
| 13 | Pay | `/checkout/pay/<order-uuid>/` | Order summary, amount payable now, Razorpay button. S1: a sample payment page at `/checkout/pay/` (no UUID, no order yet), only while `SHOW_SAMPLE_CONTENT` is True: "Sample payment. No money is taken.", with the ways to pay, "Pay ₹x (sample)" and "Payment failed (sample)" (docs/DESIGN.md §8.9) | S3 |
| 14 | Payment result | `/checkout/result/<order-uuid>/` | Confirmed, processing or failed state. S1: success opens the order confirmation (page 28); a failed payment stays on the payment page with "Your payment didn't go through. No money was taken. Your cart is saved, so you can try again or choose another way to pay.", the terms still agreed | S3 |
| 15 | Login | `/accounts/login/` | Email and password, supports `?next=`. Built in S1 (docs/DESIGN.md §8.8) | S1 |
| 16 | Register | `/accounts/register/` | Name, email, phone, password, supports `?next=`. Built in S1 | S1 |
| 17 | Forgot and reset password | `/accounts/password/reset/...` | Request, sent, new password, done. Built in S1 | S1 |
| 18 | My account | `/account/` | Summary, recent orders, link to saved 3D designs — not in scope for now (decision 22 Dec). The S1 placeholder with "Log out" stays; customers see order status on the tracking page (page 29) | S3 |
| 19 | Profile | `/account/profile/` | Name, phone, password change — not in scope for now (decision 22 Dec) | S3 |
| 20 | Addresses | `/account/addresses/` | List, add, edit, delete, set default — not in scope for now (decision 22 Dec). Checkout's address form (`orders.forms.AddressForm`) has the same fields as `accounts.Address`, so it can be reused | S3 |
| 21 | Order history | `/accounts/orders/` | Cards, newest first, 10 a page: pictures, number, dates, status, items, total, progress, and one action, "View order". "Complete payment" comes in S3 (PAY-12). Log in required, never indexed. Opened from the header's account menu. S1: the sample orders, only while `SHOW_SAMPLE_CONTENT` is True; on production "You have no orders yet" (docs/DESIGN.md §8.17). S3: the customer's own orders (ACC-07) | S1 (sample), S3 |
| 22 | Order detail and tracking | `/account/orders/<order-uuid>/` | Items, timeline, payments, documents — not in scope for now (decision 22 Dec). Order status comes from the tracking page (page 29) instead | S3 |
| 23 | Careers | `/careers/` | Open jobs | After S3 |
| 24 | Job and application | `/careers/<slug>/` | Description, application form, CV upload | After S3 |
| 25 | Contact | `/contact/` | Phone, WhatsApp, email and "Get directions" (a Google Maps link; no embedded map), Visit our showroom, enquiry form, and "Complaints and customer care" (`/contact/#grievance`): customer care, the grievance officer, how to complain and the business details. `?order=<number>` only starts the message with "About order …". S1: the page, with the enquiry form in sample mode (docs/DESIGN.md §8.13) | S2 |
| 26 | Policy (one template: privacy, terms, refund, shipping, warranty, dark patterns certificate) | `/privacy-policy/`, `/terms/`, `/refund-policy/`, `/shipping-policy/`, `/warranty/`, `/dark-patterns-certificate/` | Text from QNC, checked by its lawyer. S1: the pages, with the text in `core/policies.py` and marked "[Text from QNC]" boxes only while `SHOW_SAMPLE_CONTENT` is True (docs/DESIGN.md §8.15). S2: text from admin. On production a page with missing text is a 404 and nothing links to it | S2. The text is needed **before launch** |
| 27 | Error pages | none | 404, 403, 500, maintenance | S1 |
| 28 | Order confirmation | `/order/<order-uuid>/?t=<signed token>` | The order page, the same for every status: status, progress line (not when cancelled), the real dates, items, addresses and totals with the GST lines. Once, straight after the payment, it is the confirmation instead: a tick, "Thank you, <first name>. Your order is placed.", the order number large, where the details were emailed, what happens next, items, addresses, price summary with the GST lines, "Track your order" and "Continue shopping". With `view=status` the same URL is the tracking result. The order number is never in a URL; the token is the order's UUID signed with `django.core.signing`, valid for 30 days. The signed-in owner opens it without the token (ACC-07). S1: sample orders in the session, numbered `SAMPLE-ORD/26-27/00001` (docs/DESIGN.md §8.10) | S1 (sample), S3 |
| 29 | Track your order | `/track/` | Order number (as the customer sees it, spaces and capitals ignored) and the phone or email used for the order; one message for any mismatch; 5 failed tries per IP address in 15 minutes (ACC-06's helper and X-Real-IP rule). The result: number, date, status timeline (Order placed, Confirmed, In production or Being prepared, Dispatched with the courier and tracking number, Delivered; Cancelled on its own), items, delivery address with the phone partly hidden, "Need help?". Linked from the footer and the cart. S1: three fixed sample orders and the sample checkout's orders (docs/DESIGN.md §8.11) | S1 (sample), S3 |

**Reserved for the planner:** `/planner/` and `/api/planner/`. No store URL may start with either.

Razorpay webhook endpoint: `/payments/webhook/razorpay/`. It has no page and is CSRF-exempt because it is verified by signature.

### Planner links

| From | Link (planner on) | Planner off |
|---|---|---|
| Header and phone menu, "Plan your space in 3D" | `/planner/` | `/#design-3d` (the home page section) |
| Home, "Plan your space in 3D" section | `/planner/` ("Start designing") | `/contact/` ("Plan your room with us") |
| Kitchen | `/planner/?room=kitchen` | The enquiry form on the page ("Plan your room with us") |
| Living | `/planner/?room=living` | The enquiry form on the page ("Plan your room with us") |
| Bedroom | `/planner/?room=bedroom` | The enquiry form on the page ("Plan your room with us") |
| Dining | `/planner/?room=dining` (free placement, as for living) **[D9]** | The enquiry form on the page ("Plan your room with us") |
| Home interior | `/planner/` ("Start designing"), and a link for each room | The enquiry form on the page |
| About | `/planner/` ("Start designing"), and a link for each room | `/home-interior/#enquiry` |

The `?room=` values are C8 in `INTEGRATION.md`: `kitchen`, `living`, `bedroom` and `dining`; the planner ignores unknown values. Akhil agreed to them on 21 December 2026.

---

## 5. Functional requirements

### 5.1 Accounts (ACC)

- **ACC-01** Register with name, email, phone and password. Email is the login and is unique regardless of capital letters.
- **ACC-02** Log in with email and password. `?next=` returns the customer to where they were. Only same-site paths are accepted in `next`. Login and register keep the whole `next` value, including its query string (for example `next=/planner/?room=kitchen&restore=draft`, URL-encoded; INTEGRATION.md C11), checked with Django's `url_has_allowed_host_and_scheme`: no other hosts, no protocol-relative `//`, no `javascript:`; anything else falls back to the home page. Register keeps `next` through to the logged-in redirect. Tests: a `next` with two query parameters kept exactly; an encoded `next`; an external URL refused; `//evil.example` refused; register keeping `next` through to the logged-in redirect.
- **ACC-03** Reset a forgotten password by emailed link. The page shows the same message whether or not the email exists.
- **ACC-04** A guest's cart is merged into their account cart on login. Quantities are added, up to available stock.
- **ACC-05** Save several addresses, with one default. State is chosen from a fixed list, because it decides the GST type.
- **ACC-06** Login, registration and reset are rate-limited by IP address and by email. Limits: 5 failed log ins per email and 20 per IP address in 15 minutes; 10 registrations per IP address an hour; 3 reset requests per email and 10 per IP address an hour (over the limit the reset page looks the same and nothing is sent). Behind Nginx the IP address comes only from `X-Real-IP`, set by Nginx (docs/DEPLOYMENT.md).
- **ACC-07** A customer can only open their own orders, addresses and documents. Another customer's UUID returns 404.
- **ACC-08** On an account deletion request, staff anonymise the profile and delete addresses. Orders and tax documents are kept.

### 5.2 Catalogue (CAT)

- **CAT-01** Five top categories at launch: Steel, Wooden, Kids, Accessories, Sofas. Staff can add sub-categories.
- **CAT-02** Showroom pages (Steel, Wooden, Sofas) and the shop read the same products. Staff never enter a product twice.
- **CAT-03** Every sellable item is a variant with its own SKU, price and stock. A product without options has one variant.
- **CAT-04** SKUs are unique across products and variants, cannot be edited after creation, and are never reused, even after a product is removed.
- **CAT-05** Products are archived (hidden), not deleted.
- **CAT-06** Listing filters: sub-category, price range, material, colour, in stock, on offer. Sort: newest, price low to high, price high to low. Filters live in the URL so a filtered page can be shared.
- **CAT-07** Prices are shown including GST **[D1]**. The MRP is stored for the shop's records only: it is never struck through and never makes a discount. A struck price is always the real prior price. **On production no struck price, "% off" or Discount filter shows** until QNC's lawyer confirms the prior-price rule (E-Commerce Rules, rule 4(13)) and S2 records real prior prices (docs/DATA_MODEL.md, "Prior price and price history").
- **CAT-08** An item that is out of stock shows "Out of stock" and an enquiry button. A made-to-order item can be bought with no stock. It shows a number of days only when its variant has `lead_time_days` filled in (the client's real data); otherwise it shows "Made to order. We'll confirm the delivery date after your order." No page promises a number of days that is not in the product's data.
- **CAT-09** The product page shows a 3D view only when `PLANNER_ENABLED` is True and `planner.services.get_model_url(sku)` returns a URL. Try the selected variant's SKU first, then the product SKU. Load the viewer only when the customer taps "View in 3D".
- **CAT-10** A product can't be published without an HSN or SAC code and its type, a GST rate, a unit, at least one picture that is ready and at least one active variant.
- **CAT-11** A product has one main sub-category and can also be listed in others ("also in").
- **CAT-12** Products sold by running or square feet are for the 3D planner only and hidden from the shop for now.
- **CAT-13** `CATALOGUE_SOURCE` says whether a site shows the sample catalogue or the real one (docs/DATA_MODEL.md, "Where the products come from"). Production only ever shows the real one, and may not use it until S2 milestone 12.

### 5.3 Offers (OFF)

- **OFF-01** An offer has a title, banner, text, terms, start and end time, and the products or categories it covers.
- **OFF-02** An offer may carry a percentage discount. If it does, the discount applies automatically while the offer is live.
- **OFF-03** Offers don't stack. If several apply, the largest discount wins.
- **OFF-04** Offers start and end by their dates without anyone touching the admin.
- **OFF-05** The price is worked out again at checkout. If an offer ended after the item was added, the customer sees the new price before paying.

### 5.4 Cart and checkout (CHK)

- **CHK-01** Visitors can use the cart without an account. Login is required at checkout **[D4]**.
- **CHK-02** Buy Now adds the item and goes straight to checkout.
- **CHK-03** The cart stores items and quantities, never prices.
- **CHK-04** Checkout collects a delivery address, an optional different billing address, and an optional company name and GSTIN.
- **CHK-05** The delivery state is the place of supply. Kerala gives CGST and SGST. Any other state gives IGST.
- **CHK-06** A delivery charge, if any, is added as its own order line so it is taxed and invoiced like the rest **[D3]**.
- **CHK-07** Checkout refuses states marked as not served.
- **CHK-08** Placing an order calls `orders.services.create_order(...)` and redirects to `orders:pay`. Store and planner orders use the same function and the same page.
- **CHK-09** The cart is emptied when the order is paid, not when it is created. If the customer goes back and checks out again, the earlier unpaid order is cancelled.
- **CHK-10** Unpaid store orders are cancelled automatically after 72 hours. Unpaid planner orders are not.
- **CHK-11** Checkout is closed until the Terms, Refund and Shipping policies are published, because the customer agrees to them there. The cart says "Online orders are not open yet" and links to the Contact page (`core.policies.checkout_open`).
- **CHK-12** The cart shows "Total before delivery", never a plain "Total". The product page and the cart show the delivery charge when it is the same for every order, otherwise "Delivery is worked out at checkout".

### 5.5 Payments (PAY)

- **PAY-01** The pay page works for any order with an amount due, from the store or the planner.
- **PAY-02** It charges `amount_due`, which can be less than the order total (booking advance).
- **PAY-03** An order is marked paid only after Razorpay confirms it server to server: normally by a verified webhook, otherwise by our own check of the Razorpay API. The browser callback only decides which screen to show.
- **PAY-04** The webhook signature is checked on the raw request body. Invalid signatures get a 400 and change nothing.
- **PAY-05** The webhook stores the event, answers within 5 seconds and processes it in Celery. Duplicate and out-of-order events are harmless.
- **PAY-06** Every 10 minutes a job checks open Razorpay orders older than 15 minutes, so a missed webhook doesn't lose a payment.
- **PAY-07** `order_paid` is sent once per order. The sending method is in `DATA_MODEL.md` section 8.
- **PAY-08** A failed payment leaves the order open so the customer can try again.
- **PAY-09** Staff can record an offline payment (bank transfer, cash, cheque) with a reference. This is how planner balances are collected at launch **[D2]**.
- **PAY-10** Refunds are made in the Razorpay dashboard. The refund webhook updates the order.
- **PAY-11** If money arrives for a cancelled order, or stock has run out, the payment is recorded, the order is flagged and staff are emailed. Money is never ignored.
- **PAY-12** (S3) Complete payment per order: an order whose payment is pending gets "Complete payment" on its card in the order history and on its order page, which opens `/checkout/pay/<order-uuid>/` for that order. Until then those show "View order" and "Payment is pending." with no payment button.

### 5.6 Orders and GST documents (ORD)

- **ORD-01** Statuses: Pending payment, Confirmed, Processing, Dispatched, Delivered, Cancelled. Allowed moves are in `DATA_MODEL.md` section 6.
- **ORD-02** Every change is logged with time, staff member and an optional note, and shown to the customer as a timeline.
- **ORD-03** Staff can enter a courier name, tracking number and tracking link by hand.
- **ORD-04** Every payment received produces a receipt voucher PDF. Moving the order to Dispatched produces the tax invoice PDF **[D5]**.
- **ORD-05** The tax invoice shows: seller name, address and GSTIN; invoice number and date; buyer name, address and GSTIN if given; place of supply; for each line HSN or SAC, quantity and unit, taxable value, GST rate and amount; totals; and amount in words. The CA approves the layout before launch.
- **ORD-06** Invoice numbers run without gaps, restart each financial year (1 April) and are at most 16 characters, for example `INV/26-27/00001`.
- **ORD-07** An issued document is never edited or regenerated with different figures.
- **ORD-08** Customers download documents from the order page through a short-lived private link.

### 5.7 Content (CON)

- **CON-01** Staff manage the home page's banner slider from the admin: slides with a heading, one line, a button and its link, a picture for desktop and one for phones, an order, and start and end dates. A slide shows only between its dates and only with a picture; with no slide to show, the page has no slider (docs/DESIGN.md §8.0). Staff also upload, crop and replace the picture in every other place on the home page (§8.2).
- **CON-02** Staff edit About, policy and interior room pages, including photos and video links.
- **CON-03** Videos are YouTube or Vimeo embeds and load only when tapped.
- **CON-04** Staff manage business details (phones, emails, WhatsApp number, address, map, social links) in one place, used across the site.
- **CON-05** Careers: staff publish jobs with a closing date. Applicants upload a PDF, DOC or DOCX up to 5 MB. Type is checked by content, not only by file name.
- **CON-06** CVs are visible only to staff with the careers permission and are deleted 180 days after the application **[D10]**.
- **CON-07** Contact and enquiry forms save to the admin and email the shop. They have spam protection (honeypot field and rate limit).

### 5.8 Notifications (NOT)

| Event | Customer | Shop |
|---|---|---|
| Registration | Welcome email | none |
| Password reset | Reset link | none |
| Order confirmed (paid) | Email with receipt | Email |
| Payment failed | none, shown on screen | none |
| Order dispatched | Email with tax invoice and tracking | none |
| Order delivered | Email | none |
| Order cancelled or refunded | Email | Email |
| Order needs attention | none | Email |
| Enquiry | Copy by email | Email |
| Job application | Acknowledgement by email | Email |
| Offer campaign | Web push, if opted in | none |

- **NOT-01** All emails go through Celery with retries. A mail failure never blocks an order.
- **NOT-02** Ask for push permission only after the visitor taps "Get offer alerts", never on page load.
- **NOT-03** Staff send or schedule a push campaign from the admin, with a test send first.
- **NOT-04** On iPhone, web push works only after the visitor adds the site to the Home Screen. Tell the client before launch.

### 5.9 Admin (ADM)

- **ADM-01** Django Unfold, one admin for store and planner. Planner models appear under "3D Planner".
- **ADM-02** Roles: Owner (everything), Catalogue staff (products, stock, offers, content), Order staff (orders, customers, enquiries), HR (careers).
- **ADM-03** The dashboard shows orders to process, orders needing attention, low stock and new enquiries.
- **ADM-04** Order totals, tax, payments and issued documents are read-only for everyone.
- **ADM-05** Products are imported from an Excel file (docs/S2_PLAN.md section 4) that is checked in full before anything is saved. Importing again updates by SKU. Images are matched by file name, or by SKU in the file name.

---

## 6. Non-functional requirements

| Area | Requirement |
|---|---|
| Speed | On a mid-range Android over 4G: LCP under 2.5 s, CLS under 0.1 on home, listing and product pages |
| Images | Resized on upload, served as AVIF and WebP through the CDN, lazy-loaded below the fold. Product photos: square, at least 1200 px, and 2000 px for the full zoom |
| Browsers | Last two versions of Chrome, Safari, Edge and Firefox; Samsung Internet; iOS Safari 16 and later |
| Accessibility | Keyboard usable, visible focus, labelled fields, WCAG AA text contrast |
| SEO | Editable title and description, canonical URLs, sitemap.xml, robots.txt, Product and Breadcrumb structured data, Open Graph tags. Staging is blocked from search engines |
| Duplicate pages | Filtered and sorted listing URLs point their canonical to the plain category page |
| Security | HTTPS only, secure cookies, HSTS, CSRF on every form except the webhook, secrets only in environment variables, staff admin at a non-default URL |
| Backups | Nightly database dump stored off the server, kept 30 days. One restore tested before launch |
| Monitoring | Error tracking, uptime check, alert when Celery stops or webhooks fail |
| Time | Stored in UTC, shown in Asia/Kolkata |
| Tests | Required for tax, pricing, create_order, the payment flow and access control |

---

## 7. Phases and gates

| Phase | Weeks | Result | Gate |
|---|---|---|---|
| S0 Foundation | 1 | Skeleton, settings, User, tax, base templates, admin, staging | Skeleton live on staging, contract agreed with Akhil |
| S1 UI pages | 2 to 3 | Every page in section 4 as a static template | **Client approves the UI in writing** |
| S2 Catalogue and content | 4 | Models and admin, pages read real data (docs/S2_PLAN.md). Offers, Careers and reviews come after S3 | Client can add a product and see it live on staging |
| S3 Commerce | 5 to 6 | Cart, checkout, payments, orders, documents, accounts | Test order paid end to end. CA approves the invoice sample |
| S4 Push, SEO, polish | 7 to 8 | Push, SEO, performance, 3D view | Razorpay live account approved |
| S5 Merge, QA, launch | 9 to 12 | Planner merged, UAT, go-live | Policy text published. A planner quote paid on staging. Release checklist signed |

No back-end work on a page starts before the client has approved its UI.

---

## 8. Open decisions

If nobody decides by the "needed by" date, we build the default and tell the client.

| # | Question | Who decides | Default | Needed by |
|---|---|---|---|---|
| D1 | Are store prices entered and shown including GST? | Client | Yes, GST-inclusive | Week 1 |
| D2 | Planner checkout: advance or full payment? How is the balance collected? | Client | Booking advance, % set in admin. Balance recorded by staff as an offline payment | Week 1 |
| D3 | Delivery: which states, what charge, is assembly included? | Client | All India, free delivery, rules editable by state | Week 4 |
| D4 | Is guest checkout needed? QNC's lawyer should also say whether checkout may require an account. The plan, effort and risks are in `docs/GUEST_CHECKOUT_PLAN.md` | Client | No. An account is required, and can be created during checkout | Before S3 starts |
| D5 | When is the tax invoice issued, and how are advances documented? | Client's CA | Receipt voucher on payment, tax invoice on dispatch | Week 4 |
| D6 | Courier API? | Client | No. Manual tracking details | Week 5 |
| D7 | WhatsApp order messages? | Client | No. Chat button only | Week 5 |
| D8 | GST rates and HSN or SAC codes for every product and interior item | Client's CA | None. Placeholder rates are for staging only | Week 4 |
| D9 | What should the Dining page link to? | Client and Akhil | `/planner/?room=dining`. Akhil confirmed on 21 December 2026 that the planner supports it (free placement, as for living) | Week 2 |
| D10 | How long are CVs kept? | Client | 180 days | Week 4 |
| D11 | Refund and cancellation terms | Client | None. Razorpay needs a published policy | Week 6 |
| D12 | Who issues credit notes for refunds after invoicing? | Client's CA | The client's accountant, outside the website | Week 5 |
| D13 | From which day do prior prices count, and do showroom prices count? | Client's lawyer | From the shop's opening day, website prices only | Before offers open |
| D14 | How long are enquiries kept? | Client's lawyer | 12 months | Before launch |

---

## 9. Needed from the client

| Item | Needed by |
|---|---|
| Logo, brand colours, showroom photos | Week 1 |
| Real photos for the home page, the banners, the ranges, the menu, the interior rooms and finished work (`launch_check` lists each place). The site does not open without them | Before launch |
| For the Contact page: the showroom's exact name and address, and its Google Maps link ("Share", then "Copy link") | Week 4 |
| Opening hours for each day, with Sundays and holidays; is there more than one showroom? | Week 4 |
| The phone, WhatsApp number and email to show; who receives enquiries, and at which address | Week 4 |
| Approval of the enquiry consent wording: "I agree that QNC Interior may contact me about this enquiry." | Week 4 |
| "Which other words do your customers use for your products, including Malayalam words?" For search; the list so far is `OTHER_NAMES` in `catalog/search.py` | Week 4 |
| Domain and DNS access, business email accounts | Week 1 |
| Razorpay account in the client's name, KYC started | Week 2 |
| Product list in our Excel file, with photos | Week 4 |
| GSTIN, registered address, HSN codes and rates from the CA | Week 4 |
| About, interior and job content | Week 4 |
| Policy text for the six policy pages, approved by QNC's lawyer. Each page's boxes on staging say what is needed | Before launch |
| Legal name, head office address and any other branches | Before launch |
| Customer care landline, mobile and email; the grievance officer's name, designation, landline, mobile and email | Before launch |
| Short texts for product pages: delivery and installation, returns, cost of return shipping, ways to pay | Before launch |
| Country of origin for every product, the importer of imported ones, and each product's warranty, if any | Week 4 |
| The yearly dark patterns self-audit: its date and who signed it | Before launch |

---

## 10. Risks

| Risk | Effect | Action |
|---|---|---|
| Planner first merged in week 9 | Login, migration, admin and URL problems appear just before UAT | Akhil tags a stub release (`INTEGRATION.md` C9) by the end of week 2. Install it on staging then |
| Interior orders exceed payment limits | Standard UPI is capped at about ₹1 lakh per transaction, and Razorpay sets its own limit per account | Ask Razorpay for the account limit during KYC. Keep the booking advance under the UPI cap where possible |
| Interior work taxed differently from furniture | Installed kitchens may count as a works contract, which changes the tax code, the place of supply and tax on advances | Put this exact question to the CA in week 1 (D5, D8) |
| Late client content | Launch slips with the code finished | Dates in section 9 are gates. Report misses weekly |
| Razorpay live approval is late | Cannot launch | Start KYC in week 2. Publish policy pages on the live domain early |
| Launch close to 1 April | Invoice numbering restarts for the new financial year in the first weeks of trading | ORD-06 is covered by a test that crosses 31 March |
| S3 is the densest phase | Commerce overruns into polish | Build in this order: create_order, pay page, webhook, documents, accounts. Offers on price can move to S4 if needed |

---

## 11. Launch checklist (summary)

- [ ] UI approval in writing
- [ ] CA approval of HSN codes, rates, invoice and receipt samples
- [ ] Razorpay live keys, live webhook and automatic capture set, plus one real ₹1 payment refunded
- [ ] `python manage.py launch_check` on the production server says "Ready.". It lists every missing page, policy text, setting and placeholder, and changes nothing. The groups are below, under "What launch_check lists"
- [ ] Policy pages live
- [ ] **Real photos in every place that needs one.** The pictures on staging are our own renders, not QNC's products or projects, so production never shows them: until a photo arrives, its place is plain or hidden
- [ ] Site settings hold the real address, phone and Google Maps link: the Contact page gives the address and phone to search engines on production
- [ ] If analytics is added: it gets page addresses without the query string (`/shop/search/`, never `?q=…`), so no customer's search words are sent. Checked in the browser's network panel
- [ ] Search pages are `noindex` and not blocked in robots.txt, so search engines can read the `noindex`
- [ ] Planner quote to paid order tested on staging
- [ ] Backup restored once
- [ ] Error tracking and uptime alerts received by a person
- [ ] Staging blocked from search engines, production allowed
- [ ] Admin training done and roles assigned
- [ ] Code handover terms agreed, including the client's access to the planner package

### What launch_check lists

`python manage.py launch_check` (`core/launch.py`) checks the site the way production works. The live list always comes from the command; these are its groups.

**Pages not built**

- [ ] `/offers/`, an offer's own page, `/careers/`

**About page text** (page 2; a 404 on production until the first three are there)

- [ ] The banner line, "Who we are" and "What we make and sell"
- [ ] Left blank, is that right? "How we work", and the team or values (blank hides the section)

**Policy text** (page 26; a page with anything missing is a 404 on production)

- [ ] `/privacy-policy/`: what we collect, why, who we share it with, how long we keep it, your rights, contact
- [ ] `/terms/`: who we are, orders, prices and GST, ways to pay, cancellation, liability, disputes
- [ ] `/refund-policy/`: what can be returned, how to ask, cost of return shipping, refunds, exchange, cancelling an order, made to order
- [ ] `/shipping-policy/`: where we deliver, charges, delivery time, made to order, installation, damage on arrival
- [ ] `/warranty/`: what is covered, what is not, how to claim
- [ ] `/dark-patterns-certificate/`: the statement and the self-audit
- [ ] The "last updated" date of each page
- [ ] `/contact/#grievance`: how to make a complaint

**Site settings missing**

- [ ] Business name, legal name, GSTIN, showroom address, phone, email, opening hours, Google Maps link
- [ ] Customer care landline, mobile and email
- [ ] Grievance officer's name, designation, landline, mobile and email
- [ ] Delivery and installation, returns, cost of return shipping, ways to pay
- [ ] Dark patterns audit date and who signed it
- [ ] Order and enquiry alert emails, and the HSN or SAC code for delivery

**Site settings left blank** (allowed, but a person must agree that blank is right)

- [ ] Head office address (blank says it is the showroom), other branches, WhatsApp number, Facebook, Instagram and YouTube links

**Real photos missing** (a launch condition; the command lists every place, by page)

- [ ] Home page: the three slider pictures (without them there is no slider), the two path pictures, each room, each range, the showroom (`scripts/home_pictures.py --real`)
- [ ] Menu: one for each of the six menus
- [ ] Home interior and each room's page: the banner or main photo, and photos of finished work
- [ ] Contact, the policy pages and About us
- [ ] Every product

The decorative photos on Track your order, the order confirmation, the order history and the order page are only warnings: plain navy works there, so they can come after the launch. The four pictures of the home page's 3D scene are warnings too: they come from the planner team (`docs/INTERNAL_TODO.md`), and the plain band shows without them.

**Samples and placeholders**

- [ ] Real products (S2), enquiry form (S2), cart, orders and payment (S3), delivery charges (D3, S3)
- [ ] `SHOW_SAMPLE_CONTENT` is False

**Test accounts**

- [ ] No user has an `@example.com` email (`create_sample_login` makes one, in development only)

**To confirm by a person** (`CONFIRM` in `core/launch.py`; take an item out only when it is done)

- [ ] Lawyer: the prior-price rule; the complaint steps and every policy page; whether checkout may need an account (D4)
- [ ] CA: HSN codes, GST rates and how delivery is taxed
- [ ] QNC: country of origin and importers; warranties; joining the National Consumer Helpline's process; the dark patterns self-audit, with the 3D planner's pages, every year
- [ ] QNC: the wording of the home, interior and Contact pages
