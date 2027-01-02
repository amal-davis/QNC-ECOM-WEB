# Design rules and components

Every page built from S1 onwards follows this file. The approved design of 19 December 2026 set the look: full-width pictures, navy and amber blocks, large wide headings and plain white space. **The home page has its own look since 30 December 2026** (section 8): dark, calm and picture-led. Its rules are for that page only; every other page follows sections 1 to 7. To see every component in every state, run the dev server and open `/ui/`. That page exists only when `DEBUG` is True and returns 404 otherwise.

## 1. The idea

Real pictures carry the page. Navy and amber are used in large, flat blocks: the header, the footer, the 3D block, the offer panel. Everything else is white, with generous space between sections.

- Corners are square everywhere: no `border-radius`. **The one exception** is the round buttons of the two sliders: the home page's banner (section 8.0) and the reviews (section 8.4).
- No shadows, no gradients and no borders around cards. (The review cards in "What our customers say" are the one card with a border: a 1 px line round the light panel, section 8.4. The one-row header's 1 px line underneath is drawn with `box-shadow`, as in the design: it is a line, not a shadow. **The one place with gradients** is the home page: the shade under words on its pictures, and the darker edge on our own renders, section 8.2.)
- Pictures fill their box edge to edge and are cropped to fit (`object-fit: cover`). Names sit on a white tab at the bottom left of a picture, or under it on product cards.
- Motion follows section 13: one soft fade-up, one slow picture zoom and one hover zoom, the same on every page. Nothing moves for `prefers-reduced-motion`.
- Design for phones first, from 360 px, then the one layout breakpoint at **901 px** (`56.3125em`). Nothing may scroll sideways at 360 px.
- Use sentence case everywhere: headings, buttons, links and badges. Never use all-caps labels or `text-transform: uppercase`. The only capitals are in the logo image itself.

The cabinet frame and the line drawings from the first S1 design are no longer used.

## 2. Files

| File | What it holds |
|---|---|
| `static/css/tokens.css` | Font faces and every design variable: colours, type, spacing, sizes and motion |
| `static/css/base.css` | Reset, type, focus, layout, header, drawer, footer, WhatsApp button and the full-screen page |
| `static/css/components.css` | The shared components in section 7 |
| `static/css/preview.css` | Layout for `/ui/` only. Never load it on a real page |
| `static/css/motion.css`, `static/js/motion.js` | Every page: the site's motion (section 13) |
| `static/css/home-night.css`, `static/js/slider.js` | The home page only: its night look (section 8) and the banner slider (section 8.0). `/ui/` loads them too |
| `static/css/home.css`, `static/js/reviews.js` | "Visit our showroom" on Home interior, Contact and About (section 8.3), and the review slider (section 8.4) |
| `core/home_pictures.py`, `static/images/home/`, `scripts/home_pictures.py` | The home page's named picture slots, the pictures with their manifest, and the script that replaces them (section 8.2) |
| `static/css/product.css`, `static/js/product.js` | The product page only (section 8.6) |
| `static/css/policy.css`, `static/js/policy.js` | The policy pages, and "Complaints and customer care" on the Contact page (sections 8.13 and 8.15) |
| `core/policies.py` | The policy pages' sections and text, and the one place that decides whether each page opens, is linked, and whether checkout is open (section 8.15) |
| `static/css/checkout.css`, `static/js/checkout.js` | Checkout and payment, and the parts the order pages share with them (section 8.9) |
| `static/css/orders.css`, `static/js/orders.js` | Order confirmation, tracking and order history (sections 8.10, 8.11 and 8.17) |
| `core/planner_cta.py` | The one place that decides the 3D label, button and links (section 8.1), and the product page's "Plan this in your room" link |
| `templates/components/plan_scene.html`, `static/css/plan-scene.css`, `static/js/plan-scene.js`, `core/plan_scene.py` | The 3D band and its scene on the home page, Home interior, its room pages and About (section 8.1.1). Loaded only there |
| `static/js/site.js` | The fixed header (shrinking it after scrolling down), the menu drawer, the search row, and the cart count kept for the visit until the cart is built (section 8.6) |
| `static/fonts/archivo/` | Archivo woff2 files and `LICENSE.txt` (SIL Open Font License 1.1) |
| `static/images/brand/` | The original logo and the files made from it |
| `static/images/sample/` | Sample pictures from the approved design, with `CREDITS.txt`, until the client's photos arrive |
| `scripts/build_brand_assets.py` | Rebuilds the logo and favicon files from the original |
| `scripts/build_sample_images.py` | Rebuilds the smaller sample pictures used in `srcset` |
| `templates/components/` | One partial per component |
| `templates/includes/` | Header, slim header, footer, menu links, WhatsApp button and icons |

The CSS is plain CSS and the JavaScript is vanilla, with no framework, no build step and no CDN. A page's own styles go in `components.css` if other pages may reuse them, or in a new, clearly named file loaded through `{% block extra_head %}`.

## 3. Colours

Always use the variables. Never write a hex value outside `tokens.css`.

| Variable | Hex | Use |
|---|---|---|
| `--color-navy` | #223A52 | Header, footer, the 3D block, dark buttons, links |
| `--color-deep` | #1A2E42 | Dark button hover |
| `--color-mist` | #E4E8EA | The side face of the dimensions drawing on the product page |
| `--color-amber` | #FFAF22 | Primary buttons, the offer panel, accents on navy |
| `--color-amber-hover` | #FFC04D | Primary and search button hover |
| `--color-ink` | #16283A | Text |
| `--color-muted` | #5B6875 | Help text, MRP, stock lines, placeholders, input borders |
| `--color-panel` | #EEF1F4 | Behind pictures while they load, empty picture boxes, messages, disabled controls |
| `--color-line` | #D3DAE1 | Dividers on white only (decorative) |
| `--color-white` | #FFFFFF | The page background, picture name tabs |
| `--color-success` | #1E7A46 | "N% off" on cards, "Save ₹…", success messages |
| `--color-error` | #B3261E | Field errors and error messages |
| `--color-navy-link` | #DBE3EA | Footer links and contact details (on navy only) |
| `--color-navy-small` | #C3CED8 | Footer copyright and GSTIN line (on navy only) |
| `--color-navy-rule` | #3C5269 | Divider lines in the header and footer (decorative) |
| `--color-navy-line` | #48607A | Divider lines in the 3D block and on the navy checkout parts (decorative) |
| `--color-navy-soft` | #AAB8C6 | Checkout steps still to come (on navy only) |
| `--color-sample-panel`, `-text`, `-line` | #FFF4DC, #7A4B00, #F0C56B | "Sample" labels and the sample payment strip |
| `--color-note-panel`, `--color-note-icon` | #FFF8EA, #8A5600 | The made-to-order note at checkout; the "Pending payment" badge |
| `--color-error-panel` | #FBECEB | Behind a failed payment and a step that cannot go on |
| `--color-selected` | #F8FAFB | A selected delivery option or payment method |
| `--color-night`, `--color-night-raised` | #0B1520, #121F2D | The home page's ground; its cards, bands and empty picture boxes |
| `--color-night-soft` | #B9C4CE | Second text on night: lead lines, labels, MRP, stock lines |
| `--color-night-line`, `--color-night-edge` | #6F879E, #2A3D50 | The edge of a control on night; divider lines (decorative) |
| `--color-night-saving` | #7BC89A | "N% off" on night |
| `--color-card-line`, `--color-field-hover` | #B9C4CF, #A9B5C1 | The open step card's edge; a field's edge on hover (decorative) |

Rules:

- **Amber is never text or an icon on white.** Its contrast on white is about 1.8:1. Use amber as a background with navy text, as an accent (text, number or line) on navy, or as a decorative line under a link on white. Two approved uses on the light panel in the review cards (section 8.4): the large quote mark, which is decorative and hidden from screen readers, and the stars, filled amber inside a 1.5 px navy outline, so the navy outline carries the 3:1 contrast.
- The page background is white.
- `--color-line`, `--color-navy-rule` and `--color-navy-line` are too faint for anything that must be seen. Input borders use `--color-muted`.
- Muted text is never used on navy.

`core/tests/test_contrast.py` reads the colours from `tokens.css`. It checks every pair below against WCAG 2.2 AA: 4.5:1 for text, and 3:1 for focus outlines, input borders and button edges. It also checks that amber text appears only in CSS rules scoped to a navy surface (`.site-header`, `.site-footer`, `.surface-navy`, `.night`). To use a new pair, add it to that test first.

| Text pairs that pass (4.5:1 or more) |
|---|
| Ink, navy or muted on white; ink, navy or muted on panel |
| White, amber, navy-link or navy-small on navy; white or amber on deep |
| Navy on amber or amber-hover |
| Success or error on white; white on success or error |
| White or night-soft on night or night-raised; night-saving on night; night on amber or amber-hover |

## 4. Font

The font is Archivo, a variable font with weight 100–900 and width 62–125%. It comes from `@fontsource-variable/archivo` 5.3.1 and is self-hosted as woff2, with no Google Fonts link and no CDN.

- `archivo-latin-wdth-normal.woff2` holds the Latin text and is preloaded in `base.html`.
- `archivo-rupee-wdth-normal.woff2` (about 2 KB) holds only ₹ (U+20B9), cut from the Latin-ext file, because the Latin file has no rupee sign. It is loaded with `unicode-range: U+20B9`, so the browser fetches it only on pages that show a price. To make it again, run fonttools in a throwaway venv (not a project dependency): `pyftsubset archivo-latin-ext-wdth-normal.woff2 --unicodes=U+20B9 --flavor=woff2 --layout-features= --no-hinting`.

| Style | Settings |
|---|---|
| `h1`, `h2` | `font-stretch: 114%`, weight 640, line height 1.04, letter spacing −0.018em, balanced lines |
| `h1` | `--text-3xl`: 40 px on phones up to 76 px (5.2vw) |
| `h2` | `--text-2xl`: 30 px on phones up to 50 px (3.7vw) |
| Body | Normal width, weight 400, **17 px** (`--text-base`), line height 1.55 |
| Header, menu, footer links | 16 px (`--text-md`), weight 540–560 |
| Prices | Weight 660, 21 px on desktop and 19 px on phones |
| Small | `--text-sm` (15 px) for badges, stock lines and the MRP; `--text-xs` (14 px) for the footer copyright line, and on the product page the breadcrumb, "Inclusive of all taxes" and the option labels (section 8.6). Nothing is smaller than 14 px (section 12) |

**The home page** has lighter, wider headings: `font-stretch: 120%`, weight 250–280, letter spacing 0.03em, 28 to 64 px. Weights under 400 are for text of 24 px and more only. Their size follows the box they are in (`cqi`), so no word breaks. Its body text is the same as everywhere.

Use one `h1` per page, then `h2` for sections. Do not skip heading levels for size. Pick the level for the structure and change the size in CSS if needed.

## 5. Keyboard and focus

- Everything works with a keyboard, in a logical order.
- `:focus-visible` shows a 3 px outline, 3 px outside the element. Its colour comes from `--focus-color`, which each surface sets:
  - ink on white and panel (the default);
  - amber on navy (`.site-header`, `.site-footer`, `.surface-navy`);
  - navy on amber (`.surface-amber`, and the 3D link in the drawer).
- When you put content on a navy or amber background, add `surface-navy` or `surface-amber` to the container, so the outline and buttons adapt.
- Never remove an outline without giving the element a visible replacement. The product card (outline round the card) and the search box (amber outline round the white box) do this deliberately.
- Every page starts with the skip link, "Skip to main content".
- Buttons are 52 px high. Icon buttons and the header links are at least 44 × 44 px (`--tap-size`). The search box's button and footer links are 44 px too; only the menu's chevrons, from 1100 px, are narrower (24 px), and the one-row header's icons there are 38 px wide to tap.
- Icons are decorative (`aria-hidden`). Each one has visible text or visually hidden text next to it.
- Use `.visually-hidden` for text that only screen readers need.

## 6. Header, footer and page layout

### Page layout

- `.container` centres content at most 1440 px wide (`--page-max-width`, side padding included), with side padding of 16–64 px (`--page-gutter`).
- `.section` adds the space above each page section: 64–112 px (`--section-gap`). `.page` is the plain page wrapper for simple pages.
- Put a page's content inside `{% block content %}`. Messages are shown above it automatically (section 7.10).

### Header (`templates/includes/header.html`, navy)

- **Fixed on every page.** `base.html` includes the header with `fixed=True`: it stays at the top of the screen, and an empty `.site-header-space` before it keeps the full header's height, so the page never moves when the header changes size. `static/js/site.js` measures the full header with `ResizeObserver` (and again once the web fonts are ready, and when it grows back from the one-row size) and sets `--header-space` on `<html>`; the CSS values (68 px on phones, 147 px on desktop, 92 px from 901 to 1099 px) are the fallback until then. Nothing may be placed in the page flow before the header: it is fixed, so anything above `.site-header-space` would show as a gap under it. Without JavaScript it is an ordinary header at the top of the page.
- **It shrinks after scrolling down** (`site.js`): past 150 px it becomes one row; within 50 px of the top it returns to full size. The two points stop it flickering. On phones only a thin line appears under it; the phone header is 68 px either way.
- **Desktop, one row, 64 px** (`--header-small-height`, class `is-small`), with the design's values: logo (120 px wide, its width easing over 0.25 s), the menu, "Plan your space in 3D" (pushed to the right beside the icons with `margin-left: auto`, as in the design), the search button, the account icon and Cart (icons only, 16 px apart, each tapped up to half way to the next, and at least 44 px wide up to 1099 px; the words are hidden but read by screen readers). From 1100 px the six menu links and the 3D link sit in the row with **short names** (Steel, Wooden, Sofas, Kids, Accessories, Interiors, "Plan in 3D"; the rest of each full name is in a visually hidden span, so screen readers hear the full name, and no `title` attribute is used), `clamp(8px, 1vw, 30px)` apart, never wrapping, and open the mega menu: 15 px below 1240 px, 16 px from 1240 px. With larger text, from 1100 to 1535 px, the logo, icons and arrows stay at their normal size, so the row has room for the cart count; the layout check measures the header with a full cart on every page. From 901 to 1099 px they do not fit, so the menu button opens them in the drawer instead. The icons take only their own 22 px width in this row, as in the design (the account button is 44 px wide and reaches into the space on each side); each stays 44 px high with 16 px between them, which passes WCAG 2.2's 24 px target rule. The search button opens the search box as a full-width row under the header. If someone is typing in the search box when the header shrinks, the box stays open.
- **Page jumps** (`/#design-3d`, the skip link, any `#id`) stop below the header: `scroll-padding-top` is `--header-fixed-height` (64 px on desktop, 68 px on phones).
- **Desktop (901 px and up), full size, row 1, 92 px high:** logo (176 px wide), a white search box up to 640 px wide with an amber search button, then the account icon (no words) and "Cart" with its icon at the right. From 901 to 1099 px (with JavaScript) this is the whole header: the menu button sits before the logo and opens the drawer, and `--header-space` is 92 px.
- **Desktop from 1100 px, row 2, 54 px high**, under a thin line: Steel furniture, Wooden furniture, Sofas, Kids, Accessories and Home interior, `clamp(14px, 1.5vw, 40px)` apart, and "Plan your space in 3D" in amber text at the right. Each link with a panel is followed by its chevron button. Hover, the current page and the open panel's link get a 3 px amber line underneath. Without JavaScript the row shows at every width, without chevrons or panels.
- **Phones (below 901 px), 68 px high:** menu button, logo (118 px wide), then the search button, the account icon and the cart, at the right, each 44 px. At 320 px with larger text the logo gives way, and the cart count sits on the corner of the cart icon. The search button opens a search row under the header. The menu button opens the drawer.
- **The drawer** is a modal `<dialog>` (up to 1099 px; its contents are in "Drawer" below). It traps focus while open, closes with Escape, its close button or a click outside, and returns focus to the menu button. The page behind it does not scroll (`html.has-drawer`).
- **Without JavaScript,** the menu links show in the header and the search box is always visible.
- **The 3D link** always shows, in the menu row and the drawer. Where it goes comes from `planner_cta` (section 8.1): `/planner/` when `PLANNER_ENABLED` is True, otherwise the home page's section, `/#design-3d`, from any page. In the drawer, a link to a part of the current page closes the drawer first and then moves the page and focus there (`site.js`). `/planner/` is a plain path, because planner URLs cannot be reversed while the planner is off.
- The cart count shows only when it is above 0. Screen readers always hear it ("Cart, 0 items").
- The current page's menu link gets `aria-current="page"`.
- Context: `cart_count` sets the count (0 until the cart is built in S3). `header_id` prefixes every id in the header. `base.html` uses `"site"`. **Any page that shows another header must give it a different `header_id`**, so ids never repeat and each menu button opens its own drawer.

### Mega menu (`templates/includes/nav_links.html`, `mega_panel.html`; from 1100 px)

- **Data:** `core/nav_sample.py`, or the Category rows with `CATALOGUE_SOURCE=database` (`menu_group` and `menu_order`, DATA_MODEL.md section 4). `get_menu()` gives each top link its full and short names, its link, and for a panel its groups, feature picture and "Shop all …" link. Templates get it as `main_menu`. **Offers is not in the menu or the drawer** until its page is built (S2); then it comes back as a plain link, without a panel.
- **Links:** sub-categories go to `/shop/<category>/<sub-category>/`, rooms to `/home-interior/<room>/` (kitchen, bedroom, dining, living-room; section 8.12); other slugs are 404. "Plan your space in 3D" in the Home interior panel follows the planner rule (`planner_cta.nav_url`); "Book a consultation" goes to the enquiry form, `/home-interior/#enquiry`.
- **Panel:** white, the full page width, hanging from the header's bottom edge (also under the one-row header), with a thin `--color-line` line at the top and a soft shadow under it (the one shadow in the design, to lift the panel off the page). Inside, at the 1440 px content width: the group columns at the left (each with a bold heading, if it has one, and links 44 px high), and the feature picture (4:3, a quarter of the width) with its "Shop all …" link and arrow at the right (only the link while there is no picture). Link hovers get an amber underline (decorative, on white).
- **Opening:** hover a top link for 120 ms, or press its chevron (24 × 44 px, `aria-expanded`, `aria-controls`). It closes 250 ms after the pointer leaves the link and panel, so a diagonal move into the panel keeps it open. Moving to another top link switches panels at once. The panel fades in and slides down 8 px over 0.2 s (no motion with reduced motion). A light navy shade covers the page; clicking it closes the panel. Only one panel is open at a time.
- **Keyboard:** Tab reaches each top link and then its chevron; Enter on the chevron opens the panel and Tab moves through its links in order. Escape closes it and returns focus to the chevron; tabbing out of the panel closes it. Focusing a top link alone does not open its panel, so tabbing along the row does not flash panels open.
- **Touch** (from 1100 px): the first tap on a top link opens its panel, the second follows the link.
- Pictures in closed panels are lazy and hidden, so they load only when a panel opens.

### Account menu (`templates/includes/account_menu.html`; every width)

- **The icon** is a button, 44 × 44 px or more, with no words: `aria-label="Account"`, or "Account, signed in as Asha" with a small amber dot on the icon. The same menu is in the slim header.
- **Signed out:** "Sign in" and "Create an account" (the log in pop-up, section 8.8; the full pages with `next` set to this page without JavaScript or on the editor page) and "Track an order".
- **Signed in:** "Hi, Asha" (not a link), "Order history" (section 8.17), "Track an order" and "Log out", a POST form that looks like the other items and goes to the home page with "You've signed out." The name is the first word of `first_name`, which holds the whole name; a very long one ends in "…".
- **Look and motion:** the mega menu's own: white, a thin line at the top, the same shadow, the shade over the page, and the same 0.2 s fade and 8 px slide (none with reduced motion). From 901 px it is a 240 to 320 px panel under the icon; on phones it is the full width of the screen under the header, with rows 48 px high.
- **Opening:** hover (not touch, from 901 px: 120 ms to open, 250 ms to close, and the space between icon and panel counts as the menu), click or tap. A click while it is open from hovering keeps it open. Enter, Space or Down opens it on the first item; the arrow keys, Home and End move; Escape closes it and returns focus to the icon; Tab closes it and moves on. A click outside closes it. On phones it adds a history entry, so the Back button closes it.
- **One header menu at a time:** it and the mega menu panels share `openPanel` and `closeMenu` in `site.js`.
- **Never cached for someone else:** `core.middleware.PersonalPagesMiddleware` sends `Vary: Cookie` with every HTML page, and `Cache-Control: private, no-store` with a signed-in visitor's.
- The GitHub Pages preview always shows the signed-out menu, with "Sign in" and "Create an account" greyed out.

### Drawer (`templates/includes/drawer_body.html`; up to 1099 px)

- **Tiles:** three in one row, or two without an address (`grid-auto-columns: minmax(0, 1fr)`, 8 px apart), all the same size: a 22 px icon centred at the top and a short label under it, 6 px apart, padding 12 px 2 px, at least 72 px high, on the panel colour with square corners. Labels stay on one line (14 px, weight 560, line height 1.2, `white-space: nowrap`). Screen readers hear the full name, which contains the visible word:
  - **3D plan** ("Plan in 3D", `aria-label`; the planner rule);
  - **Showroom** ("Visit Showroom"; to `/contact/#visit`, the Contact page's showroom section; hidden when SiteSettings has no address, because the section is hidden then);
  - **Sign in** (the log in pop-up) when signed out, or **Orders** (section 8.17) when signed in, as in the account menu.
- **Fit:** measured with Archivo at 14 px, "Showroom" is 70 px wide. The drawer is `min(24rem, 88vw)`, and a third of it holds the label from a 320 px screen, so the tiles are one row at every width.
- **Menu:** the top links as an accordion. Tapping a category opens it below, with "Shop all …" first, then each group heading and its links in one column. One category open at a time; rows at least 48 px high; the chevron turns when open.
- **Bottom:** Cart, then the phone (`tel:`) and "Chat on WhatsApp" from SiteSettings, each hidden when blank.
- Nothing scrolls sideways at 360 px: long names wrap.

### Slim header (`templates/includes/header_slim.html`)

Used by `base_fullscreen.html`. It is one row exactly `--header-slim-height` (56 px) high, with the logo, Shop all (from 640 px), the account icon with its menu, and Cart. It has no search, mega menu or drawer.

### Footer (`templates/includes/footer.html`, navy)

On every page built on `base.html`; the 3D editor's page (`base_fullscreen.html`) has none. Rebuilt 21 December 2026.

- **From 901 px, four columns** (1.5 : 1 : 1 : 1.5):
  - the full logo (230 px wide), the line "Furniture and home interiors, Kerala", and the social icons;
  - **Shop:** Steel furniture, Wooden furniture, Sofas, Kids and Accessories (at `/shop/<slug>/`). Offers comes back with its page (S2);
  - **Company:** About, Home interior, Plan your space in 3D (`planner_cta.nav_url`, the header's rule: `/#design-3d` while the planner is off), Careers and Contact;
  - **Contact us:** the address (`address_lines`, the same helper as "Visit our showroom"), phone (`tel:`, `phone_url`), email (`mailto:`), WhatsApp (`wa.me`, showing the number) and opening hours, each with an 18 px amber icon (pin, phone, mail, chat, clock).
- **Bottom bar**, under a thin `--color-navy-rule` line, at every width (14 px, `--color-navy-small`): first a row of links, Privacy, Terms, Refunds, Shipping, Warranty, Grievance officer (`/contact/#grievance`) and Dark patterns certificate, which wraps when it needs to; then "© year business name", "Legal name: …", "Head office: …" and "GSTIN: …". The links come from `policies.footer` (section 8.15), so a page that is not published has no link.
- **Up to 900 px:** the logo, line and social icons; Contact us, full width; Shop and Company side by side; then the bottom bar.
- **Blank details:** each contact line, the legal name, the head office and the GSTIN is hidden when blank. With no contact details at all, the Contact us column goes and the other three widen (1.6 : 1 : 1).
- **Social icons:** Facebook, Instagram, YouTube and WhatsApp, in that order (`SiteSettings.social_links`), 44 px circles, 14 px apart and 24 px under the short line, with a 1.5 px white outline and a white icon; hover and keyboard focus fill them amber with a navy icon. Filled in, each opens in a new tab (`rel="noopener"`), labelled for screen readers "QNC Interior on Instagram (opens in a new tab)". **They always show:** a blank one is a plain icon that is not a link and gets no hover ("Instagram (link coming soon)" for screen readers). The shapes are the official ones from Simple Icons (CC0), inline in `icon.html`, one colour, never loaded from another site.
- **Tap areas:** every footer link and icon is at least 44 px tall. Long email addresses wrap, so nothing scrolls sideways at 360 px.
- Headings are white, links are `--color-navy-link` and turn white with an underline on hover.
- Context: `footer_id` prefixes the footer's ids (default `"footer"`).

### WhatsApp button (`templates/includes/whatsapp_button.html`)

It floats at the bottom right and shows only when `SiteSettings.whatsapp_number` is filled in. Its outline is white with an ink edge, so it shows over white and over the navy footer.

### Logo files (`static/images/brand/`)

All of these are made from `qnc-logo.png` (2164 × 965), with no redrawing or recolouring, at about twice the size they are shown. Run `scripts/build_brand_assets.py` to rebuild them.

| File | What it is | Shown at |
|---|---|---|
| `qnc-logo-header.png` (360 × 131) | Crop (0, 0, 2164, 790), without the tagline | 118 px wide on phones, 176 px on desktop |
| `qnc-logo-full.png` (440 × 196) | The whole logo | 230 px wide in the footer |
| `favicon-32.png`, `favicon-180.png`, `favicon-512.png` | Crop (738, 14, 1426, 690), centred on a 688 × 688 amber square | Browser tab, home screen |

The logo has its own navy background, so it must sit on `--color-navy` exactly.

## 7. Components

Each component is a partial in `templates/components/`. The comment at the top of each file lists its parameters. Use `{% include "components/<name>.html" with ... %}`. Do not copy the markup into pages.

### 7.1 Buttons (`button.html`)

```django
{% include "components/button.html" with label="Start designing" href=url %}
{% include "components/button.html" with label="See the offer" href=url variant="dark" %}
{% include "components/button.html" with label="Contact us" href=url variant="secondary" %}
{% include "components/button.html" with label="View details" variant="text" href=product_url icon="arrow-right" %}
{% include "components/button.html" with label="Buy now" href=url block=True %}
{% include "components/button.html" with label="Add to cart" disabled=True %}
```

- All buttons are 52 px high with 26 px side padding, weight 620, square corners.
- `primary`: amber with navy text. Use at most one per view, for the main action.
- `dark`: navy with white text. For the main action on amber, or next to a primary button.
- `secondary`: a thin outline in the text colour, so it works on white, navy (`.surface-navy`) and amber (`.surface-amber`).
- `text` is an underlined link.
- `href` makes the button a link. Without it, the partial renders a `<button>` (`type` defaults to `submit`).
- A disabled link renders as plain text with `aria-disabled="true"`.
- Plain markup is fine where the partial cannot fit, such as extra attributes: `<a class="btn btn--dark" rel="noopener">`.

### 7.2 Form field (`field.html`)

```django
{% for field in form %}{% include "components/field.html" with field=field %}{% endfor %}
```

- It works for text inputs, `select`, `textarea` and checkboxes. Inputs are 48 px high.
- It renders the label, help text and error. The widget is linked to the help text and error with `aria-describedby`, and gets `aria-invalid` when the field has an error.
- Optional fields say "(optional)" after the label. Required fields are not marked.
- Add `novalidate` to forms, so the server's error messages show instead of the browser's.
- If one page shows two forms with the same field names, give one of them a different `auto_id`.

### 7.3 Price block (`price.html`)

```django
{% include "components/price.html" with price=variant_price mrp=variant.mrp %}
{% include "components/price.html" with price=variant_price mrp=variant.mrp size="large" %}
```

- The price, then the MRP struck through in muted text on the same line when it is higher.
- "20% off" follows on the same line in `--color-success` (the percent rounded down, shown from 1%), on cards and, larger, on the product page (`size="large"`). There is no "Save ₹…" line.
- The price always comes from `catalog.pricing.get_price` (PRD section 3, rule 3). The partial only displays it.
- **No prior price on production.** While `SHOW_SAMPLE_CONTENT` is False there is no struck price, "% off" or Discount filter anywhere, until QNC's lawyer confirms the prior-price rule (E-Commerce Rules, rule 4(13)) and S2 records real prior prices (DATA_MODEL.md, "Prior price and price history"). `core.templatetags.money.prior_price_shown` is the only switch: with it off, the `saving` and `percent_off` filters give nothing. `launch_check` lists it.

### 7.4 Rupee filters (`{% load money %}`)

```django
{{ 124999|inr }}                → ₹1,24,999
{{ "1499.50"|inr }}             → ₹1,499.50  (paise only when not zero)
{{ 12500000|inr }}              → ₹1,25,00,000
{{ mrp|saving:price|inr }}      → the amount saved, or blank
{{ mrp|percent_off:price }}     → 15 for 39,999 → 33,999 (rounded down), or blank under 1%
```

- They accept a Decimal, an int or a numeric string. A float raises `TypeError`, as in `core.tax`.
- Amounts are rounded half up to paise. A blank value gives blank.
- `percent_off` always rounds down, so a badge never overstates the discount.
- Always use them for money. Never format rupees by hand.

### 7.5 Product card (`product_card.html`)

```django
<ul class="card-grid">
  {% for p in products %}
    <li>{% include "components/product_card.html" with name=p.name url=p.url price=p.price mrp=p.mrp status=p.status lead_days=p.lead_days image=p.image %}</li>
  {% endfor %}
</ul>
```

- No border or box: a square picture on the panel colour, then the name (17 px, weight 500), the price block and one status line (15 px, muted).
- With a saving of 1% or more, the MRP struck through in muted text and "20% off" in `--color-success` follow the price on one line (section 7.3). No badge on the picture and no "Save ₹…" line on cards. Without an MRP the card shows the price alone.
- The status line: "Out of stock", "Made to order" (with ", 21 days" only when the variant's `lead_time_days` is filled in, PRD CAT-08), or "In stock". "In stock" is left out when "N% off" is shown, so a card never has two grey lines. Out of stock and made to order always show.
- Long names are cut to three lines on screen but read in full by screen readers.
- The whole card is clickable, through the name link. The picture zooms on hover (section 13).
- `.card-grid` has 2 columns on phones and 4 from 901 px.
- **Shop listing additions** (all optional; the home page passes none of them): `detail`, a muted 15 px line under the name such as "Fabric · 3 seater"; `tag`, a small navy-outlined tag under the price, only "Made to order" (no day count, which would be a delivery promise); `image2`, a second picture in the same box, shown over the first when a mouse is over the card from 1100 px (`@media (hover: hover)`), so nothing moves.
- `heading=2` when the cards sit directly under the page's `h1`. Otherwise the name is an `h3`.
- **Card with an icon button** (`add_sku` or `choose_url`, with `components/card_action.html`; only in the two slider rows, "You may also like" and "Picked for your cart"; home and shop cards have none). The shop's source (`Shop.related`, `Shop.picks`) decides which: a product with one variant gets Add, one with options gets Choose options, and one whose default variant cannot be bought is left out of the row.
  - The name and detail line sit in a grid beside a 44 px circle at the right, level with the top of the name, so text wraps beside it and never runs under it; the price and the rest run under both, the price on one line. In the rows on phones the name is cut to two lines (screen readers hear it all).
  - **Add**: a navy circle with a white cart-plus icon (20 px, 1.75 px stroke), `aria-label="Add <name> to cart"`, in a POST form to `/cart/add/` (variant, quantity 1), so it works without JavaScript. Hover: `--color-deep`.
  - **Choose options**: a white circle with a 1.5 px navy border and an arrow, a link to the product page, `aria-label="Choose options for <name>"`.
  - A small ink tooltip, "Add to cart" or "Choose options", above the circle on mouse hover or keyboard focus, lined up with its right edge (hidden from screen readers: the label says it). The usual focus ring. The circle sits above the card's whole-card link, so a click on it never opens the product.

### 7.6 Picture tiles and category panels (`category_panels.html`)

```django
{% include "components/category_panels.html" with panels=panels %}
<a class="tile" href="{{ url }}"><span class="zoom">{% include "components/image.html" with image=room.image sizes="..." decorative=True %}</span><span class="tile__tag">Kitchen</span></a>
```

- A **tile** is a picture link with its name on a white tab at the bottom left (21 px, weight 620, width 108%). On hover the picture zooms (section 13) and the name gets a thick amber underline.
- **Category panels** are five tiles. `panels` is a list of `name`, `url` and `image`. The first is the large one.
  - **Desktop:** the first is tall on the left (1.22 : 1 : 1 columns), with two columns of two beside it, 10 px apart.
  - **Phones:** the first full width on top, then two columns, 8 px apart.
  - **Small phones, below 400 px:** the labels stay on one line (`white-space: nowrap`, never cut or shortened; below 340 px they may wrap), weight 600, line height 1.2, padding 6 px 10 px: `clamp(14px, 3.9vw, 16px)`, and `clamp(16px, 4.5vw, 18px)` on the large first tile. Below 340 px the small tiles' labels keep 14 px with 8 px at the sides, so "Wooden furniture" (the longest name, measured with Archivo) still fits a 140 px tile; with large text it wraps. The tab stays under a quarter of the picture's height (24% at 320 px), and the hover underline sits 3 px under the text. From 400 px up nothing changes.
- The picture inside a tile is decorative (`alt=""`), because the tab names the link.

**Link tiles** (`link_tiles.html`): the same names as links in plain boxes on `--color-panel`, with an arrow, as many in a row as fit (at least 224 px each). The home page uses them for the ranges and the rooms while there are no pictures.

### 7.7 Section heading (`section_heading.html`)

```django
{% include "components/section_heading.html" with title="Featured furniture" view_all_url=shop_url view_all_label="View all" view_all_hidden=" furniture" %}
```

- The heading on the left and a short link on the right ("Shop all", "View all"), in ink with a 2 px amber line under it.
- `level` can be 1, 2 (the default) or 3. `intro` adds a line under the heading.
- If one page has several links with the same label, add `view_all_hidden` so screen readers can tell them apart.

### 7.8 Breadcrumb and badge

```django
{% include "components/breadcrumb.html" with items=crumbs %}   {# [{"label", "url"}, ..., {"label"}] #}
{% include "components/badge.html" with text="20% off" tone="amber" %}
```

- **Breadcrumb:** the last item is the current page and has no URL.
- **Badge** tones: `neutral`, `navy`, `amber`, `success`, `error` and `note` (pale amber with a line). 15 px, weight 640. `icon` adds a line icon before the text: an order's status always has one (section 8.17). A badge is never a link.

### 7.9 Pagination (`pagination.html`)

```django
{% include "components/pagination.html" with page_obj=page_obj %}
```

- It shows nothing when there is only one page.
- Links keep the other query parameters, such as filters and sort.
- Phones (below 640 px) show Previous, "Page 7 of 20" and Next, with no number list. Wider screens show Previous, the page numbers and Next.
- With many pages: the first, the last and one each side of the current page, with "…" between (1 … 4 5 6 … 9). "…" never stands for a single page: page 4 of 9 shows 1 2 3 4 5 … 9.
- Page numbers are 44 px squares with a 1 px line border and square corners; the current page is navy with white text and `aria-current="page"`. Previous and Next are 44 px high, and at the ends they show disabled (`aria-disabled="true"`, muted, no link). The links carry `rel="prev"` and `rel="next"`.

### 7.10 Messages (`messages.html`)

In views, call `messages.success()`, `messages.error()` or `messages.info()`. `base.html` shows them above the page content, so pages do nothing else. Warnings use the information style.

- Errors use `role="alert"`; the others use `role="status"`.
- To show a custom list, pass `messages=...` to the partial.

### 7.11 Icons (`templates/includes/icon.html`)

```django
{% include "includes/icon.html" with name="cart" %}
```

- Simple line icons drawn for this project, 1.8 stroke with square ends: menu, search, close, cart (a bag), user, chevron-left, chevron-right, arrow-right, arrow-left, chat, phone, mail, pin, clock, success, error and info. Pin and clock come from the approved showroom section design.
- Also chevron-down, tag (offers) and cube (3D), drawn for the menu.
- cart-plus (the round Add button on rail cards, section 7.5), and eye and eye-off (the password boxes' Show / Hide button, section 8.8).
- For checkout and orders (sections 8.9 to 8.11), from the approved checkout design: check, plus, truck, lock, invoice, copy, not-found, upi, card, netbanking and wallet.
- box, and one for each product type (type-sofas, type-steel, type-wooden, type-kids, type-accessories), drawn for the order history (section 8.17).
- Brand shapes, filled in one colour: facebook, instagram, youtube and whatsapp, from Simple Icons 13.21.0 (CC0 1.0). Use them only to link to the business's own pages.
- Do not copy icons or brand logos from other sites.

### 7.12 Image (`image.html`)

```django
{% include "components/image.html" with image=p.image sizes="(max-width: 56.25em) 50vw, 23vw" decorative=True %}
{% include "components/image.html" with image=slide.image sizes="100vw" priority=True %}
```

- Every picture on the site goes through this partial. `image` is a dict: `url`, `srcset`, `width`, `height`, `alt`, and optionally `phone` (another such dict, for a different crop on phones, shown through `<picture>`).
- **Every picture has `width` and `height`**, so the page never jumps while loading, and a `srcset` of smaller files with a `sizes` that matches the layout, so phones never download the large files.
- `priority=True` only for the first large picture on a page (`fetchpriority="high"`). Every other picture loads lazily.
- The picture fills its box and is cropped to fit. The box (its parent) sets the shape.
- `decorative=True` inside a link or card whose text already names the thing. Otherwise the alt text describes the picture.
- Without `image`, a panel-coloured box shows the `label`, such as "Product photo".
- **Sample pictures** live in `static/images/sample/`, with `CREDITS.txt`, until the client sends real photos. Their paths come only from the page's sample-content file (`core/home_sample.py`, `picture()`). After adding or changing one, run `scripts/build_sample_images.py` to make the smaller files, and add its size to `PICTURES`.
- Do not download or copy photos, text or code from other websites.

## 8. The home page (`templates/core/home.html`, `static/css/home-night.css`)

The premium redesign, approved 30 December 2026: a near-black navy ground, large pictures, light wide headings, thin amber lines and few words. It replaced the first banner slider (now a dark one, section 8.0), the category panels and the offer block; the held 3D section came back in the night colours (section 8.1.1). The header and footer are the same as on every page, and no other page changed: the home page has its own versions of the shared sections.

In order, each section disappearing when its data is empty:

0. **Banner slider** (section 8.0). Hidden when no slide has a picture to show. The page's `h1`, "Furniture and home interiors", is a small line that stands still over the top of the slides, or above the two paths when there is no slider.
1. **Choose your path.** Straight under the slider, two panels, "Home interiors" to `/home-interior/` and "Shop furniture" to `/shop/`. The whole panel is the button's tap area. From 700 px they stand side by side and nearly fill the screen under the header (448 to 832 px high); below that they are stacked, each about two thirds of the screen high, so the second shows under the first. With a mouse the panel being pointed at, or with keyboard focus, widens from 50% to 55%: only the edge between the pictures moves, never the layout (section 13).
2. **Interiors, room by room.** Four tall tiles (2:3) to the room pages, two by two on phones. Then "Book a consultation", to the enquiry form at `/home-interior/#enquiry`. **It is the page's one solid amber button;** all the others are amber outlines that fill on hover (`.btn--night`).
3. **Plan your space in 3D** (`templates/components/plan_scene.html`, id `design-3d`). The scroll-driven scene (section 8.1.1), or the plain band with the words, steps and button when its pictures may not show. It always shows, with the planner on or off (section 8.1).
4. **Shop by range.** Five tall tiles in the menu's order; on phones two by two with Accessories wide below. Above them the current offer in one line, only while there is one. Then "Featured furniture": four product cards (7.5) in night colours (with the real products: the first four in "Featured" order that can be bought). No filter or tint on a product photo.
5. **What our customers say** (section 8.4), in night colours. Hidden when there are no reviews to show.
6. **Visit our showroom** (`templates/home/showroom_band.html`): a full-width picture with the details at the lower left; on phones the picture is on top. The same SiteSettings data and rules as section 8.3. Hidden with no address.
7. **Not sure what fits?** One line with WhatsApp (only when the number is filled in) and "Contact us". It always shows.

**Without photos** (production until QNC's are in): the slider is left out, and the paths, tiles and bands are plain night or navy blocks with their words and a thin amber line, only as tall as they need to be. Never an empty box.

### 8.0 The banner slider (`templates/home/banner.html`, `static/js/slider.js`)

- **Slides** are in `core/home_sample.py` (`SLIDES`) until S2: heading, one line, button, link and picture slot. The tagline "Quality Never Compromise" is a small line over the first slide's heading. Headings are `h2`, in the night type.
- **The picture fills the slide at every width,** with the words over it on the night shade. All slides share one place, as high as the highest, so nothing below moves.
  - **Up to 599 px:** tall slides, `clamp(600px, 100svh − the header, 780px)`, with a tall picture anchored at its bottom. At the top, on a shade that fades downwards: the `h1` line, the tagline, the heading, one line and the button. The controls stand over the bottom of the picture, on a shade of their own.
  - **600 to 900 px:** 560 px high, the wide picture, the words at the top left (at most 25.5rem wide) on a shade from the left, and the controls across the bottom.
  - **From 901 px:** 78% of the screen high (520 to 820 px), the words at the lower left, and the controls under them on the same shade.
- **Playing.** 6.5 seconds a slide, then a soft cross-fade (0.9 s). The current picture zooms slowly to 106%. **The current slide's line is the clock:** it fills in amber, and when it is full the next slide opens. It waits while the mouse is over the slider, during keyboard focus, during a drag, in a hidden tab and off screen. The pause button stops the clock and the zoom; it then says "Play slides".
- **By hand:** the lines (each a button), previous and next, Left and Right arrow keys while the focus is in the slider, and dragging.
- **Dragging,** with the mouse (grab and grabbing cursor), a finger or a pen, by pointer events. It starts after 8 px, only when the movement is mainly sideways; `touch-action: pan-y` leaves up and down to the page. The slide follows the pointer with the next or previous one beside it. Letting go after 15% of the width, or a quick flick, snaps that slide into place; otherwise the slide springs back. The clock waits during the drag and starts again after it. The click that ends a drag never opens a link; pictures and links cannot be dragged away and no text is selected.
- **Screen readers:** a region named "Featured"; each slide is "Slide 1 of 3"; a change is announced only when the visitor makes it. Hidden slides are `inert` and not drawn. If the focus was on the old slide's button, it moves to the new slide's.
- **Reduced motion:** nothing plays, fades or zooms, so there is no pause button; the other controls work, and a drag jumps into place when let go. **Without JavaScript:** the first slide shows, and the others are listed under it as words with their links.
- **Pictures:** slots `slide-1`, `slide-2` and `slide-3` (section 8.2). The phone picture (9:16, at least 1080 × 1920) is used up to 599 px and needs a calm top area for the words. Only the first loads with the page. The others wait in a `<template>` until the page has loaded.
- **Only slides with a picture to show are used.** On production that means QNC's own photos: with one, it is a plain banner with no controls; with none, there is no slider and the page starts with the two paths.

### 8.1 The planner on and off (`core/planner_cta.py`)

One function, `planner_cta()`, decides the 3D label, button and links from `PLANNER_ENABLED` only. Templates get it as `planner_cta` from the site context processor, and never check `PLANNER_ENABLED` for this themselves.

| | Planner off (`PLANNER_ENABLED` False) | Planner on |
|---|---|---|
| Label above the section heading | "Opening soon" | None |
| Section button | "Plan your room with us", to `/contact/` | "Start designing", to `/planner/` |
| Line under the button | "Until the planner opens, send us your room size and we will plan it with you." | None |
| Header and phone menu link | `/#design-3d` | `/planner/` |

With the planner off, no page links to `/planner/`, and `/planner/` and `/api/planner/` return 404. `/ui/` shows both states.

### 8.1.1 The shared 3D scene (`templates/components/plan_scene.html`, `core/plan_scene.py`)

One section, "Plan your space in 3D", on the home page, Home interior, its four room pages and About. A page has one at most. It has its own stylesheet and script, `plan-scene.css` and `plan-scene.js`, loaded only where it is used; the script comes after the page's own (`home.js` or `interiors.js`), and only when there is a scene.

| Parameter | Home page | Home interior, About | A room page |
|---|---|---|---|
| `title`, `text` | "Plan your space in 3D" (the defaults) | "Plan your room in 3D before you visit" | "Plan your room in 3D"; with its own pictures, "Plan your kitchen in 3D" and what goes in that room |
| `scene`: `plan_scene(room)` | `"any"` | `"any"` | `"kitchen"`, `"bedroom"`, `"dining"` or `"living"` |
| `theme` | `night` | `navy` | `navy` |
| `cta`: `planner_cta(room, enquiry_url)`, planner on | `/planner/` | `/planner/`, "Start designing" | `/planner/?room=kitchen`, "Start a kitchen plan" |
| Planner off | Contact | the enquiry form (`#enquiry`; About: `/home-interior/#enquiry`) | `#enquiry` |
| `room_links` | None | The four rooms, with the planner on | None |
| `section_id` | `design-3d` | `plan` | `plan` |

**Themes.** Night: the home page's colours, thin wide headings and outline button. Navy: the band and headings of the interiors pages, the estimate on `--color-deep`, and the solid amber button.

**Sets of pictures.** The general set is `3d-step-1` to `3d-step-4`. Each room can have its own: `3d-kitchen-step-1` to `-4`, and the same for bedroom, dining and living. A room page uses its own set only when all four may show; until then it has the general pictures, wording and estimate, and only its planner link is the room's. The kitchen, bedroom and dining have their own sets (Softverses' renders, samples). The general pictures are of a living room, so the living room page uses them as its own set (`GENERAL_ROOM`), with its own wording and estimate; pictures in the `3d-living-step-` slots would come first.

**How it moves.**

A room fills up as the visitor scrolls. How far the page has scrolled through the scene, 0 to 1, sets one of four stages:

The table is for the general set; each set has its own furniture and lines.

| Stage | From | Room | Step in progress | Sample estimate |
|---|---|---|---|---|
| 1 | 0 | Empty, with its size in amber lines (4.4 m × 3.8 m) | Enter your room size | Hidden |
| 2 | 0.24 | The sofa | Place furniture and choose finishes | 1 line |
| 3 | 0.46 | The chair and the table | The same | 3 lines |
| 4 | 0.68 | The finished room | Get a quotation with GST | All 4 lines |

- **From 901 px wide and 680 px high** the section is 320vh tall and its content holds under the header: the words and steps at the left, the room at the right, the estimate in the room's clear lower right corner (under the room, a little over the floor's edge, below 1240 px).
- **Up to 900 px, and on shorter screens,** nothing holds. The words and steps come first, then the room, then the estimate. The stages run while the room passes: from 80% down the screen, over 62% of its height.
- **Steps.** Each has a thin amber line that the scroll fills (0 to 0.24, 0.24 to 0.68, 0.68 to 0.92). The words of the current step are at full strength, the others at 62%.
- **Figures.** Python works out every stage's lines, GST and total (`core.plan_scene.sample_estimate`, with `calculate_gst`) and writes them in `data-` attributes. The script only swaps the text; the total counts between two of those figures for 0.5 s. Each set has its own sample lines (`ESTIMATES`): sofa and rug, chair, table and shelf in the general one; base cabinets, worktop and tall unit, then wall cabinets with shelves and the chimney hood, then the island with three stools in the kitchen; bed and bedside tables, then the wardrobe, then the rug, lamps and bench in the bedroom; table and chairs, then the sideboard, then the rug and pendant lights in dining; the living room has the general estimate. A set with more than four lines gets a card as wide as its longest line, with closer rows (`.scene__estimate--long`), so it stays clear of the furniture. The card says "Sample estimate". Screen readers get the full estimate once, from a still copy.
- **Standing still.** Without JavaScript or with reduced motion: the finished room, every step done and the full estimate.
- **Scrolling.** One passive listener and one `requestAnimationFrame`. Positions are measured on load, on resize and when the page's height changes, never while scrolling. Only `transform` and `opacity` move.
- **Pictures.** Cut-outs with a clear background, 1400 × 1200, all with the same framing, laid over each other. The first three wait in a `<template>` until the section is one screen away. They are our own renders until the planner team's pictures arrive (`docs/INTERNAL_TODO.md`); `launch_check` only warns about them. The amber size lines are drawn for the general pictures' floor. The kitchen, bedroom and dining sets have the same room and camera, so they show them too; another room's set has none unless it is added to `SIZED` in `core/plan_scene.py`.
- **Production.** With `SHOW_SAMPLE_CONTENT` False the section is the plain band: words, steps and button, no scene and no prices. `plan_scene()` gives None then. Once all four pictures of a set are real (`--real`), the scene shows, still without the estimate, because that is always a sample.

### 8.2 The home page's pictures

**Picture slots.** Every picture on the page has a name in `core/home_pictures.py`: `slide-1`, `slide-2`, `slide-3`, `hero-interiors`, `hero-shop`, `tile-kitchen`, `tile-bedroom`, `tile-dining`, `tile-living`, `3d-step-1` to `3d-step-4`, `tile-steel`, `tile-wooden`, `tile-sofas`, `tile-kids`, `tile-accessories` and `band-showroom`. The room pages' own 3D scenes have 16 more, `3d-kitchen-step-1` to `3d-living-step-4` (section 8.1.1), which may be empty. The slides, the two paths, the bands and Accessories also have a phone picture. `static/images/home/manifest.json` says what is in each.

- **To replace a picture,** save it in `home-pictures/` (not in Git) under the slot's name and run `scripts/home_pictures.py`. The script explains itself: `--list` shows the slots and sizes. No code changes.
- **Samples and real photos.** `--real` marks QNC's own photo: no tag, and it shows on production. Without it a picture is a sample: tagged "Sample picture", and never on production. `launch_check` lists a slot until it holds a real photo.
- **Credits.** `--source` (the photo's page) and `--by` (the photographer) record where a picture came from, for one slot at a time. The script writes `static/images/home/CREDITS.md` with the licence and the date. For a render made for this website, give `--source "Own render"`, and name any 3D model by others with `--licence`. A sample with no source gets a warning, and `launch_check` lists every sample still in use with its source.
- **Words on a picture** stand on a shade of at least 78% night that belongs to the box of words, so they pass WCAG AA over any picture, even a white one (`core/tests/test_home_night.py`). Never put words on a picture without it.
- **Our own renders** are made darker and warmer in CSS (`.is-treated`). Pictures added with the script are shown as they are.
- **Weight,** whole page: 700 KB of pictures on a phone, 900 KB on desktop, 120 KB for the first picture on a phone. The script and a test check it. A test holds the four room pages to the same 700 and 900 KB. The rooms' own 3D pictures have a 1200 px file, so that a 390 px phone at 3x does not take the 1400 px one. Do not lower their 45 KB limit: at 32 KB the floor boards smeared. AVIF first, then WebP. Only the first picture is preloaded; all others are lazy.

### 8.3 Visit our showroom (`templates/home/showroom.html`)

From the approved showroom section design (21 December 2026). On Home interior, Contact and About, from one template (the home page has its own version of it, section 8; `s` is the SiteSettings row, `image` the picture, `section_id` the id prefix).

- **Layout.** From 901 px: a 12-column grid. The picture covers columns 1 to 9 (shape 2000 × 1150); the navy card covers columns 8 to 12, over the picture's right edge, its bottom hanging 32–56 px below the picture. Up to 900 px: the picture (shape 1.35, centred at 40% 50%), then the card pulled 44 px up over it, 14 px in from each side.
- **Card.** Heading "Visit our showroom" (30–44 px), the lead "Sit on the sofas, open the almirahs and see the finishes before you order." in navy-link, then a definition list between navy lines: an amber icon, the label (`dt`, 14 px, navy-small) and the value (`dd`, white). Then "Get directions" (primary) and "Call the showroom" (secondary, white outline). Up to 900 px each button grows to fill the row, so it is full width when both do not fit side by side.
- **Data: SiteSettings only, never sample data.** Address: `address_lines` (street on line 1; town, district if different, the seller's state and PIN on line 2). Opening hours: `opening_hours` (optional). Phone: `phone`, shown as text; "Call the showroom" uses `phone_url` (`tel:` with digits and a leading +). "Get directions" uses `directions_url`, in a new tab: the Google Maps link from site settings when it is set, otherwise a Google Maps search for the business name and full address, URL-encoded in Python. No map is embedded on any page.
- **Blank details.** A blank line is hidden. No phone: no Phone line and no "Call the showroom". No address at all: the whole section is hidden.
- **Picture.** `core.home_sample.showroom_image()` (`showroom.jpg`, a sample until the client sends a real showroom photo), lazy, with width, height and srcset (600, 1000, 1400, 2000). Its alt text is empty: the heading says what it is. It is also a mouse-only link to the directions, hidden from the keyboard and screen readers, because the button does the same.

### 8.4 What our customers say (`templates/home/testimonials.html`, `static/js/reviews.js`)

The slider idea comes from the testimonials on the client's Karyasthar Property Care page (behaviour and layout only, not its text or code). On the home page between "Featured furniture" and "Visit our showroom", in night colours (`home-night.css`); the colours below are the plain ones, shown on `/ui/`.

- **Heading** "What our customers say". Under it, only while sample reviews are showing, a muted 15 px note with a navy info icon: "Reviews marked Sample are placeholders. Real customer reviews will appear here."
- **Card.** The light panel (#EEF1F4) with a 1 px line border, square corners and 32 px padding, no shadow. Top row: a large amber quote mark (decorative, hidden from screen readers) at the left, and for sample reviews a "Sample" tag at the right (navy text on white, 1 px navy border, 14 px). Five 20 px stars: filled stars amber inside a 1.5 px navy outline, empty stars the navy outline only; screen readers hear "Rated N out of 5". The review in a `blockquote`, italic, 17 px, cut to 6 lines on screen (screen readers read it all). A line, then a 44 px navy circle with the first letter of the name in white, the name in bold, and under it what they bought and their town in muted 15 px text. All cards are as tall as the tallest one, so nothing shifts as the slider moves.
- **Cards in view.** 3 from 1100 px, 2 from 700 px (a breakpoint used only here), and below 700 px one card with 12% of the next showing. 24 px apart.
- **Controls** under the cards: a 2 px progress line (navy fill on the line colour, at most 320 px; it fills to the last card in view out of all), the count ("1–3 / 6", "1–2 / 6", and "1 / 6" on phones), and at the right two 48 px round outlined navy buttons, Previous and Next, faded (35%) and disabled at the start and end.
- **Movement.** One card at a time with a 0.5 s slide. Never automatic. Drag with the mouse or a finger; letting go snaps to the nearest card. Dragging never selects text, and up and down scrolling on phones keeps working (`touch-action: pan-y`). Left and Right arrow keys work when the slider has focus. With reduced motion the cards jump straight to place.
- **Access.** A focusable region labelled "Customer reviews"; each card a group labelled "N of M"; cards out of view are `inert`. A change made by the visitor is announced politely ("Reviews 2 to 4 of 6").
- **Without JavaScript** the cards scroll sideways with scroll snapping, and the progress line, count and buttons stay hidden. `reviews.js` loads only when there are two or more reviews.
- **Data and the sample rule.** Real reviews (the S2 Testimonial model, DATA_MODEL section 9: published only, added by staff with the customer's permission) come first. The six sample reviews in `core/home_sample.py` follow only while `SHOW_SAMPLE_CONTENT` is True: True in dev and staging, False in production, and production refuses to start if it is True. Every sample card carries the Sample tag. With no reviews to show, the whole section is hidden.

### 8.5 Shop listing (`templates/catalog/listing.html`, `static/css/shop.css`, `static/js/shop.js`)

PRD page 6: `/shop/`, `/shop/<category>/` and `/shop/<category>/<sub-category>/`, one template. The old `/steel-furniture/`, `/wooden-furniture/` and `/sofas/` redirect (301) to `/shop/steel/`, `/shop/wooden/` and `/shop/sofas/`. Sub-category slugs never repeat the category (`/shop/sofas/3-seater/`); "Sofa cum beds" keeps `sofa-cum-beds`. Until S2 the products come from `catalog/sample.py` (91 sample products: the first 47 with the earlier sample pictures, two each; set 2 with the pictures in `static/images/sample/products/` (720 × 720 with 400 and 600 px copies), one each, from `design/QNC-sample-products/products.json` plus more versions of the same pictures. Sofas 27, steel 25, wooden 26, kids 5, accessories 8. About half have a sample MRP, shown only while `SHOW_SAMPLE_CONTENT` is True), filtered, sorted and paged in Python by `list_products()`, which S2 swaps for a queryset.

- **Top.** Breadcrumb (Home / category / sub-category; `/shop/` is Home / Shop all), the `h1` (the category or sub-category name; Kids is "Kids furniture", "Kids" in the menu) and one muted line. There is no row of sub-category chips: product types are chosen in the filters.
- **One line over the columns** (from 1100 px): "Browse by" (`h2`, 18 px, bold) over the filter column; over the grid, "N products" at the left and the sort at the right. "N products" shows once on every page at every width: up to 1099 px it is at the left of the sticky bar.
- **Filters ("Browse by").** Three groups, in this order: Price, Product type, Discount. One GET form, sent to the category URL. A quiet column: no box, border or background, the groups split by thin lines.
  - **Groups** are split by 1 px lines (`--color-line`), 20 px above and below. The heading row is one button (`aria-expanded`, `aria-controls`): the name in 15 px bold, a thin minus at the right when open and a plus when closed. All open at first; `shop.js` keeps closed ones in `sessionStorage` for the visit. A small underlined "Clear" sits left of the sign only when the group has a choice; it is a link to the page without that group (in the phone panel it clears the group instead). A group with more than six options shows six and "Show all (N)" ("Show fewer" when open); it starts open when a chosen option is past the sixth.
  - **Counts** in a group ignore that group's own choice: Product type counts follow only the price and discount, Discount counts follow only the price and the product types. So after ticking "Lockers" the other types still show how many products they would add. "Show N products" in the phone panel follows every group.
  - **Price** (first): a slider only. Steps come from `PRICE_LADDER` (0, 1,000, 2,000, 5,000, 10,000, 15,000, 20,000, 25,000, 30,000, 40,000, 50,000, 75,000, 1,00,000, 1,50,000, 2,00,000, 3,00,000, 5,00,000): each listing uses the run from the highest step at or below its cheapest product to the lowest at or above its dearest, among the chosen product types (sample data: sofas ₹5,000–₹1,00,000, steel ₹5,000–₹25,000, wooden ₹2,000–₹1,50,000 (the ₹3,999 side table), kids ₹5,000–₹40,000, accessories ₹0–₹5,000). The slider is the tested reference in `design/QNC-price-slider/`: `static/js/price-slider.js` (loaded before `shop.js`) and its CSS in `shop.css` with our tokens. Two native range inputs ("Lowest price", "Highest price", by `aria-label`) lie on one track and move through step numbers (0 to n−1, set by the server from the URL); `data-steps` holds the rupees of each step. The inputs ignore the pointer and only their handles take it, so both can be dragged on one line, by mouse, touch or keyboard. A 2 px line (`--color-line`) inset 22 px from each side, half the 44 px touch area, so its ends meet the handle centres; the part between the handles is navy (4 px). The handles are 18 px circles with a 2 px ink ring, drawn inside the 44 px thumb, with a navy ring on keyboard focus. `touch-action: none` on the track, so dragging never scrolls the page or the panel. Under the line, the chosen amounts in rupees, the low one at the left and the high one at the right, updating while dragging (`aria-valuetext` says the same). The handles may meet on one step but never cross; the low one is lifted when it is in the upper half or nearer the mouse, so they can always be pulled apart. The slider's box is a block at the full width of the group (`.filters__price`), on desktop and in the phone panel: it must never be a flex item sized to its content, which is how the first slider ended up with no width (its box had the card's `.price` class, a flex line). The range inputs send nothing: `shop.js` writes the slider's value into a hidden `price` field. On "qnc:price-change" (a handle let go) the filters apply from 1100 px; in the phone panel "qnc:price-input" and "qnc:price-change" only update "Show N products". A group's Clear calls the slider's reset. Without JavaScript the slider is hidden. In the URL: `price=<min>-<max>`, both ends included, either open (`price=20000-`, `price=-50000`). An end left at the outer step is open. Any whole number works: an amount that is not on a step (`price=12000-`) is used exactly. Its handle sits at the nearest step, and the server puts the amount in `data-exact-lo` or `data-exact-hi`, so the label shows it ("₹12,000") and the URL keeps it until that handle is moved. Values that are not two whole numbers around a hyphen, both ends open, or a low end above the high end are ignored. The chip says "₹20,000 to ₹50,000", "From ₹20,000" or "Up to ₹50,000".
  - **Product type:** square 18 px boxes (1 px ink line; ticked, navy with a white tick), rows 44 px, the whole row clickable, the name in 14 px and the count in muted text: "Lockers (2)". On a category or sub-category page the options are the category's sub-categories; on `/shop/` the categories. One type ticked goes to its clean URL (`/shop/steel/lockers/`, or `/shop/sofas/` from `/shop/`), keeping the price, discount and sort and dropping the page number (302 from the form). That page shows its box ticked and is indexable. Two or more stay on the category URL with `type=<slug>` repeated (`/shop/steel/?type=lockers&type=cots`): noindex, canonical to the category page. On `/shop/steel/lockers/`, ticking a second type gives `/shop/steel/?type=lockers&type=<new>`; unticking the last goes back to the category page. A `type` parameter on a sub-category URL, and unknown types, are ignored. The breadcrumb and `h1` follow the clean URL.
  - **Discount:** round 18 px radio buttons (choose one; chosen, a navy dot): "10% and above" to "40% and above", each with a count; only options with at least one product show, and the group is hidden when nothing on the page has a discount of 10% or more. URL: `discount=10`, `20`, `30` or `40`; anything else is ignored. The chip says "20% off and above". Discount = floor((MRP − price) / MRP × 100), only when the MRP is above the price.
  - Old parameters (`material`, `colour`, `size`, `availability`) are ignored, and a page with only those stays indexable.
  - **From 1100 px:** a 260 px column at the left, sticky under the header. When it is taller than the screen it scrolls on its own with a thin scrollbar (`scrollbar-width: thin`, a 6 px thumb), shown only when needed. With JavaScript a tick applies at once, and a handle when it is let go.
  - **Up to 1099 px:** the bar under the header (it sticks while the products scroll) has the count, "Filter (N)" and "Sort". "Filter" opens the same three groups as a full-height panel (`role="dialog"`, `aria-modal`): a header with "Browse by" and a 44 px close button, the groups scrolling between it and a fixed footer with "Clear all" and "Show N products" (navy, the rest of the width). Focus stays in it, Escape closes it and returns focus, and the page behind does not scroll. Choices only update "Show N products" (from the products' values in `#shop-filter-data`, read out politely); tapping it applies them, and the server picks the URL by the rules above. Below 400 px the Filter icon goes and the count is 15 px, so the bar fits on one line at 320 px; if it ever does not, the buttons wrap under the count.
  - **Without JavaScript:** the same form above the products, every group open with no plus or minus. The price is two drop-downs inside `<noscript>` (they send `price_min` and `price_max`; the view redirects with a 302 to `price=<min>-<max>`), with "Clear all" and "Apply filters" under the groups.
- **Chosen filters** show above the products as chips with a cross: removing one keeps the others and the sort, and goes back to page 1. "Clear all" keeps the sort.
- **Sort:** Featured, Price low to high, Price high to low, Newest. With JavaScript: "Sort: Featured" as bold text with a chevron (`aria-expanded`), opening a list of four links that keep the filters; the current one is bold with a tick (`aria-current`). From 1100 px a small list under it; up to 1099 px the button says "Sort" and the list is a small panel from the bottom with 48 px rows. Escape, the close button or a click outside closes it. Without JavaScript: a select with a Sort button. The filter form keeps the sort.
- **Grid.** The product card (section 7.5) with `detail`, `tag`, `image2` and, for a discount, `mrp` (the struck MRP and "N% off"). 2 columns on phones, 3 from 700 px, and 3 beside the filter column from 1100 px at every width (no fourth column). Pictures are square with width and height, so nothing shifts while loading. Cards link to the product page (section 8.6). 21 a page (3 columns × 7 rows). Under the grid, when there is more than one page, "Showing 22–42 of 92 products" in muted text, then the pagination (section 7.9); filters and sort stay in its links. A page number past the last shows the last page. Page 2 onwards is indexable with its own canonical (`?page=2`) unless filters or a sort are chosen.
- **Empty state.** "No products match these filters", "Clear filters", and links to the other categories. With `CATALOGUE_SOURCE=database`, a sub-category with no products is not in the menu or the filters. Opened directly, it says "No products here yet", without filters, with "See all steel furniture" and "Shop all", and is `noindex`. The sample menu keeps its empty ones.
- **Long data.** A long category name wraps inside its chip. A price of more than ten characters, such as ₹12,49,999.50, is 15 px on cards up to 400 px wide. One very long word in the detail line is cut with dots.
- **No products at all** (production until its real products are in): "Products are coming soon" and "Contact us" in place of the filters and the grid, `noindex`.
- **Under the grid:** the Plan in 3D band (`includes/planner_band.html`, navy, words and links from `core/planner_cta.py`: "Opening soon" and a Contact button while the planner is off), then "Not sure what fits?" (`includes/help.html`, shared with the home page).
- **SEO.** A title and meta description per category and sub-category. The canonical URL leaves out filters and sort; `?page=N` alone keeps a self canonical with the page. Any filter or sort adds `noindex, follow`. Breadcrumb JSON-LD.
- **No invented claims:** no ratings, reviews, bestseller or "New" tags, EMI text or delivery promises. Sample MRPs (and so discounts) show only while `SHOW_SAMPLE_CONTENT` is True, never in production; a real MRP must be a price really charged before (DATA_MODEL.md).
- **GitHub Pages preview:** numbered pages are built as `page/N/`; filters and sort need the server, so a note above the filters says "Filters work on the full site." It never shows on Django.

### 8.6 Product page (`templates/catalog/product.html`, `static/css/product.css`, `static/js/product.js`)

PRD page 7: `/product/<slug>/`, outside the category path, so moving a product between categories never breaks its link. Every product card (home, shop listing, "You may also like") links here. An unknown slug is a 404. `?variant=<sku>` picks a variant; an unknown or unavailable one shows the default variant (200, never an error). The data is a `ProductPage` (`catalog/product.py`) from the sample catalogue or the database (`CATALOGUE_SOURCE`). Partials: `_gallery.html`, `_viewer.html`, `_buy.html`, `_colours.html`, `_info.html`, `_related.html` and `_buy_bar.html` in `templates/catalog/`. The layout and behaviour of the top and bottom follow a reference shop page chosen on 22 December 2026 (layout and behaviour only: our tokens, Archivo, square corners, text and pictures).

- **Layout.** Breadcrumb (Home / category / sub-category / product name; 14 px, muted). From 901 px two equal columns 40 px apart: the pictures at the left, the details column at the right with the information sections under the buy block. The **picture column is sticky** (its top just under the fixed header), so the main picture and the thumbnails stay in view while the details and sections scroll; the details column is not sticky. When the details column is shorter than the pictures nothing sticks. The gallery is never taller than the screen: its width is capped at the screen height less the header, the thumbnails and 48 px (at least 320 px), so on a short wide screen the pictures are a little smaller and sit at the left of their column. Up to 900 px one column: pictures, details, buy block, then the sections.
- **Main picture.** A large square frame (1:1: product pictures are square; a picture of another shape is shown whole on the panel colour, never cropped). Every picture has its width and height, so the frame keeps its size while loading, and only the first loads first. Each picture is a button ("Open picture 1 of 4 full screen") that opens the viewer.
  - **From 901 px** (with JavaScript) the pictures are stacked and the chosen one fades in (`--motion-fast`; instant with reduced motion). Previous and Next (44 px, white with a thin line) sit on the picture's left and right edges, shown on hover and on keyboard focus; they go round from the last picture to the first.
  - **Phones and tablets** (up to 900 px): the frame reaches the screen edges and the pictures are a row that scrolls sideways with scroll snap, so they swipe. There is no "1 / 4" counter on the page picture (the viewer's top bar has one). Swiping is left to the browser (no `touch-action` rule on the page), so a vertical swipe still scrolls the page. Under the picture, centred, one **line indicator** per picture: a 24 × 3 px line (`--color-line`; the current one navy), like the banner slider's lines, inside a 44 px button labelled "Show picture 2 of 4" (`aria-current` on the current one), which is all a screen reader needs. A tap slides the picture there, and a swipe keeps them in step. They are shown by `product.js` (no dead buttons without JavaScript) and never from 901 px. Without JavaScript the picture row is used at every width.
- **Thumbnails** (from 901 px only). Under 901 px the row and its buttons are not shown at all (`display: none`), so no thumbnail can be focused on a phone. Under the main picture (when there is more than one picture): 88 px squares, 8 px apart, with a 1 px line; the current one has a 2 px navy frame and `aria-current`. Each is a button labelled "Show picture 2 of 4". A click, or the Left and Right arrow keys (Home and End) while a thumbnail has focus, changes the main picture; only the current thumbnail is in the Tab order. When they do not fit in one row, the row slides: 32 px outlined Previous and Next buttons at its two ends (each with a 44 px target), disabled at the ends and hidden when everything fits; the row also scrolls sideways with a mouse drag. The current thumbnail always scrolls into view.
- **Hover zoom** (from 901 px, with a mouse: `(hover: hover) and (pointer: fine)`). While the mouse is over the main picture, a light square (the lens, with a white line) follows the pointer and the rest of the picture dims slightly; a zoom panel the size of the main picture appears over the details column, its top level with the main picture's wherever the page is scrolled (it is placed from the sticky picture column), showing the area under the lens enlarged. It hides when the mouse leaves. The zoom is **fixed at 2.5×** (`ZOOM = 2.5` in `product.js`): the lens is the panel's size ÷ 2.5 (the panel is the main picture's size), it stays inside the picture at the edges, and the panel shows the area under it at 2.5×. The panel's background is always the largest picture file (`data-zoom-src`; for real products the 2000 px one, which the page itself never loads), sized to 2.5× the shown picture and scaled smoothly (`image-rendering: auto`). When that file is smaller than the zoomed size the browser enlarges it, so the sample pictures look soft; that is accepted. There is no cut-off: the lens shows whenever the zoom is on. A click always opens the viewer. No zoom on touch screens, with reduced motion, or below 901 px. The panel is decorative (`aria-hidden`) and never takes focus. **Real product photos must be at least 2000 px square for the zoom to work**: at 2.5× a main picture up to about 800 px wide then needs no enlarging, so the zoomed view is sharp.
- **Viewer** (`_viewer.html`), built in, no library (Fancybox needs a paid licence for a shop). A modal `<dialog>` at every width, on `--color-deep` at 96%; the picture centred and fitting the screen. It opens at the picture tapped or clicked with a quick fade and scale-in from 96% (0.2 s; none with reduced motion).
  - **Top bar:** "2 / 4" at the left (white, read out politely) and a 44 px close button at the right. The first time in a visit (`sessionStorage`) a short hint in the middle, "Pinch or double-tap to zoom" on touch screens or "Double-click to zoom" with a mouse, fades after 2 seconds; it is hidden from screen readers.
  - **Pictures:** the page's own files (up to 1200 px), one slide each on a sideways track. The first zoom of a picture loads its largest file (`data-viewer-full`) and puts it in its place. The current picture and the ones either side load at once, the rest when reached.
  - **Gestures**, on the picture area only (`touch-action: none` there and nowhere else on the page): a pinch zooms from 1× to 4×, centred between the fingers; a double-tap (or double-click) zooms to 2.5× at that point and again back to 1×; while zoomed, one finger (or the mouse) drags the picture, never past its edges. At 1×, a sideways swipe changes the picture, the next one following the finger (past a third of the width or with a quick flick; at the first and last picture it only gives a little and springs back); the zoom resets on every new picture. At 1×, dragging down moves the picture and fades the background; more than 120 px, or a quick flick, closes the viewer, otherwise it springs back.
  - **Buttons and keys:** from 901 px, Previous and Next are white outlined 44 px buttons at the sides of the picture (they go round from the last to the first); the Left and Right arrow keys do the same at every width. Escape and the close button close it.
  - **Back button:** opening adds a history entry (same URL), so the phone's Back button closes the viewer. Every other close (the button, Escape, a swipe down) goes back in history, so no extra entry is ever left.
  - **The page behind** does not scroll while the viewer is open (`overflow: hidden` on `<html>` and `position: fixed` on `<body>` at the saved place, as iPhone Safari needs). On closing it is at exactly the same place, the gallery shows the picture last seen, and focus goes back to the picture that opened the viewer.
- **Details column.** Four blocks with 1 px lines (`--color-line`) between the price, options and buy blocks. Long names wrap (`overflow-wrap: anywhere`), and nothing in the column is wider than a 320 px screen.
  - **Name and summary.** The name (`h1`, 28 px from 901 px, 22 px on phones; weight 600, line height 1.25). Under it the one-line summary (`Product.short_description`; 17 / 15 px, muted, line height 1.6), then the material and size line ("Steel · 91 × 48 × 183 cm", 15 px).
  - **Price.** The price block, large (section 7.3): the price 26 / 22 px, weight 700; the MRP struck through, 16 px, muted; "N% off" 15 px in green. "Inclusive of all taxes" (14 px, muted). Then the status: "In stock" (muted), "Out of stock" (error colour), or a "Made to order" tag (navy outline) with "We'll confirm the delivery date after your order." — or, only when the variant has `lead_time_days`, "Ready about N days after your order." (PRD CAT-08).
- **Variant choice** (only for a product with options), in the options block: a fieldset whose legend is the option name and the chosen value ("Height: 183 cm"; 14 px, bold name), and square 44 px option buttons (15 px) (native radio buttons, so a radio group). Chosen: navy with white text. Unavailable: muted, struck through and disabled, read as "198 cm, unavailable". With JavaScript a choice redraws the price, size line, status, Dimensions panel, WhatsApp link and buy bar price, writes `?variant=<sku>` with `history.replaceState` (no reload) and announces "183 cm: price ₹16,999, 12% off" politely. Without JavaScript the form has a "Show this height" button. The data is the server's (`#product-variants`); the browser never decides a price. A variant with photos of its own moves the gallery to the first of them (the main picture, the thumbnails, the phone's row, and so the viewer), and a link to it (`?variant=<sku>`) opens there. A variant without any leaves the gallery as it is. Without JavaScript the row of pictures starts at the first one.
- **Also available in** (`_colours.html`, in the options block; label 14 px bold): the same item in other colours, each a separate product (`Product.family`). 44 px squares with the colour inside (and a thin line, so cream shows on white); each links to its product page, the current one has a 2 px navy frame and `aria-current`. Screen readers hear the product names.
- **Quantity**: a stepper 132 px wide and 52 px tall (one less and one more, 44 px each), from 1 to 10, the number typed or stepped. Its "Quantity" label is for screen readers only.
- **Buttons**, in the buy block. The quantity stepper and "Add to cart" (navy, 52 px tall, filling the rest of the row) on one row. "Enquire on WhatsApp" (outline, full width) under them, only when SiteSettings has a WhatsApp number; its message is "Hi, I am interested in <name, variant>: <link>", URL-encoded. Out of stock: no Add to cart; the WhatsApp button, or without a number "Ask us about this product" to Contact. "Plan this in your room" (cube icon) to `/planner/` when the planner is on, hidden when it is off (`core/planner_cta.py`). **No Buy Now** until the cart and checkout exist (S3).
- **Add to cart** posts the variant and quantity to `/cart/add/` (the session cart, §8.7). With JavaScript it is sent in the background, then shows "Added to cart" with "View cart" and "Continue shopping" (fixed at the bottom on phones, under the header at the right from 901 px; focus moves to it, Escape or Continue shopping closes it and focus returns), and every header shows the server's new count (`window.QNCCart` in `site.js`; nothing is stored in the browser). When the quantity reaches 10 the panel says the cart now has 10, the most for one item. A refused variant (out of stock, unknown) shows the server's reason in red under the button instead. Without JavaScript it goes to the cart page (the message at the top of the items panel and the line lit, §8.7), or back to the product page with the reason. On the GitHub Pages preview (no server) it shows the panel only.
- **Information sections** (`_info.html`), in the details column under the buy block (as on the reference page): `<details>`, Description open, each heading an `h2` in its summary (16 px, weight 600) with the thin plus and minus of the shop filters at the right; rows at least 56 px tall; body text 15 px, line height 1.7. Description (the longer text and "In the box"; the summary is already under the name); Key features (`Product.key_features`, one per line, about the item itself; hidden when there are none); Dimensions (a table in cm, and a line drawing of the box drawn in SVG from the real proportions, with W, D and H measuring lines, beside the table from 700 to 900 px and under it in the details column from 901 px; no picture files; one panel per variant); Material and care. Then three sections with the client's own values from site settings and the product (`catalog.views._shop_info`):
  - **Delivery:** the delivery charge when it is the same for every order (`orders.delivery.usual_charge`; the sample charge has a "Sample" label), otherwise "Delivery is worked out at checkout."; then `delivery_info`, "Ways to pay" and a link to the shipping policy.
  - **Returns and warranty:** `returns_info`, "Cost of return shipping", the product's own warranty, and links to the refund and warranty pages.
  - **Product details:** country of origin, and the importer of imported goods.
  - A blank value is hidden, and a section with nothing in it goes. Only while `SHOW_SAMPLE_CONTENT` is True, a box marked "For the client to fill in" lists the blank ones (`_info_blank.html`).
- **You may also like** (`_related.html`): up to 8 other products from the same sub-category that can be bought (out-of-stock ones are left out, as in the cart's "Picked for your cart"), as product cards with the round icon button (section 7.5, "Card with an icon button"). Add is sent in the background like Add to cart above: the "Added to cart" panel shows, the header count updates and the visitor stays on the page; a refused add sends the form, so the page shows the reason; without JavaScript it goes to the cart page with the message and the line lit. Choose options opens the product's page. The heading (`h2`, 26 px from 901 px, 20 px on phones) at the left and "View all" at the right, to the sub-category page (section 7.7; screen readers hear "View all Two door almirahs"). The cards are a slider: 4 in view from 901 px, 3 from 701 to 900 px, 2 with a slice of the third from 400 to 700 px, and 1 and a half below 400 px (about 190 px a card at 320 px, room for the name beside the 44 px circle). Previous and Next (44 px, chevrons): from 901 px just outside the row at the left and right, level with the middle of the pictures (a thin line on hover); up to 900 px under the row at the right, as the home reviews. Disabled at the ends; each click moves one card. The row also moves with a swipe, a mouse drag and the Left and Right arrow keys. When every card fits in view the section shows without buttons and does not slide; with no related products the section is hidden. Without JavaScript the row scrolls sideways by itself. The slider is `static/css/rail.css` and `static/js/rail.js`, shared with the cart's "Picked for your cart". Then "Not sure what fits?" (`includes/help.html`).
- **Phone buy bar** (up to 900 px): the price and "Add to cart", fixed at the bottom on white with a top line. It shows once the main Add to cart button has scrolled up out of view, and goes when it comes back or while the footer is on screen, so it never covers the footer. While it shows, the floating WhatsApp button moves up above it. A future cookie notice must use the same rule. Not shown from 901 px or without JavaScript.
- **Small screens.** At 320, 360, 375, 390, 412 and 768 px nothing scrolls sideways (the main picture, the thumbnails and the related products scroll inside themselves), every button and option is at least 44 px (the 32 px thumbnail buttons have a 44 px target), and the option buttons wrap. At 320 px the quantity stepper (132 px) and Add to cart (the remaining 144 px) still share one row.
- **SEO.** A title and meta description per product; the canonical URL without `?variant`; `og:image` (the first picture). Product JSON-LD: name, image, description, sku, brand "QNC Interior", (only on the samples: the store doesn't record who makes a real product), and one offer per variant (price, INR, availability: InStock, MadeToOrder or OutOfStock). No `aggregateRating` or `review`. Breadcrumb JSON-LD.
- **Blank values** (real products). A missing summary, size line, section or part of a section is hidden. The size line needs all three sizes, and so does the drawing; the table shows the ones there are. When the chosen variant has no sizes the Dimensions section is hidden, and a choice brings it back. With no pictures there is one plain "Product photo" box, no viewer and no `og:image`. The "For the client to fill in" boxes are only for the samples. In Material and care and Product details, a value goes under its name when its longest word does not fit beside it.
- **No invented claims:** no ratings, reviews, bestseller tags, stock counts, delivery days, dispatch dates, EMI or warranty periods unless they come from the product's data. No wishlist hearts, "New" badges or share counts. Sample MRPs follow `SHOW_SAMPLE_CONTENT`, as on the shop listing.

### 8.7 Cart (`templates/cart/`, `static/css/cart.css`, `static/js/cart.js`)

PRD page 11, `/cart/`, from `cart.views.cart`. The header's cart icon, the drawer's Cart link and the product page's "View cart" go here. `noindex`. The layout and behaviour follow a reference cart page (layout only: our tokens, Archivo, square corners and navy buttons; none of its text or pictures).

- **The cart is kept in the session** (`cart/session_cart.py`): SKUs, quantities and the coupon code only, never prices (CHK-03). No models until S3. With the real products (`CATALOGUE_SOURCE=database`) it is always open. With the samples it works only while `SHOW_SAMPLE_CONTENT` is True; with it False the cart is always empty and Add to cart is refused ("The cart is not open yet"). The coupon row shows only with `SHOW_SAMPLE_CONTENT`, until S3.
- **Stock and products that disappear** (real products). A line holds 10 at most, or the stock when that is less; the stepper stops there, and "We have only 3 of this." shows under the name once the line has them all (14 px). Adding more keeps to the stock and says "Your cart now has 3 of this. That is all we have." Every time the cart or checkout opens, the lines are checked again: what was hidden, archived or sold out is taken out, and a quantity above the stock goes down. The next cart or checkout page says so once, in red at the top (`role="alert"`): "Locker is no longer sold, so we took it out of your cart.", "Locker is out of stock now, so we took it out of your cart." or "We have only 1 of Locker, so we changed the quantity." When that happens in the background, the page loads again to show it.
- **Sample cart** (the sample products only). The first time `/cart/` is opened in a session, an empty cart gets four sample lines (`cart/sample.py`: the almirah at 183 cm, the teak dining chairs as a set of four, the cream sofa, and two made-to-order dining sets), so the client sees a filled cart. After that the cart holds only what is added. "Clear cart" (a text button under the lines, sample mode only) empties it and takes off the coupon. `?state=empty` shows the empty cart without changing the session, for review.
- **Header count**, on every page: the sum of the session cart's quantities, rendered by the server (`cart_count` from the site context processor). After a change, `product.js` and `cart.js` show the new count at once (`window.QNCCart.set`). Nothing is stored in the browser.
- **Layout.** The page background is `--color-panel`; the content sits in white panels with a 1 px `--color-line` border and square corners. From 901 px: the items panel (about 62%) and the order summary panel (about 38%, sticky under the header) 24 px apart, with a small help panel under the summary. Phones and tablets (up to 900 px): one column (items, summary, help, then "Picked for your cart"), the panels reaching the screen edges with 16 px inside.
- **Items panel.** "Your cart" (H1, 32 px from 901 px, 26 px on phones) with "(5 items)" in muted text. Lines are divided by 1 px lines. A line:
  - the picture, 120 px square (88 px on phones), to the product page with its `?variant`, and the SKU under it on a light panel tag (14 px, muted);
  - the name (bold, 16 px), then the variant and material ("183 cm · Steel", 15 px, muted), then "Made to order" (navy outline tag) where it applies;
  - the line price at the right (bold; under the name below 1181 px), with the unit price, MRP and % off under it in 14 px when the quantity is above 1 or there is a saving;
  - under the text, at the right: "Remove" (an underlined text button, 44 px tall), then the square-cornered stepper (− 1 +, 44 px tall, 1 to 10) with a typed box: a typed 0 removes the line. On phones Remove and the stepper share one row under the price.
- **Remove and Undo.** A removed line (Remove or a typed 0) leaves "<name> removed. Undo" in its place; Undo puts it back at the same place and quantity. Removing the last line shows the empty cart.
- **Order summary panel.** "Order summary" (16 px bold). Rows: "Products (5)" and the subtotal; "Coupon (SAMPLE10)" with the discount in green as −₹x, only when a coupon is applied. A 2 px ink line, then "Total before delivery" with the total at 28 px bold, and "Includes GST of ₹x" muted under it. Then, under a thin line, "Delivery, added at checkout: ₹1,500" with a "Sample" label when the charge is the same for every order (`{% usual_delivery %}`, `orders.delivery.usual_charge`), otherwise "Delivery is worked out at checkout" (CHK-06, CHK-12, PRD D3): checkout never adds a surprise. Then the coupon row, then "Continue to checkout" (navy, full width, 64 px tall, the words at the left and a round white arrow at the right) to `/checkout/`, and "Continue shopping" to `/shop/`. While checkout is closed (section 8.15) the button's place has "Online orders are not open yet. Please contact us to order."
- **Help panel.** Three full-width rows, "Returns policy", "Terms and conditions" and "Track your order" (§8.11), each with a chevron at the right. A policy that is not published has no row.
- **Coupons: sample codes only** (a change request pending client confirmation, PRD section 2; the real coupon model comes in S3). While `SHOW_SAMPLE_CONTENT` is True: SAMPLE10 (10% off, minimum order ₹20,000) and SAMPLE500 (₹500 off, no minimum); codes are not case-sensitive and spaces are trimmed. Any other code: "This code isn't valid." One coupon at a time: a new code replaces the old ("SAMPLE500 replaced SAMPLE10. You save ₹500."). The coupon is kept in the session cart and checked again on every change; if the cart no longer reaches the minimum it is taken off with "SAMPLE10 was removed: it needs an order of ₹20,000 or more."
  - "Apply coupon code" is a row that opens (a plus, a minus when open; a `<details>`, so it works without JavaScript): a text box and "Apply" on one row, then the message. Applied: the code as a chip (green dashed outline, tag icon) with "Remove", and "SAMPLE10 applied. You save ₹x." Refused: the reason in red (`role="alert"`), the box marked invalid.
  - On the GitHub Pages preview the row says "Coupons work on the full site." instead of the form.
- **Money.** Every line total, the subtotal, the total and the GST come from `core.tax.calculate_gst` (PRD section 3, rule 2), for the seller's state (`SELLER_STATE_CODE`) until checkout knows the delivery state. Prices include GST (D1). A coupon's discount and its split across the lines come only from `cart/coupons.py` (docs/DATA_MODEL.md, "Coupon allocation"): a percentage rounded down to whole rupees, split in paise in proportion to the line totals, the leftover paise to the largest line, no line below 0; then each discounted line goes to `calculate_gst` as one amount. With SAMPLE10 on the sample cart: subtotal ₹3,24,995, discount ₹32,499, total ₹2,92,496. **The HSN codes and GST rates are sample placeholders** (`catalog/sample.py`: seating 9401, lamps and lighting 9405, other furniture 9403, all at 18%), used only while `SHOW_SAMPLE_CONTENT` is True and never on production (`sample_tax` refuses to run otherwise). Real codes and rates come only from the client's CA (PRD D8), on each product in S2.
- **Changes.** Each line carries `calculate_gst`'s line total and GST for every quantity from 1 to 10 (`data-cart-totals`, `data-cart-gst`, in paise). A quantity change updates the line at once; without a coupon the summary too (its numbers are the lines' sums). With a coupon the summary is dimmed until the server answers. Every change (quantity, Remove, Undo, Clear cart, Apply, Remove coupon) sends the page's own form in the background, and the server answers with the new summary (the same `_totals.html` and `_coupon.html` partials), which replaces the one shown. **Without JavaScript** they are small POST forms (with CSRF) to `/cart/` that reload the page (POST, redirect, GET); a typed quantity is sent with an "Update" button that shows only without JavaScript. On the GitHub Pages preview (no server) only the page changes.
- **Picked for your cart**, at the bottom: up to 12 products from the cart's sub-categories first, then its categories, in Featured order, never one already in the cart and only ones that can be bought. Product cards in the product page's slider (`static/css/rail.css`, `static/js/rail.js`: 4 in view from 901 px, 3 from 701 px, 2 and a slice from 400 px, 1 and a half below 400 px; Previous and Next, swipe, mouse drag and the arrow keys). Each card has the round icon button (section 7.5): Add (the default variant, a form that reloads the cart) or, for a product with options, Choose options to its page. Hidden when nothing is related.
- **After adding** (from "Picked for your cart", or Add to cart without JavaScript): the cart reloads with "<name> added to your cart." at the top of the items panel (`role="status"`, a green tick), and the new or increased line lit with the panel colour until the page changes. A refused add shows its reason in the same place in red (`role="alert"`).
- **Empty cart**: "Your cart is empty", one short line and "Browse products" (navy) to `/shop/` in the items panel, then "Picked for your cart" filled with the home page's featured products.
- **Phone cart bar** (up to 900 px): "Total before delivery" and the amount on the left, "Checkout" (or "Contact us" while checkout is closed) on the right, fixed at the bottom on white with a top line, like the product page's buy bar. It shows once the summary's checkout button has scrolled up out of view, and goes when it comes back or while the footer is on screen; the WhatsApp button moves up above it.
- **Small screens.** At 320, 360, 375, 390, 412 and 768 px nothing scrolls sideways (the picks row scrolls inside itself) and every button is at least 44 px tall.
- **No invented claims**: no delivery dates, stock counts (only the real one, when it limits the quantity), "free delivery" (unless SiteSettings ever says so), loyalty points, ratings, EMI or countdowns.

### 8.8 Log in pop-up and account pages (`templates/accounts/`, `static/css/account.css`, `static/js/account.js`)

PRD pages 15 to 17 and ACC-01 to ACC-03 and ACC-06: `/accounts/login/` (`LOGIN_URL`), `/accounts/register/`, and the password reset at `/accounts/password/reset/` (then `sent/`, the emailed link `<uidb64>/<token>/`, and `done/`). Django's own auth views and forms on our User model (email login); no new models. Log in and register work like a pop-up over the current page, after a reference shop chosen on 22 December 2026 (layout and behaviour only: our tokens, Archivo, square corners and text; no OTP, social or mobile-number log in). Once logged in, the header's account menu has "Order history" and "Log out". `/account/` stays a placeholder until S3; nothing links to it.

- **The pop-up** (`_dialog.html`, on every page for a logged-out visitor, except the account pages and the 3D editor page): the header's account menu and the phone menu's "Sign in" tile (`data-auth-open`) open a `<dialog>` (`aria-modal="true"`, labelled by its form's heading, `id="auth-title"`) over the page, dimmed with `--color-deep` at 60%. From the phone menu, the menu closes first. They stay real links to `/accounts/login/`: without JavaScript, or if the form cannot be loaded, they go to the full page. The GitHub Pages preview has no account pages and no links to them.
  - Desktop: a white panel, 500 px wide, 48 px inside, square, centred; a close × (44 px) at the top right. Phones (below 600 px): the panel fills the screen, the × at the top right, and the content scrolls.
  - Focus goes to the first field when it opens, stays inside while it is open (the native modal dialog), and returns to the link that opened it (or the menu button) when it closes. Esc, the × and a click on the backdrop close it. The page behind does not scroll (`window.QNCScrollLock` in `site.js`, shared with the product viewer).
  - The form is loaded from the server when it opens: the same URLs with the header `X-Auth-Dialog: 1` answer with the form part alone (`_login_form.html`, `_register_form.html`, `_reset_form.html`, `_reset_sent.html`, marked `X-Auth-Part: 1`), with its own field ids (`auth_…`) and a fresh CSRF token. `next` is the current page's path and query string, checked with the same helper as the full pages.
  - Forms are sent in the background (`fetch`, with the form's CSRF token). The server answers the form again (errors, "Too many tries", or "Check your email") into the pop-up, or `{"ok": true, "redirect": …}` after logging in or registering; then the page reloads where the visitor was, and the header shows them logged in.
  - "Create one" swaps the pop-up's content to "Create account", "Already have an account? Log in" swaps back, and "Forgot password?" swaps to the reset form; focus moves to the new heading. They are real links with `next`, so on the full pages they simply go to those pages.
  - **Caching:** every answer from these views sends `Vary: X-Auth-Dialog` and `Cache-Control: no-store`, so no cache can serve the bare form part in place of the full page or the other way round.
- **The full pages** (`base_account.html`, no logo): the same form parts in a centred white panel, 500 px, on `--color-panel`, with an `h1` in place of the pop-up's `h2`. On phones (below 600 px) the panel is full width with 16 px inside and no border.
- **Headings**: 30 px, weight 400.
- **Fields** (`_float_field.html`): 56 px boxes with a 1 px `--color-line` border (ink, 2 px, on focus; red with an error), 16 px text so phones don't zoom in. Floating labels: the real `<label>` sits inside the box ("Email*", "Password*"; the `*` is hidden from screen readers and the input is `required`) and moves up small (14 px) above the text when the box has focus, a value, or is filled in by the browser (`placeholder=" "` and `:placeholder-shown`). The label never disappears. Help text (the phone format, the password rules) and the error sit under the box.
- **The eye button** in password boxes: 44 px, inside the box at the right; `aria-label` "Show password" or "Hide password", `aria-pressed`, the `eye` and `eye-off` icons (section 7.11). The password is hidden again when the form is sent. Without JavaScript the button is not shown.
- **Log in**: Email, Password, "Forgot password?" at the right under the password, "Log in" (navy, full width, 52 px), then "Don't have an account? Create one" centred, "Create one" a navy underlined link. No amber text on white. No "remember me": the PRD has none.
- **Create account**: Full name (stored in `first_name`; `last_name` stays blank), Email, Mobile number ("A 10-digit mobile number, such as 98765 43210. We add +91 for you."; stored as `+91XXXXXXXXXX`; written with or without +91, 0, spaces or dashes), Password with its rules under the box before typing ("At least 8 characters. Not only numbers, not a common password, and not too like your name or email."; checked with Django's validators). Then "By creating an account you agree to our Terms and Privacy Policy" (links, each only while its page is published; the line goes with neither), "Create account" (navy) and "Already have an account? Log in". No marketing tick box. The new account is logged in at once.
- **Forgot password**: Email only, "Send link". It always goes on to "Check your email": "If an account exists for that email, we've sent a link to set a new password. The link works once, for 24 hours." So it never shows whether an email is registered. The email (plain text, Django's email backend; printed to the console locally) has the link. The link opens the full page: an expired or used link says so and offers "Send a new link"; otherwise New password (with the rules) and New password again, then "Password changed" with "Log in".
- **Errors** in plain words: "There's a problem" at the top of the form (a red bar on the panel colour, `role="alert"`, focused when it appears), listing each message, field messages as links to their field; and each field's message under it. A wrong email and a wrong password get the same message: "The email or password is not right. Please check them and try again."
- **`next`** (INTEGRATION.md C11, ACC-02, `accounts/redirects.py`): login and register keep the whole same-site path with its query string (for example `/planner/?room=kitchen&restore=draft`), through the form, the links between the forms and the redirect after logging in or registering. Checked with `url_has_allowed_host_and_scheme`; another host, `//host`, `javascript:` or anything else goes to the home page. A logged-in visitor to login or register goes straight to `next`, or the home page.
- **Limits** (ACC-06, `accounts/ratelimit.py`, in the Redis cache), the same in the pop-up and on the pages: 5 failed log ins per email and 20 per IP address in 15 minutes ("Too many tries. Please wait 15 minutes and try again."); 10 registrations per IP address an hour; 3 reset requests per email and 10 per IP address an hour (over the limit the answer looks the same and nothing is sent). If Redis cannot be reached the limits let people through and a warning is logged. The IP address: `X-Real-IP` behind Nginx only (docs/DEPLOYMENT.md), `REMOTE_ADDR` locally; `X-Forwarded-For` is never read.
- **Small screens.** At 320 to 768 px nothing scrolls sideways; every field is 56 px and every button and link at least 44 px tall.

### 8.9 Checkout (`templates/orders/`, `static/css/checkout.css`, `static/js/checkout.js`)

PRD page 12, CHK-01 to CHK-09: `/checkout/`, from `orders.views.checkout`, built from the approved checkout design. S1: on the session cart and session data (`orders.checkout`, `request.session["checkout"]`), no models. Opened by the cart's "Continue to checkout" and the phone bar's "Checkout". An empty cart goes to `/cart/`, and so does everyone while checkout is closed: on production until the Terms, Refund and Shipping policies are published (section 8.15).

**Parts shared by §8.9 to §8.11** (`checkout.css`; the order pages add `orders.css` and `orders.js`):

- **The navy band** (`_band.html`) under the header: the breadcrumb, the title (32 to 56 px) and, on checkout and payment, the **step line** (`_line.html`, `orders.views._line`). From 901 px: five 44 px squares on a 2 px line filled with amber as far as the current step; done squares are amber with a tick, the current one white with an amber ring, the rest outlined. Up to 900 px: a bar in five parts (amber, white, grey) with the step's name and "Step 2 of 5" under it. It follows the step the server has open; the names stay for screen readers.
- **Very large amounts** (a crore or more, `…--long` classes) are smaller on the payment card and the phone's bar, whose button then says only "Pay", and an item's total goes under its text up to 480 px.
- **White panels** on the grey page (`.co-panel`, with `.co-panel__head` and `.co-panel__body`), 1 px line, square corners. Text sizes follow the design: small print, the count badges on pictures and the phone bar's label are 14 px, the smallest size.
- **Fields**: the log in pop-up's floating labels (§8.8), 58 px high here, one under the other, 12 px apart (`.co-fields`).
- **The order summary, item list and price rows** (`_summary_body.html`, `_items_panel.html`, `_totals.html`), **the help card** (`_help_card.html`: "WhatsApp us" only when SiteSettings has the number, and "Contact us") and **the copy button** (`_copy.html`: "Copied" for 1.8 s, or "Not copied" if the browser refuses; hidden without JavaScript).
- **Buttons with an arrow** (`_arrow.html`): a white 34 px square at the right end that moves 4 px on hover.
- **Sticky panels** stop 24 px below the fixed header (`--header-fixed-height`).

**Checkout:**

- **Log in first** (CHK-01, D4): a logged-out visitor sees the order summary and one panel, "Log in or create an account to check out", whose "Log in" and "Create an account" open the log in pop-up (§8.8) with `next=/checkout/` (plain links without JavaScript). There is no step line yet. The cart is kept through log in.
- **Layout**: from 901 px the step cards and, at the right (340 to 440 px, sticky), the summary: a navy head "Your order (5 items)" with "Edit cart", the items (64 px pictures, a square navy quantity badge), the price rows, and three short facts. Up to 900 px: a button at the top, "Order summary ₹x", which opens the same summary (0.45 s; "Hide summary" while open; closed, it is hidden from the keyboard too; without JavaScript it simply shows), then the cards, then a bar fixed at the bottom with "Total" and the open step's main button (it submits that step's form through the `form` attribute; none while the delivery step cannot go on). The page keeps 80 px free at the bottom for the bar.
- **Step cards** (`_steps.html`), opened in turn: a 44 px square with the number (navy when open, amber with a tick when done, outlined when waiting). The open card has a 4 px amber left edge and a soft shadow. A done card shows a one-line summary and "Edit" (a link, `?edit=<step>`, so it works without JavaScript). Later cards show only their titles, in grey.
  1. **Contact**: the account's email (read-only: the order's email is the account's) and the mobile number, with register's rules.
  2. **Delivery address**: `orders.forms.AddressForm`, reusable (the same fields as `accounts.Address`): full name, phone, PIN code (6 digits, not starting with 0), city, house or building, street or area, landmark (optional), and state, a select from `core.states`. Under them: the state decides the GST.
  3. **Delivery**: the charge from `orders.delivery.delivery_quote`, the only place that decides it, in a selected box: "Home delivery to Kochi 682017, Kerala", "Delivered to your address.", ₹1,500 with a "Sample" label and "A sample charge, for review." while it is a sample. Made-to-order items are named in an amber-edged note with "We'll confirm the delivery date after your order." No dates are promised and nothing says "free delivery". A state not served (sample: Lakshadweep, Andaman and Nicobar) shows "We don't deliver to this state yet. Please contact us." with "Change the delivery address"; with delivery charges not set up (outside sample mode) "Delivery charges are not set up yet. Please contact us to complete this order." Neither can go on.
  4. **Billing**: "Billing address is the same as the delivery address", ticked at first; unticked, the address form (hidden while ticked with JavaScript; without it always shown, with "Fill these in only if you untick the box above"). "Add GSTIN for a business invoice" (a row that opens; its plus turns) holds GSTIN (15 characters, the official format and check character, and a real state code) and the business name; each needs the other.
  5. **Review and pay**: "Deliver to" (with the account's email and the full phone, so the customer can check them), "Delivery" and "Bill to" side by side from 1281 px. The items and prices are in the summary. Then the terms box (22 px in a 44 px row, never ticked for the customer, each policy a link opening in a new tab) and "Pay ₹x" (amber, full width, 60 px).
- **The price rows**: Products (N), the coupon (green), Delivery (the amount with "Sample", or "After your address" until the address is known), CGST and SGST for Kerala or IGST for any other state, a 2 px line, Total including GST (30 px; "Total before delivery" until the address is known), then "GST is included in the prices above (place of supply: <state>)." Every figure comes from the server: `cart.views.summary` (the coupon split from `cart.coupons`) with the delivery state as the place of supply and the delivery line from `orders.delivery.delivery_tax_line` (DATA_MODEL "Delivery GST (placeholder)"), all through `core.tax.calculate_gst`. Before the address it shows Kerala's split, with "Worked out again for your delivery state." Changing the cart or the address sends the customer back to the delivery step (and the terms box).
- **Without JavaScript** each step is a form that posts to `/checkout/` and the page reloads at the next step (`#step-<name>`); errors show "There's a problem" at the top of the step and under each field. **With JavaScript** (`static/js/checkout.js`) a step is sent in the background; the server answers with the step line, the cards, the summary and the bar as HTML. The cards on the page are kept and updated one by one, so one closes while the next opens (`grid-template-rows`, 0.55 s). Focus goes to the error summary or the open card's heading at once; the page scrolls there only after the card above has closed (600 ms). If anything fails, the form is sent normally.
- **Payment** (PRD section 5.5). S1, while `SHOW_SAMPLE_CONTENT` is True: "Pay ₹x" goes to `/checkout/pay/`: the same band with every step done but "Pay"; an amber-edged strip, "Sample payment. No money is taken."; the panel "Choose how to pay" with four tiles (UPI, card, netbanking, wallet; plain radio buttons; two by two from 1101 px), "Pay ₹x (sample)" and "Payment failed (sample)"; and the navy amount card (amount, GST included, small pictures, the price rows and "Delivering to" with "Change"), sticky at the right, first on phones. Pay places a sample order, empties the cart (CHK-09: once paid) and opens the confirmation. Failed shows the same page with "Your payment didn't go through." under the buttons, the cart kept and the terms still agreed, so the customer can try again (PAY-08); going back to the review step shows it there too. The tile chosen is kept only for the sample order ("Paid by UPI (sample)"). With `SHOW_SAMPLE_CONTENT` False, "Pay" is disabled with "Online payment is being set up." under it. **S3**: the review step calls `orders.services.create_order(...)` (CHK-08) and goes to `/checkout/pay/<order-uuid>/`, which opens Razorpay; the order is paid only when Razorpay confirms it server to server (PAY-03), and Razorpay reports the way it was paid. The places are marked in `orders/views.py`.
- **Private**: noindex, `Cache-Control: no-store` and a CSRF token on every form, here and on §8.10 and §8.11.

### 8.10 Order confirmation and order page (`templates/orders/order.html`, `_placed.html`, `_tracked.html`, `static/css/orders.css`)

`/order/<uuid>/?t=<signed token>`, from `orders.views.order`. Order numbers are never in URLs: each order has a UUID, and the token is that UUID signed with `django.core.signing` (`orders.links`), valid for 30 days. A missing, changed, expired or other order's token, or an unknown order, gets one 404 page: "This order link has expired or isn't right", with "Track your order". **The signed-in owner of an order needs no token** (`orders.views._open_order`); everyone else does, and gets that same 404, so it never shows whether the order exists.

**The order page** is the same for every status, from "View order" in the order history and from a saved link: the band with the amber bar and a picture (section 8.17), "Order details", and the breadcrumb through Order history for the signed-in owner; then the tracking page's panels (section 8.11) with more in them: the status with one sentence, the progress line with the real dates (a cancelled order has no line, only the date it was cancelled), the shipment, the items, the addresses with billing and GSTIN, and the total with the GST rows, marked "Paid" or "Payment pending". A pending order says "Payment is pending. We'll confirm your order once we receive your payment." and has no payment button until S3 (PRD PAY-12).

**The confirmation** replaces it once, straight after checkout: the payment step puts the order's UUID in the session (`JUST_PLACED` in `orders/views.py`), and the first page view takes it out. A reload, a saved link and the order history always show the order page. Its parts:

- **The hero**, navy, full width: an amber square with a tick; "Order placed"; "Thank you, <first name>. Your order is placed." (34 to 60 px); the order number in a white box with "Copy"; "We've sent the details to <email>." (sample: "Sample: no email was sent"); "Track your order" (amber) and "Continue shopping" (outlined). Beside it the living room picture, with an amber bar at its corner; on phones it comes first, 16:9.
- **"What happens next"**: five steps across the page from 1101 px, three to a row down to 901 px, and down a line on phones (the timeline rule in section 12): Order placed (with its date and time, "23 Dec 2026, 5:37 pm"), Confirmed, In production (or "Being prepared"), Dispatched, Delivered. The words are short and factual: no times, calls or installation are promised.
- **Panels**: the items; the payment ("Paid", the price rows with "Total paid"); "Delivering to" with the billing address and GSTIN under it (phones partly hidden: `+91 98•••••210`); and the help card.
- **Sample orders** (S1, `orders.sample`): placed through the sample checkout, kept in the session (the newest 20), numbered like real ones with "SAMPLE-" in front, such as `SAMPLE-ORD/26-27/00001` (core.numbering's format and financial year), counted in Redis, never in `NumberSequence`, so they can never clash with real numbers. A sample order's link works only in the browser that placed it.

### 8.11 Track your order (`templates/orders/track.html`, `_track_hero.html`, `_tracked.html`)

`/track/`, from `orders.views.track`, linked from the footer's Shop column and the cart's help panel. Order status for customers comes from here (PRD pages 18 to 22 are not in scope for now).

- **The hero** (`_track_hero.html`): the showroom picture behind a navy shade, settling slowly (1.6 s; plain navy without a picture), "Track your order" (38 to 72 px) and the form in a white bar: "Order number" (as the customer sees it; spaces and capitals don't matter), "Phone or email" and "Track" (amber); one under the other on phones. A wrong number, phone or email all get "We couldn't find an order with those details." in a red-edged panel under the hero. 5 failed tries per IP address in 15 minutes (`accounts.ratelimit`, X-Real-IP behind Nginx, never X-Forwarded-For), then "Too many tries. Please wait 15 minutes and try again." A match goes to the order's status page by its signed link (`view=status`), so the phone is never in the address bar. That page has the same hero, with the order number filled in but never the phone or email.
- **The status panel**: the number and date, the status large (32 to 52 px), one sentence and an amber label (`orders.status.headline`), then the progress line: 46 px squares on a 4 px line filled with amber as far as the order is (across; down the page on phones). Done steps are amber with a tick; the current one is navy with an amber dot and an amber ring, no tick (`aria-current="step"`); Delivered, the last, is ticked. Steps (ORD-01): Order placed; Confirmed; Processing, shown as "In production" for an order with made-to-order items and "Being prepared" otherwise; Dispatched; Delivered, each with its date and time in India ("23 Dec 2026, 5:37 pm", the `short_time` filter). There is no "Out for delivery". A cancelled order shows "Cancelled" with a red label and only the steps it reached.
- **Panels**: Shipment ("You'll see the courier and tracking number here once it's dispatched.", then the courier, the tracking number with "Copy" and the date); the items; "Delivering to" with the phone partly hidden; the order total; and the help card (`/contact/?order=<number>`).
- **Sample orders for review** (sample mode only): `SAMPLE-ORD/26-27/09001` (in production, phone 98765 43210), `09002` (dispatched with "Sample Courier" and a sample tracking number, 98123 45678) and `09003` (delivered, 99001 12233), listed in `/ui/`; and orders placed through the sample checkout. Courier names appear only in sample data.

### 8.12 Home interior (`templates/content/`, `static/css/interiors.css`, `static/js/interiors.js`)

PRD pages 4 and 5: `/home-interior/` and `/home-interior/<room>/` (kitchen, bedroom, dining, living-room; others are a 404), from the approved design in `design/interiors-reference/`. Data: `content/interiors.py` until S2 (RoomPage, RoomPhoto). The wording names no services, areas, prices, projects or timelines; the client still has to approve it.

- **Home interior:** banner; room bar; "Choose a room"; "How it works" (hidden until the client's steps are filled in); the 3D band; the enquiry; Visit our showroom (section 8.3) with its own line and "Contact us".
- **Room:** banner; photos; "About QNC kitchens" and "Watch the video" (each hidden until the client supplies it); the 3D band; the enquiry with the room chosen; "Other rooms".
- **Banner, Home interior:** a full-width picture with the breadcrumb, `h1`, one line and two buttons. The shade behind the text is at least 78% `--color-deep`, so the text can be read over any picture; keep that when changing it. Phones have their own picture, clear above the text.
- **Room bar:** white, over the banner's lower edge: four rooms in a row from 1181 px, two by two from 901 px, and a row that swipes sideways on phones.
- **"Choose a room":** a wide picture (8 of 12 columns) with a white panel over its lower corner and an amber line on top, sides alternating. Phones: the picture edge to edge, the panel over it. "Plan a kitchen in 3D" goes to `/planner/?room=kitchen`, or to the 3D band while the planner is off.
- **Banner, room:** a navy text column (5 parts) and the picture to the screen's right edge (7 parts), with links to the other rooms at the foot. Phones: the picture first.
- **Photos:** one tall picture and three around it; one, two or three pictures fill the same height. Phones: a swipe row with a line for each picture. Tapping a photo opens the product page's picture viewer (section 8.6), from `product.js` and `product.css`.
- **3D band** (`_plan.html`, id `plan`): the shared 3D scene on navy (section 8.1.1), with the room's own link. Planner off: "Opening soon", and the button goes to the enquiry on the same page.
- **"Other rooms":** three pictures with the name on a white corner, and a navy "Shop furniture" tile. Two by two on phones.
- **Sample pictures:** the project's own renders, only while `SHOW_SAMPLE_CONTENT` is True. "Sample picture" labels on the banners, the room pictures and the showroom; a line beside the photos' heading covers the photos. Without them the banners and room panels are plain.
- **Enquiry** (`_enquiry.html`, `_field.html`, `content/forms.py`, id `enquiry`): a navy side panel (WhatsApp, Call and Showroom, each only when site settings have the value; it stays in view beside the card from 1181 px) and a white card on the light panel.
  - Which room? (optional): four picture tiles, a navy frame and an amber tick on the chosen one. Tapping the chosen tile again, or Space, clears it.
  - Then Full name; Mobile number with a "+91" box (register's rule, `+91XXXXXXXXXX`); City or area (optional, 80 characters); Email (optional); the message (optional, 1,000 characters, with a count); consent, never ticked in advance: "I agree that QNC Interior may contact me about this enquiry." with "We use your details only for this enquiry."
  - Fields are 58 px boxes with 16 px text; the label sits inside and moves up small. Errors show under each field and focus goes to the first; they clear once right. The server checks everything again, and what was typed is kept.
  - Spam: a honeypot field that people never see or reach, and limits of 5 accepted enquiries an hour per phone and 20 per IP address (`accounts/ratelimit.py`).
  - **Sample mode (until S2):** the form is checked, but nothing is saved or sent. A label by the button says so, and so does the thank-you with the tick ("Sample: this enquiry was not sent"). With `SHOW_SAMPLE_CONTENT` False there is no form: "Talk to us about your room" with the contact buttons.
- **Phone bar** (`_bar.html`, up to 900 px): "Send an enquiry" and WhatsApp. It shows after the banner and hides while the form is on screen; the floating WhatsApp button is hidden while it shows. Not on a page without a form.

### 8.13 Contact (`templates/content/contact.html`, `_contact_options.html`)

PRD page 25: `/contact/`, from `content.views.contact` and `content/contact.py`. It shares the Home interior styles and script (`interiors.css`, `interiors.js`). In order:

- **Banner:** the Home interior banner (section 8.12) with the living room render, the breadcrumb, "Contact us" and one line, and no buttons. Shorter: from 901 px 58% of the screen height (400 to 544 px); on phones the picture (`slide-1-phone.jpg`) is only above the text and fades into the navy. Without sample pictures it is plain navy.
- **Contact options:** Call, WhatsApp, Email and Get directions, each only when site settings have the value; with none the panel is hidden. Phones and tablets: full-width rows. From 901 px a white panel over the banner's lower edge, two by two, and one row from 1181 px; with fewer than four, the options widen to fill the row.
- **Visit our showroom** (section 8.3), id `visit`, the target of the phone menu's "Showroom" tile. Hidden without an address.
- **Enquiry** (section 8.12), "Send us an enquiry", with `contact_page=True`: no contact list in the side panel (the options are above) and no "Contact us" button. Outside sample mode there is no form until S2: "Online enquiries open soon", with the contact buttons, or "Our contact details will be added here soon." when nothing is filled in.
- **Complaints and customer care** (`_grievance.html`, id `grievance`; the footer's "Grievance officer" link), last on the page, one column and two from 901 px: "Customer care", "Grievance officer", "About the business" (legal name, head office, other branches, website) and "How to make a complaint" (`core.policies.COMPLAINT_STEPS`). All from site settings (`content.contact.grievance`). Blank details are hidden; with sample content a "[Text from QNC]" box names them. On production the officer shows only with a name and a way to reach them, and the section goes when it has nothing.
- **`?order=<number>`** (from the order pages): when it has the format of an order number, the message starts with "About order <number>: " and "Which room?" is left out. Only the format is checked, never whether the order exists, and no order details show. Anything else is ignored.
- **No embedded map:** "Get directions" only, so nothing loads from Google.
- **Structured data:** the breadcrumb, and `FurnitureStore` (name, address, phone, page URL) only while `SHOW_SAMPLE_CONTENT` is False and the name, street, town, PIN code and phone are filled in. No opening hours until S2.

### 8.14 Search results (`templates/catalog/search.html`, `_search_box.html`, `static/css/shop.css`)

PRD page 8: `/shop/search/?q=<words>`, from `catalog.views.search` and `catalog/search.py`. The header's search box sends here at every width and keeps the words. It searches the products that the shop lists, from the sample catalogue or the database (`CATALOGUE_SOURCE`), with the same rules.

- **Matching** (the rules are at the top of `catalog/search.py`): every word must match, in any order, in the name, category, product type, material, colour, finish, size or SKU. Singular and plural are the same, and so are "three seater" and "3 seater". Whole words first, then the start of a word, so "cot" does not find cotton cushions. `OTHER_NAMES` is the one list of other words customers use ("kattil" and "കട്ടിൽ" also find cots and beds); no brand names. The last word of a product type says what the product is, so "table" lists tables first and table lamps lower down. A SKU, or its start, works when it is the whole search; a variant's full SKU opens that variant.
- **Order:** "Best match" (SKU, then what the product is, its name, the rest of its type, other details), then Price low to high, Price high to low and Newest.
- **From the shop listing (section 8.5):** the card, the grid (`_grid.html`), 21 a page, Price, Product type and Discount, chips, the sticky bar and the phone panel. Product type is the categories with results, and one type stays on the search. Filters, sort and page links keep `q`; "Clear all" keeps the search. No Plan in 3D band.
- **States** (always 200):
  - Results: "Results for “navy sofa”". The count is in the bar, once. When filters leave none: "No products match these filters" with "Clear filters".
  - Empty: "Search our products", the box and "Browse by category".
  - Nothing found: "No products found for “…”", the box, "Try one word" (each word that finds something, with its count), and the categories.
  - "Not sure what fits?" is under all of them.
- **The page's own box** is under the heading, so nobody has to open the header's on a phone. From 901 px it shows only when there are no results to list.
- **Limits:** 100 characters (`maxlength`, and cut on the server) and 8 words. The heading shows 60 characters, then "…". The customer's words are escaped everywhere, and only they have `.code`, so one very long word breaks (section 12).
- **Privacy:** `noindex, follow` in every state, with no canonical link, description or structured data. The title is always "Search results | QNC Interior". Search words are never saved or logged.
- **Analytics rule,** for whenever a tool is added: send page addresses without the query string, on every page. A fixed title is not enough, because tools send the full address, and the log in page's `?next=` can hold a search too.
- **Suggestions while typing** are left for S2.
- **GitHub Pages preview:** the empty page with "Search does not work in this preview" in place of the box.

### 8.15 Policy pages (`templates/content/policy.html`, `static/css/policy.css`, `static/js/policy.js`)

PRD page 26: `/privacy-policy/`, `/terms/`, `/refund-policy/`, `/shipping-policy/`, `/warranty/` and `/dark-patterns-certificate/`, one template, from `content.views.policy`. The sections and their text are in `core/policies.py` until the Page model in S2.

- **No invented text.** Each section says what QNC must send, and stays blank until QNC and its lawyer approve the wording. No rule, number of days or fee is ever written as an example.
- **While `SHOW_SAMPLE_CONTENT` is True** every page opens, with a marked "[Text from QNC]" box (`_from_qnc.html`) in place of each missing part, and `noindex` until the page is complete.
- **On production** a page with any part missing, or no "last updated" date, is a 404 and every link to it goes: footer, cart, product page and register form. Templates link only through `policies` from the site context processor (`{% if policies.terms %}`), never with `{% url %}`. Checkout is closed until the Terms, Refund and Shipping policies are published.
- **Layout.** The Contact page's banner, shorter, with the title and one line. Then one column of about 68 characters: "Last updated: …" and a heading for each section, each with its own link (`/terms/#payment`).
- **Contents list** ("On this page"), for a page with four sections or more. Up to 1180 px it is a closed row above the text that opens and closes, and closes again after a choice. From 1181 px it is always open, at the left, and stays in view. Without JavaScript it is simply open.
- **Text** is plain: an empty line starts a paragraph, and lines that start with "- " make a list. The legal name, head office, GSTIN, ways to pay, cost of return shipping and audit details come from site settings, so they are written in one place.
- **Printed:** the legal name, the title, the date and the text only, in black, with no header, footer, banner or contents list.
- **Before launch:** `python manage.py launch_check` lists every part still missing (PRD section 11).

### 8.16 About (`templates/content/about.html`, `static/css/about.css`)

PRD page 2: `/about/`, from `content.views.about`. The sections and their text are in `content/about.py` until the Page model in S2. In order: banner; "Who we are"; "What we make and sell"; "How we work" and "Our team and values"; the 3D band; Visit our showroom; "Business details".

- **No invented text.** Every text is QNC's own. While `SHOW_SAMPLE_CONTENT` is True, `SAMPLE_TEXT` in `content/about.py` stands in for each missing one, with a "Sample text" tag (the "Sample picture" tag's style), and the page has `noindex`. That wording was agreed on 30 December 2026. It never shows on production, never counts as QNC's text and never closes an item in `launch_check`. Blank business details keep the "[Text from QNC]" box. No years, counts, awards, names or promises are ever written as an example.
- **On production** the page is a 404 until the banner line, "Who we are" and "What we make and sell" are filled in. The footer links to it only through `about_url` from the site context processor, which is blank while it is closed. "How we work" and "Our team and values" are hidden while blank.
- **It does not wait for photos.** Without them: the banner is plain navy with the amber line; "Who we are" is large text on a light panel; the ranges and Home interior are link tiles.
- **Banner:** the room page's (section 8.12), with a short amber line under the title. Phones: the picture first.
- **"Who we are":** the Home interior page's wide picture with a white panel over its corner. The panel holds the first paragraph; the rest goes under the picture.
- **"What we make and sell":** the text, the category panels, then Home interior as a wide tile, and "Tell us about your room" to `/home-interior/#enquiry`. The page has no form of its own.
- **"How we work" and "Our team and values":** side by side, or one across the row.
- **3D band:** the Home interior page's (section 8.1.1). With the planner off, its button goes to `/home-interior/#enquiry`.
- **Business details:** the legal name, GSTIN and head office address, only from site settings. A blank one is hidden, and so is the section with none.
- **For search engines:** Organization data only on production, and only with the business name and legal name filled in; blank details are left out. The GSTIN is not in it.

### 8.17 Order history (`templates/orders/history.html`)

PRD page 21: `/accounts/orders/`, from `orders.views.history`, opened from the account menu. Log in required; noindex; never stored by a cache. It lists only the signed-in customer's own orders (ACC-07).

- **The band** (`_band.html` with `accent=True`): breadcrumb, "Order history" and the number of orders. An amber bar sits in its corner; from 901 px a picture fills the right 42% with the bar at its foot. Without a picture it is plain navy with the bar.
- **The list**: newest first by order date, then order number; 10 a page with the shop's pagination (`?page=N`; `get_page`, so a page too high shows the last and one that is not a number the first). "Showing 11–20 of 34 orders" is above the list. The page number is not in the title.
- **A card** (`_history_card.html`, an `<article>` named by the order number, which has the "Copy" button): up to three square pictures, then a "+N" tile; the status badge; "Ordered 23 Dec 2026", and "Dispatched on …" and "Delivered on …" only once they have happened (India's dates; never an expected date); the first two product names and "and N more"; the number of items and the total incl. GST. A product without a picture gets a navy tile with its type's icon (`type-sofas`, `type-steel`, `type-wooden`, `type-kids`, `type-accessories`), or `box` if the product is no longer in the shop.
- **The badge** (`orders.status.BADGES`, section 7.8) always has a colour, an icon and the word: Pending payment (note), Confirmed (neutral), In production or Being prepared (amber), Dispatched (navy), Delivered (success), Cancelled (error).
- **The progress line** (`.co-dots`), for orders that are not delivered or cancelled: the tracking page's line, small, across at every width and standing still, with "Step 3 of 5: In production" under it.
- **One button** on every card, whatever its status: "View order" (navy, 44 px), to the order page (section 8.10), without a token because the owner is signed in. The card itself is not a link. "Complete payment" comes in S3, when an order can be paid on its own (PRD PAY-12).
- **Widths**: up to 599 px the button is full width; from 1024 px the pictures are at the left (two by two, a single one large), the details in the middle, the status and button at the right.
- **No orders**: "You have no orders yet", "Start shopping" and "Track an order".

S1 lists 24 sample orders of the signed-in customer's own (`orders.sample.HISTORY`, in every status, 1 to 6 lines) and the sample orders they placed in this visit, only while `SHOW_SAMPLE_CONTENT` is True. The three samples for tracking belong to invented customers and are not listed. On production the page is always empty until S3.

## 9. Content rules

- Do not invent reviews, ratings, customer numbers, warranties or awards. The one place for reviews and stars is "What our customers say" (section 8.4): real reviews given with the customer's permission, or sample reviews that carry a visible "Sample" tag and never reach production (`SHOW_SAMPLE_CONTENT`).
- Do not promise delivery times or free delivery unless the client gives the rule.
- Sample content until S2 lives in one Python file per page, such as `core/home_sample.py`, marked as sample data in the code and not on the page (except sample reviews, which are marked on the page). Never write sample products, prices, offers or picture paths into a template. None of it shows while `SHOW_SAMPLE_CONTENT` is False; `core/tests/test_no_samples.py` opens every page that way and fails on any sample label, price, offer or picture, or an empty picture box.
- **Sample pictures are our own renders, not QNC's products or projects, so they never show on production.** `core.home_sample.picture` is the one function that gives them, and it gives nothing while `SHOW_SAMPLE_CONTENT` is False. Every page must work without its pictures: plain navy, a simpler layout or a hidden section, never an empty grey box. `launch_check` lists each place that needs a real photo, by page (`core.launch.picture_slots`); add a new page's places there.
- A section with no data disappears completely, heading included. The exceptions on the home page are "Plan your space in 3D" and the help section, which always show.
- Placeholder pages use `pages/coming_soon.html` ("This page is being prepared."), with `noindex`, until each page is built.
- Store URLs never start with `/planner/` or `/api/planner/`. These belong to the planner.
- Shop category slugs can never be `search` (DATA_MODEL section 4). Product pages are at `/product/<slug>/`, outside the shop path.

## 10. For the 3D editor page (Akhil)

The planner's editor page extends `base_fullscreen.html`. It has the slim header, no footer, and the same blocks as `base.html`: `title`, `meta`, `extra_head`, `content` and `extra_scripts`.

**Colour variables.** These come from `static/css/tokens.css`, which is already loaded:

- `var(--color-navy)` #223A52, `var(--color-deep)` #1A2E42
- `var(--color-amber)` #FFAF22, `var(--color-amber-hover)` #FFC04D
- `var(--color-ink)` #16283A
- `var(--color-muted)` #5B6875
- `var(--color-panel)` #EEF1F4
- `var(--color-line)` #D3DAE1
- `var(--color-white)`
- `var(--color-success)` #1E7A46
- `var(--color-error)` #B3261E

Amber is never text on white. Use it as a background with navy text, or as an accent on navy.

**Font.** `font-family: var(--font-sans)` (Archivo) is already set on `body`, so you inherit it. For headings, use `font-stretch: var(--heading-stretch)` and `font-weight: var(--heading-weight)`. For a canvas label drawn in JavaScript, use `getComputedStyle(document.body).fontFamily`.

**Buttons.** `class="btn btn--primary"`, `btn--dark` and `btn--secondary` (section 7.1) work in the editor too.

**Header height.** `var(--header-slim-height)` is 3.5 rem (56 px). The slim header is exactly that high, and it does not shrink or stay fixed: the fixed, shrinking header is only on pages that extend `base.html`. The other header variables (`--header-height`, `--header-space`, `--header-small-height`, `--header-fixed-height`) belong to that header; do not use them in the editor.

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

## 11. Checks for every new page

- It keeps the responsive rules (section 12) from 320 px, switches layout at 901 px, and passes `tools/layout_check.py` once added to its `Pages`.
- All text pairs come from section 3, and every control is usable by keyboard with a visible outline.
- It reuses the components in section 7 instead of copying their markup.
- Every picture has `width`, `height`, `srcset` and `sizes`; only the first large one loads first.
- Any motion keeps to section 13.
- It has one `h1`, sentence case everywhere, and no invented claims.
- Every id is unique on the page, including in repeated partials.
- Run the tests and ruff before handing it over.

## 12. Responsive rules

For every page, from 320 px, with normal text and with large text (root font size 125%).

- **Give every part a place.** Next to a fixed-width column (a marker, an icon, a picture), every child of a grid has its own column: the marker `grid-column: 1`, all others `grid-column: 2`, including any added later (`.step > * { grid-column: 2; }`). Never leave text to automatic placement. A marker beside several rows uses `grid-row: 1 / -1`, which needs the rows written out (`grid-template-rows`); see `.co-next__step` in `orders.css`.
- **Let text shrink.** Columns are `minmax(0, 1fr)`, never a bare `1fr`. Text inside a flex or grid row has `min-width: 0`.
- **No fixed sizes that cannot shrink below 320 px**: no `min-width` on the page, and no box wider than about 280 px without `max-width: 100%`. Rows of buttons and figures may wrap (`flex-wrap: wrap`).
- **`white-space: nowrap` only for short text** (an amount, a one-word label), never for names, addresses or sentences.
- **Words never break in the middle.** Headings, buttons, menu links, room tiles and card titles have `overflow-wrap: normal; word-break: normal; hyphens: manual` (`base.css`). A word that doesn't fit means the text is too big or the box too narrow: change those. Size a very large title from its own column with `container-type: inline-size` and `cqi`, as the room title does (`clamp(48px, 19cqi, 120px)`), and never join words with `&nbsp;` in a heading.
- **Only long codes may break anywhere:** order and tracking numbers, emails, GSTIN, SKUs, coupon codes and links, and the customer's own words on the search page. They have the class `.code` (or `.cart-line__sku`, `.coupon__code`, `.co-number`), on the code itself and not on a box of other text. No other rule uses `overflow-wrap: anywhere` or `break-word`.
- **Large text needs container queries.** Media queries don't see the page's text size; `@container` widths in `rem` do. Where large text leaves no room for a word, the row stacks (checkout steps, delivery option, room bar).
- **No `100vw`** for widths. A negative margin is only `calc(-1 * var(--page-gutter))`, to take a picture or bar to the screen's edge.
- **`position: absolute` never covers text or a control** at any width. Leave room for it (padding), or place it in the grid.
- **Sizes:** text at least 14 px, field text at least 16 px (phones zoom in otherwise), and tap targets at least 44 × 44 px (`--tap-size`). A small link may keep its look and get the area from `::before` or `::after` with `position: absolute; inset: …`. Links inside a sentence are the exception. So is the header from 1100 px, where seven menu links, their arrows and the icons share one row: each is at least 24 px wide (WCAG 2.2, 2.5.8) and 44 px high.
- **Between breakpoints:** a layout works at every width, not only the ones tested. Base styles are for phones; a `max-width` rule and the `min-width` rule that follows it leave no gap (`56.25em` and `56.3125em`).

**The slider's check.** `tools/slider_check.py` tries the banner slider in a real browser: dragging with the mouse and a finger, the clock, keys, reduced motion, and the phone and tablet layout with both text sizes. Run it by hand after any change to the slider; it must end with "0 failed".

**The check.** `tools/layout_check.py` opens every page and state in a browser at 320, 360, 375, 390, 412, 430, 768, 1100, 1181, 1240, 1280, 1440, 1680 and 1920 px, with both text sizes, and measures these rules, including any word cut in two (finding f). It takes about two minutes. It takes no pictures. **Run it before merging any UI change**, and merge only with 0 findings. Run it by hand after changing a template or CSS file, and add each new page to its `Pages`:

```powershell
.venv\Scripts\python tools\layout_check.py               # every page
.venv\Scripts\python tools\layout_check.py --page Track  # only pages with "Track" in their name
```

## 13. Motion

One set of rules for the whole site, in `static/css/motion.css` and `static/js/motion.js`, which `templates/base.html` loads on every page. No library. **Don't write motion for one page**: add the part's selector to a list in `motion.js`.

| Effect | What it does |
|---|---|
| Fade-up | A section, or a card in a group, fades in and rises 20 px (0.8 s, ease-out) the first time it comes into view (8% above the bottom edge). Cards in one row follow each other by 0.07 s, six at most; any more come with the sixth. In a row that slides sideways every card comes with the first, so none is ever swiped in blank. |
| Slow zoom | A large picture grows once from 100% to 106% (10 s) from the first time it is seen, cut off by its box. |
| Hover zoom | A picture that is a link, or that opens full screen, grows to 104% (0.5 s) under a pointer that can hover. It uses the `scale` property, so it adds to the slow zoom. |

**Nothing else:** nothing slides from the sides, turns, bounces, or follows the scroll, but for the four exceptions below. Two parts keep their own motion: the banner slider (section 8.0) and the 3D scene (section 8.1.1), whose words only fade.

**Where:**

| Pages | What moves |
|---|---|
| Home; Home interior and its rooms; About; Contact | Sections and cards fade up; large pictures zoom slowly. Not the enquiry form, only the panel beside it |
| Shop listing and search | The product cards fade up when the page is opened, not when filters, sort or page change (any parameter but `q`, or coming from the same category or from `/shop/`) |
| Product page | Only what is under the product: "You may also like" and "Not sure what fits?" |
| Order history | The cards fade up when the page is first opened, not when its page number changes (`?page`, or coming from another of its pages); the banner picture zooms slowly. Its small progress lines stand still |
| Policy pages, order placed, order page, tracking | The banner picture's slow zoom |
| Cart, checkout, payment, log in, register, password reset, order link not valid, 404, coming soon | Nothing: they have no banner picture. The 500 page has no scripts at all |

**Four exceptions.** These are controls and status signals, not page motion. They are in `motion.css` too, and nothing on the page waits for them:

| Where | What it does |
|---|---|
| Home, the two opening panels | From 700 px, with a mouse or other pointer that hovers: the panel pointed at, or with keyboard focus, widens from 50% to 55% (0.7 s). Only `translate` moves: the box slides over while its picture slides back, so only the edge moves and the layout never does |
| Phone bottom bars (cart, buy, enquiry) | Slide up when they appear (0.2 s), like the drawer. They go at once |
| Order placed | The tick draws itself once (0.5 s, its line's `stroke-dashoffset`). The number, words and buttons show immediately |
| Tracking and order status | The progress line fills once to the current step (1 s) when it is seen; the steps, names and dates show immediately. The current step's ring pulses gently (1.4 s each way) |

**Rules:**

- **What is on the screen when the page opens is never hidden**, not even for a moment. `motion.js` measures first and marks only parts below the screen. Until the visitor scrolls, taps or presses a key, a part that comes into view (a link to `#enquiry`, Back, a reload half way down) shows at once, and so does a part that a jump down the page has passed.
- **Never a form, a price, a total, a button, an error or a message by itself.** The cart, checkout, order and account pages (`LIGHT` in `motion.js`; not the order history) never fade anything, and their steps and labels change at once.
- **Without JavaScript or with reduced motion** everything shows and nothing moves. Hiding and moving rules need `@media screen and (prefers-reduced-motion: no-preference)` and `.motion` on `<html>`, which only the script adds, and removes again if anything fails.
- **Only `opacity` and `transform`** (and `scale` and `translate`, which are parts of it), so nothing on the page shifts. Besides the tick's line, the one exception is the header logo's width (0.25 s) when the fixed header changes size; the header is fixed, so nothing else moves.
- **One IntersectionObserver** watches the page, and lets each part go once seen: nothing plays twice.
- `/ui/` and the 3D editor page leave the script out (`{% block motion_script %}`).

**Opening and closing** is not page motion and keeps its short transitions (`--motion-fast` 0.16 s, `--motion-medium` 0.22 s, 0 with reduced motion): the menu, drawer, search row, filter panel, the arrows of lists that open, and the product gallery, picture viewer and card sliders.

**The motion check.** `tools/motion_check.py` tries these rules in a real browser. Run it by hand after changing `motion.js` or `motion.css`; it must end with "0 failed".
