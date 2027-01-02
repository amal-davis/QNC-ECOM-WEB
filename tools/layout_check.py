r"""Layout check of every page from phone to wide desktop widths: measurements only, no pictures.

Run by hand from the project folder, with Docker's MySQL and Redis running (docs/DESIGN.md
"Responsive rules"). Not part of the test suite:

    .venv\Scripts\pip install -r requirements-dev.txt
    .venv\Scripts\python -m playwright install --only-shell chromium
    .venv\Scripts\python tools\layout_check.py [--page TEXT] [--width 360]

It makes its own test database (test_layout_check, deleted at the end) and keeps its cache in
memory, so the local data is never read or changed; starts Django's test server with sample content
on; opens every page and state; and measures each at 320 to 1920 px, with normal text and with
the root font size at 125%. It prints a table and the details of each finding, and exits
with 1 if there are any. The browser is always closed at the end. It never takes a screenshot.

What it looks for:
  a  the page is wider than the screen (measured with the page's overflow-x: clip off)
  b  an element whose content is wider than its box, or the held 3D scene not
     fitting between the header and the bottom of the screen
  c  a text box under 80 px wide with more than 12 characters
  d  buttons, links or fields that overlap each other
  e  tap targets under 44 x 44 px, text under 14 px, and field text under 16 px
  f  a word cut in two: part of it on one line and the rest on the next, in a heading, button,
     menu link, room tile or card title (HEADINGS). Long codes (.code) may break

On every page the header is measured twice more, full size and in one row, as a logged-in
customer with 99 items in the cart sees it: that is the widest it gets.

What it leaves out on purpose: rows meant to be swiped (SWIPE); pictures cropped by their
frame; text for screen readers only; links inside a sentence, which are as tall as their
line (as in WCAG 2.5.8); and controls behind an open dialog or fixed bar. The header from
1100 px has no room for 44 px wide menu links, arrows and icons: there they must be at least
24 px wide (WCAG 2.5.8) and still 44 px high.
"""

import argparse
import dataclasses
import os
import re
import sys
import time
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path
from unittest import mock

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.test"  # its own cache, never Redis
os.environ["DB_NAME"] = "layout_check"  # so the test database is test_layout_check
# Playwright runs an event loop in this thread. The database is only used here before the
# browser starts and after it closes; the pages are served from another thread.
os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.staticfiles.handlers import StaticFilesHandler  # noqa: E402
from django.core.servers.basehttp import WSGIServer  # noqa: E402
from django.db import connection, connections  # noqa: E402
from django.template.loader import render_to_string  # noqa: E402
from django.test import Client, override_settings  # noqa: E402
from django.test.testcases import LiveServerThread  # noqa: E402
from django.test.utils import setup_test_environment, teardown_test_environment  # noqa: E402
from django.utils import timezone  # noqa: E402

WIDTHS = [320, 360, 375, 390, 412, 430, 768, 1100, 1181, 1240, 1280, 1440, 1680, 1920]
TEXT_SIZES = ["100%", "125%"]
HEIGHT = 800
CHECKS = "abcdef"
# Several browsers ask for many files at once. Django's server lets ten wait and Windows refuses
# the rest, so a page would miss a stylesheet or a script. The other browser checks use this too.
WSGIServer.request_queue_size = 200
BROWSERS = 8  # at the same time; about 200 MB each
# Rows meant to be swiped sideways, and moving tracks. Their own width is not a finding; what
# is inside them is still checked.
SWIPE = [
    ".rail",
    ".shop-chips ul",
    ".gallery__slides",
    ".thumbs__list",
    ".viewer__track",
    ".viewer__stage",
    ".in-gallery",
    ".in-bar-rooms ul",
    ".reviews__track",
]

# Headings and display text: a word in these never breaks (docs/DESIGN.md "Responsive rules").
HEADINGS = [
    "h1, h2, h3, h4, legend, summary, button, .btn, .text-link, nav a, .drawer a",
    ".tile, .night-tile, .product-card__name, .cart-line__name, .co-item__name, .co-status__name",
    ".in-bar-rooms a, .in-tile__name, .in-more__grid a",
]

