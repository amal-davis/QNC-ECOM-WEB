# Design rules and components

Every page built from S1 onwards follows this file. To see every component in every state, run the dev server and open `/ui/`. That page exists only when `DEBUG` is True and returns 404 otherwise.

## 1. The idea

The idea comes from the logo: square-cornered panels inside a thick frame, like cabinet doors.

- **Use the frame only for the main banner and the category panels.** Keep everything else plain.
- Corners are square everywhere: no `border-radius`.
- No shadows on cards, no gradients, and no scroll animations.
- Motion only when someone opens or closes something, such as the drawer or the phone search row. Every animation uses `--motion-fast` or `--motion-medium`, and both become 0 for `prefers-reduced-motion`.
- Design for mobile first, at 360 px, then scale up. Nothing may scroll sideways at 360 px.
- Use sentence case everywhere: headings, buttons, links and badges. Never use all-caps labels or `text-transform: uppercase`. The only capitals are in the logo image itself.

## 2. Files

| File | What it holds |
|---|---|
| `static/css/tokens.css` | Font faces and every design variable: colours, type, spacing, sizes and motion |
| `static/css/base.css` | Reset, type, focus, layout, header, drawer, footer, WhatsApp button and the full-screen page |
| `static/css/components.css` | The shared components in section 7 |
| `static/css/preview.css` | Layout for `/ui/` only. Never load it on a real page |
| `static/js/site.js` | The menu drawer and the phone search row |
| `static/fonts/archivo/` | Archivo woff2 files and `LICENSE.txt` (SIL Open Font License 1.1) |
| `static/images/brand/` | The original logo and the files made from it |
| `scripts/build_brand_assets.py` | Rebuilds the logo and favicon files from the original |
| `templates/components/` | One partial per component |
| `templates/includes/` | Header, slim header, footer, menu links, WhatsApp button and icons |

The CSS is plain CSS and the JavaScript is vanilla, with no framework, no build step and no CDN. A page's own styles go in `components.css` if other pages may reuse them, or in a new, clearly named file loaded through `{% block extra_head %}`.

## 3. Colours

Always use the variables. Never write a hex value outside `tokens.css`.

| Variable | Hex | Use |
|---|---|---|
| `--color-navy` | #223A52 | Header, footer, frame, links, secondary buttons |
| `--color-amber` | #FFAF22 | Primary buttons, the 3D link, the cart count, accents on navy |
| `--color-ink` | #16283A | Text |
| `--color-muted` | #5B6875 | Help text, MRP, placeholders, input borders |
| `--color-panel` | #EEF1F4 | Panels, image placeholders, messages, disabled controls |
| `--color-line` | #D3DAE1 | Card borders and dividers only (decorative) |
| `--color-white` | #FFFFFF | The page background |
| `--color-success` | #1E7A46 | "In stock", "Save ₹…", success messages |
| `--color-error` | #B3261E | Field errors and error messages |

Rules:

- **Amber is never text or an icon on white.** Its contrast on white is about 1.9:1. Use amber as a background with navy text, or as an accent (text, icon or line) on navy.
- The page background is white.
- `--color-line` is too light for anything that must be seen. Input borders use `--color-muted`.
- Muted text is never used on navy.

`core/tests/test_contrast.py` reads the colours from `tokens.css`. It checks every pair below against WCAG 2.2 AA: 4.5:1 for text, and 3:1 for focus outlines, input borders and icons. It also checks that amber text appears only in CSS rules scoped to a navy surface. To use a new pair, add it to that test first.

| Text pairs that pass (4.5:1 or more) |
|---|
| Ink, navy or muted on white; ink, navy or muted on panel |
| White or amber on navy |
| Navy on amber |
| Success or error on white; white on success or error |

## 4. Font

The font is Archivo, a variable font with weight 100–900 and width 62–125%. It comes from `@fontsource-variable/archivo` 5.3.1 and is self-hosted as woff2, with no Google Fonts link and no CDN.

- `archivo-latin-wdth-normal.woff2` holds the Latin text and is preloaded in `base.html`.
- `archivo-rupee-wdth-normal.woff2` (about 2 KB) holds only ₹ (U+20B9), cut from the Latin-ext file, because the Latin file has no rupee sign. It is loaded with `unicode-range: U+20B9`, so the browser fetches it only on pages that show a price. To make it again, run fonttools in a throwaway venv (not a project dependency): `pyftsubset archivo-latin-ext-wdth-normal.woff2 --unicodes=U+20B9 --flavor=woff2 --layout-features= --no-hinting`.