MEASURE = r"""
({width, swipe, headings, within}) => {
  const found = [];
  // Measure everything settled, never part way through a movement.
  // Finishing the slider's clock would open the next slide.
  for (const a of document.getAnimations()) {
    if (a.animationName === "slide-fill") continue;
    try { a.finish(); } catch { /* one that never ends */ }
  }
  const round = (n) => Math.round(n * 10) / 10;
  const name = (el) => {
    const cls = typeof el.className === "string" ? el.className : el.getAttribute("class") || "";
    const own = cls.split(/\s+/).filter((c) => c && !/^(is|js|has)-/.test(c)).slice(0, 2);
    let label = el.tagName.toLowerCase() + own.map((c) => "." + c).join("");
    if (!own.length && el.parentElement && el !== document.body) {
      const p = el.parentElement.closest("[class]");
      const first = p && (p.getAttribute("class") || "").split(/\s+/)[0];
      if (first) label = "." + first + " " + label;
    }
    if (el.name) label += "[" + el.name + "]";
    return label;
  };
  const say = (check, el, text) => found.push({check, el: name(el), text});
  const swipeRows = swipe.join(",");
  // within: measure only this part (the header).
  const modal = within ? null : document.querySelector("dialog[open]");
  const root = within ? document.querySelector(within) : modal || document.body;

  // The page's overflow-x: clip would hide a page that is too wide.
  const style = document.createElement("style");
  style.textContent = "html, body { overflow-x: visible !important; }";
  document.head.append(style);
  const pageWidth = document.documentElement.scrollWidth;

  const all = [root, ...root.querySelectorAll("*")].filter((el) => {
    if (el.closest("script, style, template, noscript, option")) return false;
    return el.checkVisibility({visibilityProperty: true, opacityProperty: false});
  });
  const styles = new Map(all.map((el) => [el, getComputedStyle(el)]));
  const css = (el) => styles.get(el) || getComputedStyle(el);
  // Text for screen readers only: the helper class, or a label clipped to 1 px on phones.
  const tiny = new Set(all.filter((el) => el.matches(".visually-hidden, .skip-link, .in-trap") ||
    (css(el).position === "absolute" && css(el).overflowX === "hidden" && el.offsetWidth <= 1)));
  const hiddenText = (el) => {
    for (let p = el; p; p = p.parentElement) if (tiny.has(p)) return true;
    return false;
  };
  const fixedBox = (el) => {
    for (let p = el; p && p !== document.documentElement; p = p.parentElement) {
      if (p.matches(".account-menu__panel")) return p; // an open menu covers what is under it
      const position = css(p).position;
      if (position === "fixed" || position === "sticky") return p;
    }
    return null;
  };
  // The part of a box that is not cut off by a clipping or scrolling parent.
  const visibleBox = (el, box) => {
    let {left, top, right, bottom} = box;
    for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
      const s = css(p);
      if (s.overflowX === "visible" && s.overflowY === "visible") continue;
      const b = p.getBoundingClientRect();
      left = Math.max(left, b.left); right = Math.min(right, b.right);
      top = Math.max(top, b.top); bottom = Math.min(bottom, b.bottom);
    }
    return right - left > 1 && bottom - top > 1 ? {left, top, right, bottom} : null;
  };
  const ownText = (el) => [...el.childNodes].filter((n) => n.nodeType === 3)
    .map((n) => n.textContent).join(" ").replace(/\s+/g, " ").trim();

  if (pageWidth > width) {
    const wide = all.filter((el) => {
      const box = el.getBoundingClientRect();
      if (box.right <= width + 1 || hiddenText(el) || el.closest(swipeRows)) return false;
      return visibleBox(el, box) && ![...el.children].some(
        (c) => c.getBoundingClientRect().right >= box.right);
    });
    say("a", wide[0] || document.body, "page " + pageWidth + " px wide");
  }

  for (const el of all) {
    const s = css(el);
    if (hiddenText(el)) continue;
    const svg = el.closest("svg");

    // b: content wider than its box
    if (!svg && el.clientWidth && s.display !== "inline" && !el.matches(swipeRows) &&
        el.scrollWidth > el.clientWidth + 1 && !/^(IMG|INPUT|SELECT|TEXTAREA)$/.test(el.tagName)) {
      // Only text, controls and pictures count, not shadows, badges and other parts placed
      // on purpose over an edge (position: absolute), nor a picture its frame crops.
      const edge = el.getBoundingClientRect().left + el.clientLeft + el.clientWidth + 1;
      const range = document.createRange();
      const past = [el, ...el.querySelectorAll("*")].some((c) => {
        if (hiddenText(c) || c.closest("svg")) return false;
        for (let p = c; p !== el; p = p.parentElement) {
          // A picture or bar that runs to the screen's edge, over the page's own margin.
          if (parseFloat(css(p).marginRight) < 0) return false;
          if (css(p).position === "absolute" || p.matches(swipeRows)) return false;
          // The nearest box that is too small is the one to name.
          if (p !== c && p.clientWidth && css(p).display !== "inline" &&
              p.scrollWidth > p.clientWidth + 1) return false;
        }
        if (c.matches("img, video") && c !== el && css(el).overflowX === "visible") {
          return c.getBoundingClientRect().right > edge;
        }
        if (c.matches("input, select, textarea, button")) {
          return c !== el && c.getBoundingClientRect().right > edge;
        }
        return [...c.childNodes].some((n) => {
          if (n.nodeType !== 3 || !n.textContent.trim()) return false;
          range.selectNodeContents(n);
          return range.getBoundingClientRect().right > edge;
        });
      });
      if (past) say("b", el, el.scrollWidth + " in " + el.clientWidth + " px");
    }

    const text = parseFloat(s.fontSize) ? ownText(el) : ""; // 0 px: for screen readers only
    if (text) {
      // c: squashed text
      let block = el;
      while (css(block).display === "inline" && block.parentElement) block = block.parentElement;
      const space = block.clientWidth -
        parseFloat(css(block).paddingLeft) - parseFloat(css(block).paddingRight);
      if (!svg && text.length > 12 && space > 0 && space < 80) {
        say("c", el, '"' + text.slice(0, 24) + '" in ' + round(space) + " px");
      }
      // e: small text. SVG text is scaled with its drawing.
      let size = parseFloat(s.fontSize);
      if (svg && el.getScreenCTM) size *= Math.hypot(el.getScreenCTM().a, el.getScreenCTM().b);
      if (size < 13.95) say("e", el, "text " + round(size) + " px");
    }
    // f: a word cut in two. A word is one line box; more, on different lines, means it broke.
    // A hyphen, dash or slash is a fair place for a new line.
    if (text && !svg && el.closest(headings) && !el.closest(".code")) {
      const range = document.createRange();
      for (const n of el.childNodes) {
        if (n.nodeType !== 3) continue;
        for (const word of n.textContent.matchAll(/[^\s\u00a0\u200b\-\u2013\u2014\/]+/g)) {
          range.setStart(n, word.index);
          range.setEnd(n, word.index + word[0].length);
          const lines = [...range.getClientRects()].filter((r) => r.width > 0.5);
          if (lines.some((r) => Math.abs(r.top - lines[0].top) > r.height / 2)) {
            say("f", el, '"' + word[0] + '" cut in two');
          }
        }
      }
    }
    if (el.matches("input:not([type=checkbox], [type=radio], [type=range]), select, textarea") &&
        parseFloat(s.fontSize) < 16) say("e", el, "field text " + s.fontSize);
  }

  // The controls, each with the boxes it can be tapped in.
  const controls = all.filter((el) => el.matches(
    "a[href], button, input:not([type=hidden]), select, textarea, summary, [role=button]") &&
    !hiddenText(el) && css(el).pointerEvents !== "none" && !el.closest("[inert]") &&
    !(el.matches("a") && el.getAttribute("aria-hidden") === "true"));
  const pseudo = (el) => ["::before", "::after"].map((p) => getComputedStyle(el, p))
    .filter((p) => p.content !== "none" && p.position === "absolute" && p.pointerEvents !== "none")
    .map((p) => [parseFloat(p.width) || 0, parseFloat(p.height) || 0]);
  for (const el of controls) {
    const box = el.getBoundingClientRect();
    if (!box.width || !box.height) continue;
    // A link in a sentence: other text beside it in the same line of text.
    if (el.tagName === "A" && css(el).display === "inline") {
      let block = el.parentElement;
      while (css(block).display === "inline") block = block.parentElement;
      const links = [...block.querySelectorAll("a")].map((a) => a.textContent).join("");
      const letters = (t) => t.replace(/[\s,.|·&]+/g, "").length;
      if (letters(block.textContent) > letters(links)) continue;
    }
    let w = box.width, h = box.height;
    for (const [pw, ph] of pseudo(el)) { w = Math.max(w, pw); h = Math.max(h, ph); }
    if (el.matches("input")) {
      for (const label of el.labels || []) {
        const b = label.getBoundingClientRect();
        const left = Math.min(b.left, box.left), right = Math.max(b.right, box.right);
        const top = Math.min(b.top, box.top), bottom = Math.max(b.bottom, box.bottom);
        w = Math.max(w, right - left); h = Math.max(h, bottom - top);
      }
    }
    const narrow = width >= 1100 && !modal && el.closest(".site-header__bar") &&
      !el.closest(".account-menu"); // 24 px: above
    const least = narrow ? 23.9 : 43.9;
    if (w < least || h < 43.9) say("e", el, "tap area " + round(w) + " x " + round(h) + " px");
  }

  // d: overlapping controls. Lines of a link are separate boxes. Controls under a fixed or
  // sticky bar are passed by scrolling, so a bar's controls are compared with each other only.
  // A small button placed on purpose in a wider control's empty part, such as the eye in a
  // password field: not a finding while it covers none of that control's text.
  const inside = (wide, small, box) => {
    if (css(small).position !== "absolute") return false;
    let texts;
    if (wide.matches("input")) {
      const b = wide.getBoundingClientRect(), s = css(wide);
      texts = [{left: b.left, right: b.right - parseFloat(s.paddingRight)}];
    } else {
      const range = document.createRange();
      const words = document.createTreeWalker(wide, NodeFilter.SHOW_TEXT);
      texts = [];
      while (words.nextNode()) {
        range.selectNodeContents(words.currentNode);
        texts.push(...[...range.getClientRects()].filter((t) => t.width > 1));
      }
    }
    return !texts.some((t) => t.right > box.left + 1 && t.left < box.right - 1);
  };
  const boxes = controls.map((el) => ({
    el, bar: fixedBox(el),
    rects: [...el.getClientRects()].map((r) => visibleBox(el, r)).filter(Boolean),
  }));
  for (let i = 0; i < boxes.length; i++) {
    for (let j = i + 1; j < boxes.length; j++) {
      const one = boxes[i], two = boxes[j];
      if (one.bar !== two.bar || one.el.contains(two.el) || two.el.contains(one.el)) continue;
      for (const p of one.rects) for (const q of two.rects) {
        const x = Math.min(p.right, q.right) - Math.max(p.left, q.left);
        const y = Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top);
        if (x > 1 && y > 1 && !inside(one.el, two.el, q) && !inside(two.el, one.el, p)) {
          say("d", one.el, "over " + name(two.el) + " by " + round(x) + " x " + round(y) + " px");
        }
      }
    }
  }
  style.remove();
  return found;
}
"""