| Style | Settings |
|---|---|
| Headings (`h1` to `h4`) | `font-stretch: 112%` (`--heading-stretch`), weight 650, line height 1.1 |
| Body | Normal width, weight 400, at least 16 px (`--text-base`), line height 1.55 |
| Sizes | `--text-sm` (15 px, for secondary details only), `--text-base`, `--text-lg`, `--text-xl`, `--text-2xl`, `--text-3xl` |

Use one `h1` per page, then `h2` for sections. Do not skip heading levels for size. Pick the level for the structure and change the size in CSS if needed.

## 5. Keyboard and focus

- Everything works with a keyboard, in a logical order.
- `:focus-visible` shows a 3 px outline, 2 px outside the element. Its colour comes from `--focus-color`, which each surface sets:
  - ink on white and panel (the default);
  - amber on navy (`.site-header`, `.site-footer`, `.surface-navy`);
  - navy on amber (`.surface-amber`, and the 3D link in the drawer).
- When you put content on a navy or amber background, add `surface-navy` or `surface-amber` to the container, so the outline and buttons adapt.
- Never remove an outline without giving the element a visible replacement. The product card and category panel do this deliberately.
- Every page starts with the skip link, "Skip to main content".
- Tap targets are at least 44 × 44 px (`--tap-size`). Inline text links are at least 24 px high.
- Icons are decorative (`aria-hidden`). Each one has visible text or visually hidden text next to it.
- Use `.visually-hidden` for text that only screen readers need.

## 6. Header, footer and page layout

### Page layout

- `.container` centres content at most 80 rem wide, with side padding. `.page` adds the usual top and bottom space.
- Put a page's content inside `{% block content %}`. Messages are shown above it automatically (section 7.10).

### Header (`templates/includes/header.html`, navy)

- **Desktop (1024 px and up), row 1:** logo, a wide search box, "Log in" or "My account", and the cart with its count.
- **Desktop, row 2:** Steel furniture, Wooden furniture, Sofas, Home interior, Shop all, Offers, and the amber "Design your space in 3D" block on the right.
- **Phones and tablets (from 360 px):** menu button, logo, search button and cart. The search button opens a search row under the header. The menu button opens the drawer.
- **The drawer** is a modal `<dialog>`. It traps focus while open, closes with Escape, its close button or a click outside, and returns focus to the menu button. The page behind it does not scroll.
- **Without JavaScript,** the menu links show in the header and the search box is always visible.
- **The 3D link** shows only when `PLANNER_ENABLED` is True. It points to the plain path `/planner/`, because planner URLs cannot be reversed while the planner is off.
- The current page's menu link gets `aria-current="page"`.
- Context: `cart_count` sets the count (0 until the cart is built in S3). `header_id` prefixes every id in the header. `base.html` uses `"site"`. **Any page that shows another header must give it a different `header_id`**, so ids never repeat and each menu button opens its own drawer.

### Slim header (`templates/includes/header_slim.html`)

Used by `base_fullscreen.html`. It is one row exactly `--header-slim-height` (56 px) high, with the logo, Shop all (from 640 px), Log in or My account, and Cart. It has no search, menu or drawer.

### Footer (`templates/includes/footer.html`, navy)

- The full logo, then the links:
  - **Shop:** the five categories at `/shop/<slug>/`.
  - **Company:** Home interior, About us, Careers and Contact us.
  - **Policies:** privacy, terms, refund and shipping.
- "Get in touch" shows the address, phone, email, WhatsApp and social links from `SiteSettings`. Anything blank is hidden, and the whole group is hidden if all of it is blank.
- Context: `footer_id` prefixes the footer's ids (default `"footer"`).

### WhatsApp button (`templates/includes/whatsapp_button.html`)

It floats at the bottom right and shows only when `SiteSettings.whatsapp_number` is filled in. Its outline is white with an ink edge, so it shows over white and over the navy footer.

### Logo files (`static/images/brand/`)

All of these are made from `qnc-logo.png` (2164 × 965), with no redrawing or recolouring, at about twice the size they are shown. Run `scripts/build_brand_assets.py` to rebuild them.

| File | What it is | Shown at |
|---|---|---|
| `qnc-logo-header.png` (360 × 131) | Crop (0, 0, 2164, 790), without the tagline | 40 px high on phones, 60 px on desktop |
| `qnc-logo-full.png` (440 × 196) | The whole logo | 200 px wide in the footer |
| `favicon-32.png`, `favicon-180.png`, `favicon-512.png` | Crop (738, 14, 1426, 690), centred on a 688 × 688 amber square | Browser tab, home screen |