# Puts the server's own cart link and account menu, of a logged-in customer with 99 items, in the
# page's header, in its full or its one-row size. False on a page without that header.
HEADER_CART = """({cart, account, small}) => {
  const header = document.querySelector(".site-header--fixed");
  if (!header) return false;
  const links = [".site-header__cart", ".account-menu"];
  window.qncHeader ||= {
    links: links.map((link) => header.querySelector(link)),
    small: header.classList.contains("is-small"),
  };
  [cart, account].forEach((html, n) => { header.querySelector(links[n]).outerHTML = html; });
  header.classList.toggle("is-small", small);
  return true;
}"""
# Opens the account menu if it is closed (it closes when the screen passes 900 px), in the full or
# the one-row header. False if it did not open.
OPEN_MENU = """(small) => {
  const header = document.querySelector(".site-header--fixed");
  if (header) header.classList.toggle("is-small", small);
  const button = document.querySelector("[data-account-toggle]");
  if (button.getAttribute("aria-expanded") !== "true") button.click();
  return document.querySelector("[data-account-panel]").checkVisibility();
}"""
# Puts the page's own links and size back.
HEADER_BACK = """() => {
  const header = document.querySelector(".site-header--fixed");
  for (const link of window.qncHeader.links) {
    header.querySelector("." + link.classList[0]).replaceWith(link);
  }
  header.classList.toggle("is-small", window.qncHeader.small);
  window.qncHeader = null;
}"""

SCROLL_THROUGH = """async () => {
  for (let y = 0; y < document.body.scrollHeight; y += 500) {
    window.scrollTo(0, y);
    await new Promise((done) => setTimeout(done, 120));
  }
  window.scrollTo(0, 0);
  await new Promise((done) => setTimeout(done, 1200));
}"""

# Scrolls to the middle of one stage of the page's 3D scene, as plan-scene.js works it out, and
# waits until the scene shows it. Run again at every width, because the scene's length changes.
# The thresholds are 0.24, 0.46 and 0.68.
SCENE_STAGE = """async (number) => {
  const scene = document.querySelector("[data-scene]");
  const inner = scene.querySelector(".scene__inner");
  const stage = scene.querySelector(".scene__stage");
  const held = matchMedia("(min-width: 56.3125em) and (min-height: 42.5em)").matches;
  const middle = [0.12, 0.35, 0.57, 0.84][number - 1];
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  for (let turn = 0; turn < 40; turn++) {
    const top = parseFloat(getComputedStyle(inner).top) || 0;
    const box = scene.getBoundingClientRect();
    const start = held ? box.top + scrollY - top
      : stage.getBoundingClientRect().top + scrollY - innerHeight * 0.8;
    const length = held ? box.height - innerHeight + top : innerHeight * 0.62;
    scrollTo({top: start + length * middle, behavior: "instant"});
    await wait(60);
    const total = scene.querySelector(".scene__estimate [data-scene-total]");
    if (turn > 1 && scene.dataset.step === String(number) &&
        total.textContent === total.getAttribute("data-stage-" + number)) {
      if (!held) return "";
      // All of the held part is on the screen, under the header.
      const parts = [...inner.children].map((el) => el.getBoundingClientRect());
      const card = scene.querySelector(".scene__estimate").getBoundingClientRect();
      // At stage 1 the estimate has not come in yet.
      const low = Math.max(number > 1 ? card.bottom : 0, ...parts.map((b) => b.bottom));
      const high = Math.min(...parts.map((b) => b.top));
      return low > innerHeight + 1 || high < top - 1
        ? "held scene from " + Math.round(high) + " to " + Math.round(low) + " px, screen from " +
          top + " to " + innerHeight : "";
    }
  }
  throw new Error("3D scene: stage " + number + " did not show, but " + scene.dataset.step);
}"""

ADDRESS = {
    "name": "Anantha Padmanabhan Venkateswaran",
    "phone": "98765 43210",
    "pincode": "682017",
    "line1": "Flat 12/406, Sree Padmanabha Nilayam Apartments",
    "line2": "Kaloor Kadavanthra Road",
    "landmark": "Opposite the public library",
    "city": "Thiruvananthapuram",
    "state_code": "32",
}
EMAIL = "anantha.padmanabhan.venkateswaran@example.com"