The logo has its own navy background, so it must sit on `--color-navy` exactly.

## 7. Components

Each component is a partial in `templates/components/`. The comment at the top of each file lists its parameters. Use `{% include "components/<name>.html" with ... %}`. Do not copy the markup into pages.

### 7.1 Buttons (`button.html`)

```django
{% include "components/button.html" with label="Add to cart" %}
{% include "components/button.html" with label="Save for later" variant="secondary" type="button" %}
{% include "components/button.html" with label="View details" variant="text" href=product_url icon="arrow-right" %}
{% include "components/button.html" with label="Buy now" href=url block=True %}
{% include "components/button.html" with label="Add to cart" disabled=True %}
```

- `primary` has an amber background and navy text. Use at most one per view, for the main action.
- `secondary` is white with a navy border. On `.surface-navy` it becomes a white outline.
- `text` is an underlined link.
- `href` makes the button a link. Without it, the partial renders a `<button>` (`type` defaults to `submit`).
- A disabled link renders as plain text with `aria-disabled="true"`.
- Plain markup is fine where the partial cannot fit, such as extra attributes: `<button class="btn btn--primary">`, `<a class="text-link">`.

### 7.2 Form field (`field.html`)

```django
{% for field in form %}{% include "components/field.html" with field=field %}{% endfor %}
```

- It works for text inputs, `select`, `textarea` and checkboxes.
- It renders the label, help text and error. The widget is linked to the help text and error with `aria-describedby`, and gets `aria-invalid` when the field has an error.
- Optional fields say "(optional)" after the label. Required fields are not marked.
- Add `novalidate` to forms, so the server's error messages show instead of the browser's.
- If one page shows two forms with the same field names, give one of them a different `auto_id`.

### 7.3 Price block (`price.html`)

```django
{% include "components/price.html" with price=variant_price mrp=variant.mrp %}
{% include "components/price.html" with price=variant_price mrp=variant.mrp size="large" %}
```

- It shows the price. When the MRP is higher than the price, it also shows the MRP struck through and "Save ₹5,000".
- The price always comes from `catalog.pricing.get_price` (PRD section 3, rule 3). The partial only displays it.

### 7.4 Rupee filter (`{% load money %}`)

```django
{{ 124999|inr }}             → ₹1,24,999
{{ "1499.50"|inr }}          → ₹1,499.50  (paise only when not zero)
{{ 12500000|inr }}           → ₹1,25,00,000
{{ mrp|saving:price|inr }}   → the amount saved, or blank
```

- It accepts a Decimal, an int or a numeric string. A float raises `TypeError`, as in `core.tax`.
- Amounts are rounded half up to paise. A blank value gives blank.
- Always use it for money. Never format rupees by hand.

### 7.5 Product card (`product_card.html`)

```django
<ul class="card-grid">
  {% for p in products %}
    <li>{% include "components/product_card.html" with name=p.name url=p.url price=p.price mrp=p.mrp status="made_to_order" lead_days=21 image_url=p.image_url %}</li>
  {% endfor %}
</ul>
```

- A card shows the image (or a "Product photo" placeholder), the name, the price block and one status line:
  - "In stock";
  - "Out of stock";
  - "Made to order, ready in N days".
- Long names are cut to three lines on screen but read in full by screen readers.
- The whole card is clickable, through the name link.
- The grid has 2 columns on phones, 3 from 768 px and 4 from 1024 px.
- `heading=2` when the cards sit directly under the page's `h1`. Otherwise the name is an `h3`.

### 7.6 Frame and category panels (`category_panels.html`)

```django
{% include "components/category_panels.html" with panels=panels %}
```

- `panels` is a list of five items with `name`, `url` and an optional `image_url`. The first one is large.
- **Desktop:** the large panel takes two columns and two rows on the left, with four small panels beside it.
- **Phones:** two columns, with the large panel on top.
- `.frame` is the navy cabinet frame with amber lines between panels. Use it only here and for the main banner. A banner is `<div class="frame">` around the banner content.

### 7.7 Section heading (`section_heading.html`)

```django
{% include "components/section_heading.html" with title="Featured products" view_all_url=shop_url view_all_label="View all products" %}
```

- `level` can be 1, 2 (the default) or 3.
- `intro` adds a line under the heading.
- If one page has several "View all" links, make each label specific.

### 7.8 Breadcrumb, badge and image placeholder

```django
{% include "components/breadcrumb.html" with items=crumbs %}   {# [{"label", "url"}, ..., {"label"}] #}
{% include "components/badge.html" with text="20% off" tone="amber" %}
{% include "components/image_placeholder.html" with label="Room photo" shape="wide" %}
```

- **Breadcrumb:** the last item is the current page and has no URL.
- **Badge** tones: `neutral`, `navy`, `amber`, `success` and `error`. A badge is never a link.
- **Image placeholder:** a plain panel box until real photos arrive. Shapes: blank for 4:3, `square`, `wide` (16:9) or `fill`. Add `decorative=True` inside a link that already names the thing. Do not download or copy photos, text or code from other websites.

### 7.9 Pagination (`pagination.html`)

```django
{% include "components/pagination.html" with page_obj=page_obj %}
```

- It shows nothing when there is only one page.
- Links keep the other query parameters, such as filters and sort.
- Phones show Previous, "Page 7 of 20" and Next. Wider screens show the page numbers, with "…" for gaps.

### 7.10 Messages (`messages.html`)

In views, call `messages.success()`, `messages.error()` or `messages.info()`. `base.html` shows them above the page content, so pages do nothing else. Warnings use the information style.

- Errors use `role="alert"`; the others use `role="status"`.
- To show a custom list, pass `messages=...` to the partial.

### 7.11 Icons (`templates/includes/icon.html`)

```django
{% include "includes/icon.html" with name="cart" %}
```

- These are simple line icons drawn for this project: menu, search, close, cart, user, arrow-right, arrow-left, chat, phone, mail, cube, success, error and info.
- Do not copy icons or brand logos from other sites.

## 8. Content rules

- Do not invent reviews, ratings, customer numbers, warranties or awards.
- Placeholder pages use `pages/coming_soon.html` ("This page is being prepared."), with `noindex`, until each page is built.
- Store URLs never start with `/planner/` or `/api/planner/`. These belong to the planner.
- Shop category slugs can never be `search` or `p` (DATA_MODEL section 4).

## 9. For the 3D editor page (Akhil)

The planner's editor page extends `base_fullscreen.html`. It has the slim header, no footer, and the same blocks as `base.html`: `title`, `meta`, `extra_head`, `content` and `extra_scripts`.

**Colour variables.** These come from `static/css/tokens.css`, which is already loaded:

- `var(--color-navy)` #223A52
- `var(--color-amber)` #FFAF22
- `var(--color-ink)` #16283A
- `var(--color-muted)` #5B6875
- `var(--color-panel)` #EEF1F4
- `var(--color-line)` #D3DAE1
- `var(--color-white)`
- `var(--color-success)` #1E7A46
- `var(--color-error)` #B3261E

Amber is never text on white. Use it as a background with navy text, or as an accent on navy.

**Font.** `font-family: var(--font-sans)` (Archivo) is already set on `body`, so you inherit it. For headings, use `font-stretch: var(--heading-stretch)` and `font-weight: var(--heading-weight)`. For a canvas label drawn in JavaScript, use `getComputedStyle(document.body).fontFamily`.

**Header height.** `var(--header-slim-height)` is 3.5 rem (56 px). The slim header is exactly that high.

**Filling the remaining screen height.** On `body.fullscreen`, the body is a flex column exactly `100dvh` high (falling back to `100vh`). The header takes `--header-slim-height`. `<main>` takes the rest, with `min-height: 0` and `position: relative`. The page itself never scrolls. So:

```css
/* In your own CSS, loaded through {% block extra_head %} */
.planner-editor {
  height: 100%;        /* All of <main>: the screen minus the slim header */
  display: grid;
  grid-template-columns: 18rem 1fr;
}
.planner-editor canvas { width: 100%; height: 100%; display: block; }
```

If you need the height outside `main`, use `calc(100dvh - var(--header-slim-height))`.

Django messages show as an overlay at the top of `main`, so they never change its height. Keyboard focus uses `var(--focus-color)`: set `--focus-color: var(--color-amber)` on any navy toolbar.

## 10. Checks for every new page

- It works at 360 px with no sideways scrolling.
- All text pairs come from section 3, and every control is usable by keyboard with a visible outline.
- It reuses the components in section 7 instead of copying their markup.
- It has one `h1`, sentence case everywhere, and no invented claims.
- Every id is unique on the page, including in repeated partials.
- Run the tests and ruff before handing it over.