class Pages:
    """Every page and state to measure: name, URL, the visitor's session and what to press."""

    def __init__(self):
        self.list = []
        self.build()

    def add(self, name, url, client=None, press=None, html=None, motion=False, stage=None):
        cookie = client.cookies.get(settings.SESSION_COOKIE_NAME) if client else None
        self.list.append(
            {
                "name": name,
                "url": url,
                "session": cookie.value if cookie else None,
                "press": press,
                "html": html,
                "motion": motion,
                "stage": stage,  # of the page's 3D scene, 1 to 4
            }
        )

    def shopper(self, *steps):
        """A logged-in customer with the sample cart, after these checkout steps."""
        client = Client(HTTP_HOST="127.0.0.1")
        client.force_login(self.user)
        client.get("/cart/")
        for step, data in steps:
            client.post("/checkout/", {"step": step, **data})
        return client

    def scenes(self):
        """The 3D scene of the Home interior pages and About: every stage, and with the planner
        on."""
        hub, dining = "/home-interior/", "/home-interior/dining/"
        with override_settings(PLANNER_ENABLED=True):
            # A new visitor, like the pages opened by address: guest() has the sample cart.
            visitor = Client(HTTP_HOST="127.0.0.1")
            hub_on = visitor.get(hub).content.decode()
            dining_on = visitor.get(dining).content.decode()
        self.add("Interiors, planner on", hub, html=hub_on)
        for number in (1, 2, 3, 4):
            for name, url, html in (
                ("Interiors", hub, None),
                ("Kitchen", "/home-interior/kitchen/", None),
                ("Bedroom", "/home-interior/bedroom/", None),
                ("Dining", dining, None),
                ("Dining, planner on", dining, dining_on),
                ("Living room", "/home-interior/living-room/", None),
                ("About", "/about/", None),
            ):
                label = f"{name}, 3D scene, stage {number}"
                self.add(label, url, html=html, motion=True, stage=number)
        self.add("Interiors, planner on, 3D, stage 4", hub, html=hub_on, motion=True, stage=4)

    def real_products(self):
        """The listings and the menu from the database, with the shapes that real data has: long
        names, no discount, no pictures, an empty category and a top category with none."""
        from catalog import database
        from catalog.models import Category
        from catalog.tests.factory import add_products, copy_menu

        places = copy_menu()
        steel = Category.objects.get(path="steel")
        words = "Powder-coated steel almirahs and wardrobes with mirror and locker"
        for number, group in enumerate(("Storage", "Storage for shops and offices", "")):
            Category.objects.create(
                parent=steel, name=f"{words} {number}", slug=f"long-{number}", menu_group=group,
                menu_order=90, intro="Almirahs for bedrooms, hostels, schools and offices. " * 4,
            )  # fmt: skip
        long = Category.objects.get(path="steel/long-1")
        name = "Heavy-duty powder-coated three door steel almirah with panelled doors, "
        name = (
            name + "a full-length mirror, two lockers, a saree rod, five shelves and a drawer " * 2
        )
        shapes = [
            {
                "name": name[:200],
                "price": 1234567,
                "track_stock": False,
                "size_text": "Width 183 cm, height 198 cm, four doors, two parts",
            },
            {"name": "Stool", "price": 99},
            {"name": name[:120], "price": "1249999.50", "stock_qty": 0},
            {"name": "Locker cabinet", "price": 24999},
        ]
        both = (long, places["sofas/recliners"])
        add_products({**shapes[n % 4], "category": both[n // 4 % 2]} for n in range(48))
        photo = "/static/images/sample/products/p_alm1_grey.jpg"
        add_products([{"name": "Almirah", "price": 5000, "category": long}] * 3, pictures=2)
        # A full menu: one product in every sub-category but two, which are then left out of it.
        empty = {"steel/cots", "steel/long-2"}
        add_products(
            {"name": "Almirah", "price": 5000, "category": place}
            for place in Category.objects.exclude(parent=None).select_related("parent")
            if place.path not in empty
        )
        database._clear()

        def page(url):
            with (
                override_settings(CATALOGUE_SOURCE="database"),
                mock.patch("catalog.product_pictures.url", return_value=photo),
            ):
                return self.guest().get(url).content.decode()

        shop = page("/shop/")
        self.add("Shop, real products", "/shop/", html=shop)
        self.add("Shop, real products, filters", "/shop/", html=shop, press="filters")
        self.add("Shop, real products, drawer", "/shop/", html=shop, press="drawer")
        assert "/shop/steel/long-1/" in shop and "/shop/steel/long-2/" not in shop
        # The first panel of the mega menu, open. Under 1100 px the menu is the drawer.
        mega = shop.replace(" hidden data-mega-panel", " data-mega-panel", 1)
        assert mega != shop
        self.add("Shop, real products, mega menu", "/shop/", html=mega)
        for label, url in (
            ("long category", "/shop/steel/long-1/"),
            ("last page", "/shop/?page=3"),
            ("dearest", "/shop/?sort=price_desc&price=500000-"),
            ("empty category", "/shop/steel/cots/"),
            ("empty category, long name", "/shop/steel/long-2/"),
            ("nothing found", "/shop/steel/long-1/?price=1-2"),
        ):
            self.add(f"Shop, real products, {label}", url, html=page(url))
        self.real_product_pages(page, long, name)
        with (
            override_settings(CATALOGUE_SOURCE="database"),
            mock.patch("catalog.product_pictures.url", return_value=photo),
        ):
            self.real_cart()
        tops = [row for row in database.categories() if row["parent_id"] is None]
        with mock.patch.object(database, "categories", return_value=tops):
            self.add("Shop, no sub-categories yet", "/shop/", html=page("/shop/"))

    def real_product_pages(self, page, category, name):
        """Product pages and the search with real-data shapes: 12 variants with long names, 15
        pictures, no pictures, no sizes, and nothing but what publishing needs."""
        from catalog.models import Colour, Material, ProductImage, ProductVariant
        from catalog.tests.factory import add_products

        material = Material.objects.create(
            name="Powder-coated cold-rolled steel with a teak wood top", slug="long"
        )
        colours = [
            Colour.objects.create(name=f"Colour {n}", slug=f"c-{n}", hex=f"#{n:02d}8899")
            for n in range(12)
        ]
        # A size is at most 50 characters, and a variant's name 100.
        size = "Three doors, mirror, two lockers, 183 cm tall, no "
        labels = [f"{size[:47]} {n}" if n % 3 else f"{180 + n} cm" for n in range(12)]
        text = "A roomy almirah with a full-length mirror, two lockers and a saree rod. " * 6
        full = {
            "name": name[:200], "slug": "full", "category": category, "material": material,
            "short_description": text[:250], "description": f"{text}\n\n{text}",
            "key_features": "\n".join([text[:140]] * 5), "in_the_box": "The almirah\nKeys",
            "care_instructions": text[:140], "finish": "Powder-coated, with a clear lacquer " * 2,
            "option_label": "Number of doors, height and what is inside", "family": "long",
            "country_of_origin": "India", "warranty": text, "returns_note": text,
            "importer": "Ananthapadmanabha Furniture and Interiors Private Limited\n" * 3,
            "width_mm": 1830, "depth_mm": 585, "height_mm": 2135, "pictures": 15,
            "variants": [
                {
                    "sku": f"ALMIRAH-THREE-DOOR-MIRROR-POWDER-COATED-{n:02d}", "size_label": label,
                    "price": "1249999.50" if n else 1234567, "stock_qty": 0 if n == 4 else 2,
                    "track_stock": n != 1, "lead_time_days": 120,
                }
                for n, label in enumerate(labels)
            ],
        }  # fmt: skip
        plain = {"name": "Stool", "category": category, "price": 99}
        add_products(
            [
                full,
                {**plain, "slug": "bare"},
                {**plain, "slug": "one-size", "width_mm": 900, "pictures": 2},
                *({**plain, "family": "long", "colour": colour} for colour in colours),
            ]
        )
        # The seventh variant has the twelfth picture.
        full = ProductImage.objects.filter(product__slug="full", sort_order=11)
        full.update(variant=ProductVariant.objects.get(product__slug="full", sort_order=6))
        sku = "ALMIRAH-THREE-DOOR-MIRROR-POWDER-COATED-06"
        url = f"/product/full/?variant={sku}"
        html = page(url)
        assert html.count('aria-label="Show picture 12 of 15" aria-current="true"') == 2
        self.add("Product, real products, a variant's own photo", url, html=html, press="variant")
        for label, slug, press in (
            ("everything", "full", "details"),
            ("everything, viewer", "full", "viewer"),
            ("no pictures or sizes", "bare", "details"),
            ("one size", "one-size", "details"),
        ):
            url = f"/product/{slug}/"
            self.add(f"Product, real products, {label}", url, html=page(url), press=press)
        for label, words in (
            ("results", "almirah"),
            ("a SKU", "ALMIRAH-THREE-DOOR-MIRROR-POWDER-COATED-03"),
            ("no results", "purple+almirah"),
        ):
            url = f"/shop/search/?q={words}"
            self.add(f"Search, real products, {label}", url, html=page(url))

    def real_cart(self):
        """The cart, checkout, an order and the home page with the products of
        real_product_pages(): the longest name, SKU and choice, a price with paise, all the stock,
        no photo and no material, and what the pages say when the shop takes something out."""
        from catalog.models import Product, ProductVariant

        def html(url):
            response = client.get(url, follow=True)
            assert response.status_code == 200, url
            return response.content.decode()

        sku = "ALMIRAH-THREE-DOOR-MIRROR-POWDER-COATED-"
        bare = ProductVariant.objects.get(product__slug="bare").sku
        Product.objects.filter(slug="full").update(is_featured=True)
        self.add("Home, real products", "/", html=self.guest().get("/").content.decode())
        client = Client(HTTP_HOST="127.0.0.1")
        client.force_login(self.user)
        self.add("Cart, real products, empty", "/cart/", html=html("/cart/"))
        for code, quantity in ((f"{sku}00", 2), (f"{sku}01", 10), (f"{sku}02", 2), (bare, 1)):
            client.post("/cart/add/", {"variant": code, "quantity": quantity})
        client.get("/cart/")
        cart = html("/cart/")
        assert cart.count("data-cart-line=") == 4 and "We have only 2 of this." in cart
        self.add("Cart, real products", "/cart/", html=cart)
        for step, data in (
            ("contact", {"phone": "98765 43210"}),
            ("address", ADDRESS),
            ("delivery", {}),
            ("billing", {"same_as_delivery": "on"}),
        ):
            client.post("/checkout/", {"step": step, **data})
        page = html("/checkout/")
        self.add("Checkout, real products", "/checkout/", html=page, press="summary")
        for url in ("/cart/", "/checkout/"):
            rows = ProductVariant.objects.filter(sku__in=[f"{sku}00", f"{sku}02"])
            rows.update(stock_qty=2)
            for code in (f"{sku}00", f"{sku}02"):
                client.post("/cart/add/", {"variant": code, "quantity": 2})
            ProductVariant.objects.filter(sku=f"{sku}00").update(stock_qty=0)
            ProductVariant.objects.filter(sku=f"{sku}02").update(stock_qty=1)
            page = html(url)
            assert "We have only 1 of" in page and "is out of stock now" in page, url
            self.add(f"Real products taken out, {url.strip('/')}", url, html=page)
        for step, data in (("delivery", {}), ("review", {"agree": "on"})):
            client.post("/checkout/", {"step": step, **data})
        self.add("Payment, real products", "/checkout/pay/", html=html("/checkout/pay/"))
        order = client.post("/checkout/pay/", {"outcome": "paid"}).url
        self.add("Order, real products", order.split("?")[0], html=html(order))

    def build(self):
        from django.contrib.auth import get_user_model
        from django.contrib.auth.models import AnonymousUser

        from catalog import sample as catalog
        from content import about
        from core import policies
        from core.models import SiteSettings, gstin_check_character
        from orders import sample as orders
        from orders import status
        from orders.links import order_url

        site = SiteSettings.load()
        for field, value in {
            "business_name": "QNC Interior",
            "address_line1": "First Floor, Example Shopping Complex",
            "address_line2": "Near the Example Bus Stand, Example Road",
            "city": "Thiruvananthapuram",
            "district": "Thiruvananthapuram",
            "pincode": "695001",
            "phone": "+919876543210",
            "whatsapp_number": "+919876543210",
            "opening_hours": "Monday to Saturday, 9:30 am to 8 pm",
            "email": "customer.support@qnc-interior.example.com",
            "gstin": "32ABCDE1234F1Z" + gstin_check_character("32ABCDE1234F1Z"),
            "facebook_url": "https://example.com/f",
            "instagram_url": "https://example.com/i",
            "youtube_url": "https://example.com/y",
            "legal_name": "Ananthapadmanabha Furniture and Interiors Private Limited",
            "office_address": "Second Floor, Example Trade Centre\nMG Road, Ernakulam 682016",
            "branches": "Kozhikode: Example Tower, Mavoor Road, Kozhikode, Kerala 673004\n"
            "Thrissur: Example Building, Round South, Thrissur, Kerala 680001",
            "care_landline": "+91 484 000 0000",
            "care_mobile": "+91 98765 43210",
            "care_email": "customer.support@qnc-interior.example.com",
            "grievance_name": "Anantha Padmanabhan Venkateswaran",
            "grievance_designation": "Customer relations manager",
            "grievance_landline": "+91 484 000 0001",
            "grievance_mobile": "+91 98765 43211",
            "grievance_email": "grievance.officer@qnc-interior.example.com",
        }.items():
            setattr(site, field, value)
        site.save()
        self.user = get_user_model().objects.create_user(
            EMAIL, uuid.uuid4().hex, first_name=ADDRESS["name"], phone="+919876543210"
        )

        # The header of a logged-in customer with 99 items, measured on every page (HEADER_CART)
        client = Client(HTTP_HOST="127.0.0.1")
        client.force_login(self.user)
        with mock.patch("cart.session_cart.count", return_value=99):
            html = client.get("/careers/").content.decode()
        self.header = {
            "cart": re.search(r'<a class="site-header__cart".*?</a>', html, re.S).group(),
            "account": re.search(
                r'<div class="account-menu".*?</ul>\s*</div>\s*</div>', html, re.S
            ).group(),
        }

        # The account menu, open (OPEN_MENU), with 99 items in the cart, and in the editor's header
        long_name = get_user_model()(email=EMAIL, first_name="Ananthapadmanabhaswamy Nair")
        for who, visitor, person in (
            ("signed out", self.guest(), AnonymousUser()),
            ("signed in", client, long_name),
        ):
            with mock.patch("cart.session_cart.count", return_value=99):
                html = visitor.get("/careers/").content.decode()
            self.add(f"Account menu, {who}", "/careers/", html=html, press="account")
            html = render_to_string("base_fullscreen.html", {"user": person, "cart_count": 99})
            self.add(f"Account menu, {who}, editor", "/careers/", html=html, press="account")
        # Ten orders with every status, the last page, and made-up ones: one order, and ten of
        # six lines with names and numbers longer than any real one, without pictures.
        history = "/accounts/orders/"
        self.add("Order history", history, self.shopper())
        self.add("Order history, page 2", f"{history}?page=2", self.shopper())
        self.add("Order history, last page", f"{history}?page=3", self.shopper())
        self.add("Order history, with motion", history, self.shopper(), motion=True)
        mine = orders.user_orders(self.user)
        with mock.patch("orders.sample.history", return_value=mine[:1]):
            html = self.shopper().get(history).content.decode()
        self.add("Order history, 1 order", history, html=html)
        six = next(order for order in reversed(mine) if len(order["items"]) == 6)
        states = [(s, made) for s in status.BADGES for made in (False, True)][:10]
        long = [
            {
                **six,
                "uuid": str(uuid.uuid4()),
                "number": f"SAMPLE-ORD-KOZHIKODE/26-27/{n:09d}",
                "status": state,
                "made_to_order": made,
                "numbers": {**six["numbers"], "total": "12345678.00"},
            }
            for n, (state, made) in enumerate(states)
        ]
        words = "Three door steel almirah with panelled doors, grey, with locker, and a mirror"
        with (
            mock.patch("orders.sample.history", return_value=long),
            mock.patch("orders.views.session_cart.describe", return_value=f"{words}, 198 cm"),
            mock.patch("orders.views.picture", return_value=None),
        ):
            html = self.shopper().get(history).content.decode()
        self.add("Order history, long names", history, html=html)
        with override_settings(SHOW_SAMPLE_CONTENT=False):
            html = self.shopper().get("/accounts/orders/").content.decode()
        self.add("Order history, empty", "/accounts/orders/", html=html)

        # The shop
        self.add("Home", "/")
        self.add("Home, with motion", "/", motion=True)
        for number in (1, 2, 3, 4):
            self.add(f"Home, 3D scene, stage {number}", "/", motion=True, stage=number)
        for number in (2, 3):
            self.add(f"Home, slide {number}", "/", press=f"slide-{number}")
            self.add(
                f"Home, slide {number}, with motion", "/", press=f"slide-{number}", motion=True
            )
        self.add("Home, slider paused", "/", press="slide-pause", motion=True)
        html = self.guest().get("/").content.decode()
        # The page's own part: the shared header without JavaScript is not measured here.
        html = re.sub(r"<script.*?</script>|<header.*?</header>", "", html, flags=re.S)
        self.add("Home, without JavaScript", "/", html=html)
        self.add("Home, first path focused", "/", press="path-1", motion=True)
        self.add("Home, second path focused", "/", press="path-2", motion=True)
        self.guest()  # loads the URLs before the setting changes, as conftest.py does
        with override_settings(PLANNER_ENABLED=True):
            html = self.guest().get("/").content.decode()
        self.add("Home, planner on", "/", html=html)
        blank = SiteSettings(pk=1)
        long = deepcopy(site)
        long.address_line1 = "Second Floor, Ananthapadmanabha Commercial Complex, Building 12/406"
        long.address_line2 = "Opposite the Municipal Bus Stand, Chalakkamballikavala Junction Road"
        long.opening_hours = (
            "Monday to Saturday, 9:30 am to 8 pm; Sunday and holidays, 11 am to 5 pm"
        )
        for name, row, samples in (
            ("no address", blank, True),
            ("long address", long, True),
            ("long address, no samples", long, False),
            ("no address, no samples", blank, False),
        ):
            with (
                mock.patch.object(SiteSettings, "load", return_value=row),
                override_settings(SHOW_SAMPLE_CONTENT=samples),
            ):
                html = self.guest().get("/").content.decode()
            self.add(f"Home, {name}", "/", html=html)
        self.add("Home, menu drawer", "/", press="drawer")
        self.add("Home, log in dialog", "/", press="login")
        self.add("Shop", "/shop/")
        self.add("Shop, with motion", "/shop/", motion=True)
        self.add("Shop, filters open", "/shop/", press="filters")
        self.add("Shop, filters open and chosen", "/shop/steel/?discount=10", press="filters")
        self.add("Shop, sort open", "/shop/", press="sort")
        self.add(
            "Shop, category, filtered", "/shop/steel/?price=1000-20000&discount=10&sort=price_asc"
        )
        self.add("Shop, last page", "/shop/?page=5")
        self.add("Shop, nothing found", "/shop/?price=1-2")
        self.real_products()
        search = "/shop/search/?q="
        self.add("Search, results", search + "navy+sofa")
        page_two = search + "sofa&price=5000-75000&sort=price_asc&page=2"
        self.add("Search, filtered page 2", page_two)
        self.add("Search, filters open", search + "sofa&discount=10", press="filters")
        self.add("Search, no results", search + "purple+leatherette+wardrobe")
        self.add("Search, filters leave none", search + "sofa&price=1-2")
        self.add("Search, empty", "/shop/search/")
        sentence = "a comfortable three seater leatherette sofa for a small living room, brown"
        self.add("Search, long sentence", search + sentence.replace(" ", "+"))
        self.add("Search, one long word", search + "w" * 100)
        products = catalog.sample_products()
        # The longest name, and the name with the longest word.
        chosen = {max(products, key=lambda p: len(p.name)).slug}
        chosen.add(max(products, key=lambda p: max(map(len, p.name.split()))).slug)
        for wanted in (
            lambda page: len(page.variants) > 1 and page.key_features,
            lambda page: not any(v.available for v in page.variants),
        ):
            for product in products:
                if wanted(catalog.product_page(product.slug)):
                    chosen.add(product.slug)
                    break
        for slug in sorted(chosen):
            self.add(f"Product, {slug[:28]}", f"/product/{slug}/", press="details")
        self.add("Product, with motion", f"/product/{sorted(chosen)[0]}/", motion=True)
        self.add("Product, photo viewer", f"/product/{sorted(chosen)[0]}/", press="viewer")

        # The cart
        self.add("Cart", "/cart/")
        coupon = self.shopper()
        coupon.post("/cart/", {"action": "coupon", "code": "SAMPLE10"})
        self.add("Cart, with a coupon", "/cart/", coupon)
        wrong = self.shopper()
        wrong.post("/cart/", {"action": "coupon", "code": "NOTACOUPONCODE12345"})
        self.add("Cart, wrong coupon", "/cart/", wrong)
        empty = self.shopper()
        empty.post("/cart/", {"action": "clear"})
        self.add("Cart, empty", "/cart/", empty)

        # Accounts
        self.add("Log in", "/accounts/login/")
        self.add("Log in, errors", "/accounts/login/", press="submit")
        self.add("Register", "/accounts/register/")
        self.add("Register, errors", "/accounts/register/", press="submit")
        self.add("Password reset", "/accounts/password/reset/")
        self.add("Password reset, sent", "/accounts/password/reset/sent/")
        self.add("Password reset, old link", "/accounts/password/reset/MQ/x-y/")
        self.add("Password changed", "/accounts/password/reset/done/")
        self.add("My account", "/account/", self.shopper())

        # Checkout: every step, then with errors
        steps = [
            ("contact", {"phone": "98765 43210"}),
            ("address", ADDRESS),
            ("delivery", {}),
            ("billing", {"same_as_delivery": "on"}),
        ]
        self.add("Checkout, logged out", "/checkout/", self.guest())
        for index, name in enumerate(["contact", "address", "delivery", "billing", "review"]):
            visitor = self.shopper(*steps[:index])
            self.add(f"Checkout, {name}", "/checkout/", visitor, press="summary")
            if name in ("address", "billing", "review"):
                self.add(
                    f"Checkout, {name}, errors", "/checkout/", visitor, press="checkout-errors"
                )
        far = dict(ADDRESS, state_code="31", pincode="682555")
        self.add("Checkout, not served", "/checkout/", self.shopper(steps[0], ("address", far)))
        business = {
            **{f"billing-{key}": value for key, value in ADDRESS.items()},
            "gstin": site.gstin,
            "company_name": "Ananthapadmanabha Furniture and Interiors Private Limited",
        }
        full = steps[:3] + [("billing", business), ("review", {"agree": "on"})]
        self.add("Checkout, review, business", "/checkout/", self.shopper(*full[:4]))
        self.add("Payment", "/checkout/pay/", self.shopper(*full))
        failed = self.shopper(*full)
        failed.post("/checkout/pay/", {"outcome": "failed"})
        self.add("Payment, failed", "/checkout/pay/", failed)

        # The order placed, and tracking in every state
        paid = self.shopper(*full)
        placed = paid.post("/checkout/pay/", {"outcome": "paid", "method": "netbanking"})[
            "Location"
        ]
        # The thank-you page shows once; here this one order is always "just placed".
        placed_id = placed.split("/")[2]
        mock.patch(
            "orders.views._just_placed", lambda request, order_id: str(order_id) == placed_id
        ).start()
        self.add("Order placed", placed, paid)
        session = paid.session
        order = next(iter(session[orders.SESSION_KEY].values()))
        for state, made in [
            ("pending_payment", False),
            ("confirmed", True),
            ("processing", True),
            ("processing", False),
            ("dispatched", True),
            ("delivered", True),
            ("cancelled", True),
        ]:
            copy = dict(order, uuid=str(uuid.uuid4()), status=state, made_to_order=made)
            reached = ["confirmed", "processing", "dispatched", "delivered"]
            if state == "cancelled":
                reached = ["confirmed", "processing", "cancelled"]
            elif state == "pending_payment":
                reached = []
            else:
                reached = reached[: reached.index(state) + 1]
            # Long dates: 23 December 2026, 5:37 pm in India.
            at = datetime(2026, 12, 23, 12, 7, tzinfo=timezone.get_fixed_timezone(0)).isoformat()
            copy["events"] = [{"status": key, "at": at} for key in reached]
            if state in ("dispatched", "delivered"):
                copy.update(courier="Sample Courier", tracking_number="SMPL12345678901234567890")
            session[orders.SESSION_KEY] = {**session[orders.SESSION_KEY], copy["uuid"]: copy}
            label = f"{state}{', made to order' if made and state == 'processing' else ''}"
            self.add(f"Tracking, {label}", order_url(copy["uuid"], status=True), paid)
            self.add(f"Order page, {label}", order_url(copy["uuid"]), paid)
        session.save()
        self.add("Order placed, with motion", placed, paid, motion=True)
        self.add("Track, with motion", "/track/", motion=True)
        self.add("Track", "/track/")
        self.add("Track, not found", "/track/", press="track")
        self.add("Order link, expired", f"/order/{uuid.uuid4()}/?t=x")

        # Interiors
        self.add("Interiors", "/home-interior/")
        for room in ("kitchen", "bedroom", "dining", "living-room"):
            self.add(f"Interiors, {room}", f"/home-interior/{room}/")
        self.scenes()
        self.add("Interiors, with motion", "/home-interior/", motion=True)
        self.add("Interiors, form errors", "/home-interior/", press="enquiry")
        self.add("Interiors, form sent", "/home-interior/", press="enquiry-sent")

        # Contact
        self.add("Contact", "/contact/")
        self.add("Contact, with motion", "/contact/", motion=True)
        self.add("Contact, form errors", "/contact/", press="enquiry")
        self.add("Contact, form sent", "/contact/", press="enquiry-sent")
        self.add("Contact, order link", "/contact/?order=SAMPLE-ORD/26-27/09002")
        phone = SiteSettings(pk=1, business_name="QNC Interior", phone="+919876543210")
        for name, row, samples in (
            ("phone only", phone, True),
            ("phone only, no form", phone, False),
            ("all details, no form", site, False),
            ("nothing filled in", SiteSettings(pk=1), False),
        ):
            with (
                mock.patch.object(SiteSettings, "load", return_value=row),
                override_settings(SHOW_SAMPLE_CONTENT=samples),
            ):
                html = self.guest().get("/contact/").content.decode()
            self.add(f"Contact, {name}", "/contact/", html=html)

        blank = SiteSettings(pk=1)
        with mock.patch.object(SiteSettings, "load", return_value=blank):
            html = self.guest().get("/contact/").content.decode()
        self.add("Contact, all boxes", "/contact/", html=html)

        # The policies, the shop with no products, and checkout closed
        for policy in policies.POLICIES:
            self.add(f"Policy, {policy.label.lower()}", policy.url)
        self.add("Policy, contents open", policies.BY_KEY["refund"].url, press="contents")
        long = "A sentence of ordinary length for the layout check only. " * 6
        full = dataclasses.replace(
            policies.BY_KEY["terms"],
            updated=date(2026, 12, 29),
            sections=tuple(
                dataclasses.replace(s, text=f"{long}\n\n- {long}\n- Short line", setting="")
                for s in policies.BY_KEY["terms"].sections
            ),
        )
        with mock.patch.dict(policies.BY_KEY, terms=full):
            html = self.guest().get("/terms/").content.decode()
        self.add("Policy, full text", "/terms/", html=html)
        self.add("Policy, full text, contents", "/terms/", html=html, press="contents")
        with override_settings(SHOW_SAMPLE_CONTENT=False):
            for name, url in (
                ("Shop, no products", "/shop/"),
                ("Home, no samples", "/"),
                ("Interiors, no samples", "/home-interior/"),
                ("Interiors, kitchen, no samples", "/home-interior/kitchen/"),
                ("Track, no samples", "/track/"),
            ):
                self.add(name, url, html=self.guest().get(url).content.decode())
        # About: sample text, then production with each amount of QNC's text and no photos
        self.add("About, with motion", "/about/", motion=True)
        self.add("About", "/about/")
        words = deepcopy(site)
        words.legal_name = "Quality Furniture and Interior Contracting Partnership Company " * 2
        for name, keys, text, row, samples in (
            ("all text", about.SECTIONS, "A short line of text.", site, False),
            ("needed text only", about.REQUIRED, "A short line of text.", site, False),
            ("long text", about.SECTIONS, f"{long}\n\n{long}\n\n- {long}\n- Short", words, False),
            ("long text, pictures", about.SECTIONS, f"{long}\n\n{long}\n\n- Short", words, True),
            ("no settings", about.REQUIRED, "A short line of text.", SiteSettings(pk=1), False),
        ):
            filled = {key: dataclasses.replace(about.SECTIONS[key], text=text) for key in keys}
            with (
                mock.patch.dict(about.SECTIONS, filled),
                mock.patch.object(SiteSettings, "load", return_value=row),
                override_settings(SHOW_SAMPLE_CONTENT=samples),
            ):
                html = self.guest().get("/about/").content.decode()
            self.add(f"About, {name}", "/about/", html=html)
        with mock.patch("core.policies.checkout_open", return_value=False):
            html = self.guest().get("/cart/").content.decode()
        self.add("Cart, checkout closed", "/cart/", html=html)

        # The rest
        self.add("Coming soon page", "/careers/")
        self.add("Error 404", "/no-such-page/")
        self.add("Error 500", None, html=render_to_string("500.html"))

    def guest(self):
        client = Client(HTTP_HOST="127.0.0.1")
        client.get("/cart/")
        return client


def press(page, action):
    """Puts the page in the state to measure, as a visitor would. The width is 360 px."""
    if action == "drawer":
        page.click("[data-drawer-open]")
        page.wait_for_selector("dialog[open]")
        page.evaluate("document.querySelectorAll('dialog details').forEach((d) => d.open = true)")
        page.evaluate(
            "document.querySelectorAll('dialog[open] [aria-expanded=false]')"
            ".forEach((b) => b.click())"
        )
    elif action == "slide-pause":
        page.click("[data-slider-pause]")
        page.wait_for_selector(".slider.is-paused")
    elif action.startswith("slide-"):
        number = action[-1]
        page.click(f"[data-slider-mark]:nth-child({number}) button")
        page.wait_for_selector(f"[data-slide]:nth-child({number}).is-on")
        page.wait_for_function("!document.querySelector('.was-on')")
        # Keep this slide: the mouse stays over the slider, and the clock waits.
    elif action.startswith("path-"):
        page.focus(f".{action.replace('-', '--')} .btn")
    elif action == "login":
        page.evaluate("document.querySelector('.account-menu [data-auth-open]').click()")
        page.wait_for_selector("dialog[open] [data-auth-form]")
    elif action == "filters":
        page.click("[data-filters-open]")
        page.evaluate(
            "document.querySelectorAll('#shop-filters [aria-expanded=false], [data-shop] "
            ".filters__body [aria-expanded=false]').forEach((b) => b.click())"
        )
    elif action == "sort":
        page.click("[data-sort-toggle]")
    elif action == "viewer":
        page.click("[data-viewer-open]")
        page.wait_for_selector("dialog[open]")
    elif action == "variant":
        # The phone's row opens on the variant's own photo, the twelfth. A variant without photos
        # leaves the row where it is, and choosing the first one again goes back to its photo.
        at = """(n) => { const row = document.querySelector("[data-gallery-slides]");
          return Math.abs(row.scrollLeft - n * row.clientWidth) < 2
            && document.querySelector(".gallery__slide.is-current [data-viewer-open]")
              .dataset.viewerOpen === String(n); }"""
        choose = "(n) => document.querySelectorAll('[name=variant]')[n].click()"
        page.wait_for_function(at, arg=11)
        page.click('[data-gallery-line="0"]')
        page.wait_for_function(at, arg=0)
        page.evaluate(choose, 1)
        page.wait_for_timeout(300)
        assert page.evaluate(at, 0), "a variant without photos moved the gallery"
        page.evaluate(choose, 6)
        page.wait_for_function(at, arg=11)
    elif action == "details":
        page.evaluate("document.querySelectorAll('details').forEach((d) => d.open = true)")
    elif action == "contents":
        page.evaluate("document.querySelector('[data-policy-contents]').open = true")
    elif action == "submit":
        page.click(".auth-form__submit")
        page.wait_for_selector(".form-errors")
    elif action == "summary":
        page.click("[data-co-mini]")
    elif action == "checkout-errors":
        page.evaluate("""() => {
          const form = document.querySelector("[data-co-form]");
          form.querySelectorAll("input[type=text], input[type=tel], input:not([type])")
            .forEach((i) => { i.value = ""; });
          form.querySelectorAll("input[type=checkbox]").forEach((i) => { i.checked = false; });
          HTMLFormElement.prototype.submit.call(form);
        }""")
        page.wait_for_selector(".form-errors")
    elif action == "track":
        page.fill("[name=number]", "ORD/26-27/00001")
        page.fill("[name=contact]", EMAIL)
        page.click(".co-track__button")
        page.wait_for_selector(".co-problem")
    elif action in ("enquiry", "enquiry-sent"):
        if action == "enquiry-sent":
            page.fill("#enquiry [name=name]", ADDRESS["name"])
            page.fill("#enquiry [name=phone]", "9876543210")
            page.evaluate("document.querySelector('#enquiry [name=consent]').checked = true")
        page.evaluate("document.querySelector('#enquiry form [type=submit]').click()")
        page.wait_for_timeout(700)


def check_part(pages, base, widths, header):
    """One browser's share of the pages. See check()."""
    from playwright.sync_api import Error, sync_playwright

    results, failures = {}, []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage"])
        try:
            for item in pages:
                # Reduced motion, so nothing is measured part way through an animation; the
                # pages "with motion" are scrolled through first, so every part has come in.
                context = browser.new_context(
                    viewport={"width": 360, "height": HEIGHT},
                    is_mobile=True,
                    has_touch=True,
                    reduced_motion="no-preference" if item["motion"] else "reduce",
                )
                context.set_default_timeout(20000)
                if item["session"]:
                    context.add_cookies(
                        [
                            {
                                "name": settings.SESSION_COOKIE_NAME,
                                "value": item["session"],
                                "url": base,
                            }
                        ]
                    )
                page = context.new_page()
                # A page without one of its CSS or JavaScript files is not a fair check.
                missing = []
                page.on(
                    "requestfailed",
                    lambda r, m=missing: (
                        r.resource_type in ("stylesheet", "script") and m.append(r.url)
                    ),
                )
                page.on(
                    "response",
                    lambda r, m=missing: (
                        r.status >= 400 and "/static/" in r.url and m.append(r.url)
                    ),
                )
                try:
                    if item["html"] and item["url"]:
                        # A page made in build(), at its own address, so its files load.
                        page.route(
                            base + item["url"],
                            lambda route, request, html=item["html"]: route.fulfill(
                                body=html, content_type="text/html; charset=utf-8"
                            ),
                        )
                        page.goto(base + item["url"], wait_until="load")
                    elif item["html"]:
                        page.set_content(item["html"])
                    else:
                        page.goto(base + item["url"], wait_until="load")
                    page.evaluate("document.fonts.ready.then(() => true)")
                    if item["motion"]:
                        page.evaluate(SCROLL_THROUGH)
                    if item["press"]:
                        press(page, item["press"])
                    for width in widths:
                        page.set_viewport_size({"width": width, "height": HEIGHT})
                        for size in TEXT_SIZES:
                            page.evaluate(
                                """(size) => {
                                  document.documentElement.style.fontSize = size;
                                  return new Promise((done) => requestAnimationFrame(
                                    () => requestAnimationFrame(() => done(true))));
                                }""",
                                size,
                            )
                            menu = item["press"] == "account"
                            if menu and not page.evaluate(OPEN_MENU, False):
                                raise Error("the account menu did not open")
                            cut = item["stage"] and page.evaluate(SCENE_STAGE, item["stage"])
                            found = page.evaluate(
                                MEASURE,
                                {"width": width, "swipe": SWIPE, "headings": ", ".join(HEADINGS)},
                            )
                            if cut:
                                found.append({"check": "b", "el": ".scene__inner", "text": cut})
                            if menu and page.evaluate(OPEN_MENU, True):
                                found += page.evaluate(
                                    MEASURE,
                                    {
                                        "width": width,
                                        "swipe": SWIPE,
                                        "headings": ", ".join(HEADINGS),
                                        "within": ".site-header",
                                    },
                                )
                            for small in () if menu else (False, True):
                                if not page.evaluate(HEADER_CART, {**header, "small": small}):
                                    break
                                extra = page.evaluate(
                                    MEASURE,
                                    {
                                        "width": width,
                                        "swipe": SWIPE,
                                        "headings": ", ".join(HEADINGS),
                                        "within": ".site-header--fixed",
                                    },
                                )
                                for one in extra:
                                    one["text"] += " (header with items in the cart)"
                                found += extra
                                page.evaluate(HEADER_BACK)
                            results[item["name"], width, size] = found
                    if missing:
                        failures.append(f"{item['name']}: did not load {missing[0]}")
                except Error as error:
                    failures.append(f"{item['name']}: {str(error).splitlines()[0]}")
                finally:
                    context.close()
        finally:
            browser.close()
    return results, failures


def check(pages, base, widths, header):
    """{(page name, width, text size): [finding, ...]}, and the pages that did not open."""
    results, failures = {}, []
    with ThreadPoolExecutor(BROWSERS) as pool:
        parts = [
            pool.submit(check_part, pages[n::BROWSERS], base, widths, header)
            for n in range(BROWSERS)
        ]
        for part in parts:
            found, failed = part.result()
            results.update(found)
            failures += failed
    return results, failures


def report(pages, widths, results, failures) -> int:
    columns = [(width, size) for width in widths for size in TEXT_SIZES]
    print("\nEach cell: ok, or the number of findings per check (a to f). L = 125% text.\n")
    print(
        "page".ljust(36) + "".join(f"{w}{'L' if s != '100%' else ''}".rjust(8) for w, s in columns)
    )
    details = defaultdict(set)
    total = 0
    for item in pages:
        row = item["name"][:35].ljust(36)
        for width, size in columns:
            found = results.get((item["name"], width, size))
            if found is None:
                row += "-".rjust(8)
                continue
            total += len(found)
            counts = [(c, sum(f["check"] == c for f in found)) for c in CHECKS]
            row += ("".join(f"{c}{n}" for c, n in counts if n) or "ok").rjust(8)
            for f in found:
                key = (f["check"], f["el"], f["text"].split(" by ")[0] if f["check"] == "d" else "")
                details[key].add(
                    (item["name"], f"{width}{'L' if size != '100%' else ''}", f["text"])
                )
        print(row)
    if details:
        print("\nFindings (one example each):")
        for (kind, element, _), places in sorted(details.items()):
            names = sorted({place[0] for place in places})
            at = sorted({place[1] for place in places})
            example = sorted(places)[0]
            print(
                f"  {kind}  {element}: {example[2]} [{example[0]} at {example[1]}]"
                f"  pages: {len(names)}, at: {' '.join(at)}"
            )
    for failure in failures:
        print(f"  NOT CHECKED  {failure}")
    print(f"\n{len(pages)} pages and states, {len(results)} measurements, {total} findings.")
    return 1 if total or failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Layout check: measurements only.")
    parser.add_argument("--page", default="", help="only pages whose name contains this")
    parser.add_argument("--width", type=int, action="append", help="only this width")
    options = parser.parse_args()
    widths = options.width or WIDTHS
    started = time.monotonic()
    setup_test_environment(debug=False)  # the real 404 page
    status = 1
    with override_settings(SHOW_SAMPLE_CONTENT=True, ALLOWED_HOSTS=["*"]):
        connection.creation.create_test_db(verbosity=0, autoclobber=True, serialize=False)
        server = None
        try:
            built = Pages()
            pages = [p for p in built.list if options.page.lower() in p["name"].lower()]
            server = LiveServerThread("127.0.0.1", StaticFilesHandler)
            server.daemon = True
            # Room for every browser's connections at once (the default queue is 10).
            LiveServerThread.server_class.request_queue_size = 128
            server.start()
            server.is_ready.wait()
            if server.error:
                raise server.error
            # The error states post wrong details on purpose; the limits must not stop them.
            with mock.patch("accounts.ratelimit.blocked", return_value=False):
                results, failures = check(
                    pages, f"http://127.0.0.1:{server.port}", widths, built.header
                )
            status = report(pages, widths, results, failures)
        finally:
            if server:
                server.terminate()
            connections.close_all()
            connection.creation.destroy_test_db("layout_check", verbosity=0)
            teardown_test_environment()
    print(f"Finished in {time.monotonic() - started:.0f} s. The browser is closed.")
    return status


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
