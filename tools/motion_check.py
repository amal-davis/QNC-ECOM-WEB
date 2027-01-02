r"""The site's motion rules (docs/DESIGN.md section 13), tried in a real browser.

Run by hand from the project folder after changing motion.js or motion.css, with Docker's MySQL
and Redis running. Not part of the test suite. It needs the same browser as
tools/layout_check.py and shares its test database, so don't run the two together:

    .venv\Scripts\python tools\motion_check.py

On every kind of page, at a phone and a desktop size, it opens the page, scrolls to the end with
the mouse wheel and back, and checks that nothing on the first screen is hidden, that every part
shows once it has been scrolled to, that nothing shifts or hides again, and that forms, prices
outside cards, errors and messages are left alone. It also tries the header's account menu
with a mouse, a keyboard and a phone. It takes no screenshots. It prints one line
for each page and exits with 1 if any check fails.
"""

import sys
from concurrent.futures import ThreadPoolExecutor

import layout_check
from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.db import connection, connections
from django.test import override_settings
from django.test.testcases import LiveServerThread
from django.test.utils import setup_test_environment, teardown_test_environment
from playwright.sync_api import sync_playwright

# Page: the name in layout_check.Pages, and whether parts below the screen must fade up.
PAGES = {
    "Home": True,
    "Interiors": True,
    "Interiors, kitchen": True,
    "About": True,
    "Contact": True,
    "Shop": True,
    "Search, results": True,
    "Product": True,
    "Policy, shipping": False,
    "Cart": False,
    "Checkout, logged out": False,
    "Payment": False,
    "Order placed": False,
    "Track": False,
    "Order history": True,
    "Order page, dispatched": False,
    "Tracking, dispatched": False,
    "Log in": False,
    "Error 404": False,
}
SIZES = {"phone": (390, 844), "desktop": (1280, 800)}
SHORT = {"width": 375, "height": 600}  # The cart's bar has little room before the footer.

# Before anything else runs: records every part that is hidden while it is on the first screen,
# and every layout shift, but not the header's own change of size after 150 px, the policy pages'
# contents list, which policy.js closes on phones, nor text set again when the font arrives.
WATCH = """() => {
  window.early = new Set(); window.shifts = []; window.fonts = []; window.rose = new Map();
  const ours = (node) => {
    const el = node && (node.nodeType === 1 ? node : node.parentElement);
    return el && el.closest('main') && !el.closest('.policy');
  };
  document.fonts.addEventListener('loadingdone', () => window.fonts.push(performance.now()));
  new PerformanceObserver((list) => list.getEntries().forEach((e) => {
    if (!e.hadRecentInput && e.sources.some((s) => ours(s.node))) window.shifts.push(e);
  })).observe({type: 'layout-shift', buffered: true});
  new MutationObserver((changes) => changes.forEach((c) => {
    const el = c.target, now = el.classList.contains('motion-rise');
    if (now === (c.oldValue || '').split(' ').includes('motion-rise') || !now) return;
    window.rose.set(el, (window.rose.get(el) || 0) + 1);
    if (el.getBoundingClientRect().top < innerHeight) window.early.add(el.className);
  })).observe(document, {
    attributes: true, attributeFilter: ['class'], attributeOldValue: true, subtree: true,
  });
}"""
HIDDEN = """() => [...document.querySelectorAll('main *')].filter((el) => {
  const b = el.getBoundingClientRect();
  return el.classList.contains('motion-rise') && !el.classList.contains('is-in')
    && b.bottom > 0 && b.top < innerHeight * 0.9 && b.width;
}).map((el) => el.className)"""
STATE = """() => {
  const rose = [...window.rose.keys()], names = (list) => list.map((el) => el.className);
  const never = 'form, button, input, .price, [role=alert], [role=status]';
  const inside = 'form:not(.card-action), input:not([type=hidden]), [role=alert], [role=status]';
  const now = (el) => getComputedStyle(el);
  return {
    motion: document.documentElement.classList.contains('motion'),
    left: document.querySelectorAll('.motion-rise').length,
    rose: rose.length, twice: [...window.rose.values()].some((n) => n > 1),
    shift: window.shifts
      .filter((e) => !window.fonts.some((at) => Math.abs(e.startTime - at) < 150))
      .reduce((sum, e) => sum + e.value, 0),
    zooms: document.querySelectorAll('.motion-zoom').length,
    end: Math.ceil(scrollY + innerHeight) >= document.documentElement.scrollHeight - 2,
    banned: names(rose.filter((el) => el.matches(never) || el.querySelector(inside))),
    faint: names(rose.filter((el) => now(el).opacity !== '1' || now(el).transform !== 'none')),
  };
}"""


def visit(browser, base, item, size, **options):
    width, height = SIZES[size]
    context = browser.new_context(viewport={"width": width, "height": height}, **options)
    context.set_default_timeout(20000)
    if item["session"]:
        name = layout_check.settings.SESSION_COOKIE_NAME
        context.add_cookies([{"name": name, "value": item["session"], "url": base}])
    context.add_init_script(f"({WATCH})()")
    if item.get("before"):
        context.add_init_script(item["before"])
    page = context.new_page()
    # Files that never arrived: a busy PC, not the page, if a check fails with one of these.
    page.missing = []
    page.on("requestfailed", lambda r: page.missing.append(f"{r.url} ({r.failure})"))
    page.goto(base + item["url"], wait_until="load")
    return context, page


def try_page(browser, base, item, moves, size):
    problems = []
    context, page = visit(browser, base, item, size)
    if early := page.evaluate("[...window.early]"):
        problems.append(f"hidden on the first screen: {early}")
    page.mouse.move(5, 300)
    for _ in range(80):
        page.mouse.wheel(0, 500)
        page.wait_for_timeout(90)
        if hidden := page.evaluate(HIDDEN):
            page.wait_for_timeout(200)  # the observer answers a frame later
            if hidden := page.evaluate(HIDDEN):
                problems.append(f"on screen and still hidden: {hidden[:3]}")
        if page.evaluate(STATE)["end"]:
            break
    page.wait_for_timeout(1700)
    page.evaluate("scrollTo(0, 0)")
    page.wait_for_timeout(200)
    state = page.evaluate(STATE)
    if not state["motion"]:
        problems.append("the motion did not start")
    for key, words in (
        ("left", "parts never shown"),
        ("twice", "a part was hidden twice"),
        ("banned", "a form, price or message fades"),
        ("faint", "a part is not fully back"),
    ):
        if state[key]:
            problems.append(f"{words}: {state[key]}")
    if state["shift"] > 0.02:
        problems.append(f"layout shift {state['shift']:.3f}")
    if bool(state["rose"]) != moves:
        problems.append(f"{state['rose']} parts faded up")
    if problems and page.missing:
        problems.append(f"did not load: {page.missing}")
    context.close()
    return problems, f"{state['rose']} fade up, {state['zooms']} zoom"


def still(browser, base, item):
    """Reduced motion, then no JavaScript: nothing hidden, nothing moving."""
    problems = []
    context, page = visit(browser, base, item, "phone", reduced_motion="reduce")
    if page.evaluate("document.querySelectorAll('.motion, .motion-rise, .motion-zoom').length"):
        problems.append("motion with reduced motion")
    if page.evaluate("document.getAnimations().filter((a) => a.playState === 'running').length"):
        problems.append("something moves with reduced motion")
    context.close()
    context, page = visit(browser, base, item, "phone", java_script_enabled=False)
    if page.locator(".motion, .motion-rise, .motion-zoom").count():
        problems.append("motion without JavaScript")
    context.close()
    return problems


def part(items, base):
    lines = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for item, moves in items:
            for size in SIZES:
                problems, note = try_page(browser, base, item, moves, size)
                lines.append((f"{item['name']}, {size}", problems, note))
            lines.append((f"{item['name']}, no motion or script", still(browser, base, item), ""))
        browser.close()
    return lines


def extras(base, items):
    """The rules that need a second step: shop changes, links into the page, hover."""
    lines = []
    count = "window.rose.size"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        shop = {**items["Shop"], "url": "/shop/steel/"}
        for name, url in (
            ("sort", "?sort=price_asc"),
            ("page", "?page=2"),
            ("filter", "?discount=10"),
        ):
            context, page = visit(browser, base, {**shop, "url": shop["url"] + url}, "desktop")
            lines.append(
                (f"Shop, {name} changed", ["cards fade"] if page.evaluate(count) else [], "")
            )
            context.close()
        context, page = visit(browser, base, shop, "desktop")
        first = page.evaluate(count)
        page.evaluate("location.href = '/shop/steel/'")
        page.wait_for_timeout(300)
        page.wait_for_load_state("load")
        again = page.evaluate(count)
        bad = [] if first and not again else [f"first {first}, filters cleared {again}"]
        lines.append(("Shop, opened, then filters cleared", bad, ""))
        context.close()
        orders = items["Order history"]
        context, page = visit(browser, base, orders, "phone")
        first = page.evaluate(count)
        bad = [] if first else ["no card fades up"]
        for step in ("Next", "Previous"):
            page.click(f".pagination__step:has-text('{step}')")
            page.wait_for_load_state("load")
            page.wait_for_timeout(300)
            if page.evaluate(count):
                bad.append(f"cards fade after {step}")
        lines.append(("Order history, opened, then its pages", bad, f"{first} fade up"))
        context.close()
        hub = items["Interiors"]
        context, page = visit(browser, base, {**hub, "url": hub["url"] + "#enquiry"}, "desktop")
        page.wait_for_timeout(300)
        lines.append(("Link to #enquiry shows at once", page.evaluate(HIDDEN), ""))
        context.close()
        context, page = visit(browser, base, {**hub, "url": "/"}, "phone")
        page.mouse.wheel(0, 1)
        page.evaluate("scrollTo(0, document.querySelector('.band').offsetTop)")
        page.wait_for_timeout(1700)
        above = page.evaluate(
            "() => [...document.querySelectorAll('.motion-rise')]"
            ".filter((el) => el.getBoundingClientRect().bottom <= 0).length"
        )
        lines.append(("A jump down leaves nothing hidden above", [above] if above else [], ""))
        context.close()
        context, page = visit(browser, base, shop, "desktop")
        page.hover(".product-card")
        page.wait_for_timeout(700)
        scale = page.evaluate(
            "() => getComputedStyle(document.querySelector('.product-card .pic')).scale"
        )
        lines.append(("Hover zoom is 104%", [] if scale == "1.04" else [scale], ""))
        context.close()
        browser.close()
    return lines


# The two halves of the home page's opening: where the first picture ends and the second starts.
EDGES = """() => ['.paths__media--1', '.paths__media--2'].map((s, n) => {
  const b = document.querySelector(s).getBoundingClientRect();
  return Math.round((n ? b.left : b.right) / document.documentElement.clientWidth * 100);
})"""
# How far each picture has moved from where it stands without the panel widening.
PICTURES = """() => [...document.querySelectorAll('.paths__media .pic')].map((pic) => {
  const b = pic.getBoundingClientRect();
  return b.left + b.width / 2;
})"""
RUNNING = """(selector) => document.getAnimations().filter((a) =>
  a.effect.target && a.effect.target.closest(selector) && a.animationName)
  .map((a) => [a.animationName, a.effect.getTiming().iterations === Infinity])"""


def signals(base, items):
    """The four controls and status signals of DESIGN.md section 13."""
    lines = []

    def say(name, ok, detail=""):
        lines.append((name, [] if ok else [detail or "wrong"], ""))

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        # 1. The opening panels
        for calm in (False, True):
            options = {"reduced_motion": "reduce"} if calm else {}
            context, page = visit(browser, base, items["Home"], "desktop", **options)
            words = "with reduced motion they stay still" if calm else "widen"
            wide = ([50, 50], [50, 50]) if calm else ([55, 50], [50, 45])
            rest, before = page.evaluate(EDGES), page.evaluate(PICTURES)
            for n in (1, 2):
                for how in ("hover", "focus"):
                    target = f".path--{n} .btn"
                    page.locator(target).scroll_into_view_if_needed()
                    page.hover(target) if how == "hover" else page.focus(target)
                    page.wait_for_timeout(350)
                    middle = page.evaluate(PICTURES)
                    page.wait_for_timeout(500)
                    edges = page.evaluate(EDGES)
                    say(f"Panels {words}, {n}, {how}", edges == wide[n - 1], f"{edges}")
                    moved = max(abs(a - b) for a, b in zip(middle, before, strict=True))
                    say(f"  its picture stands still, {n}, {how}", moved < 1.5, f"{moved:.1f} px")
                    page.mouse.move(2, 2)
                    page.evaluate("document.activeElement.blur()")
                    page.wait_for_timeout(900)
            say("Panels go back to half each", rest == page.evaluate(EDGES) == [50, 50], f"{rest}")
            context.close()
        context, page = visit(
            browser, base, items["Home"], "desktop", has_touch=True, is_mobile=True
        )
        page.focus(".path--1 .btn")
        page.wait_for_timeout(900)
        say("Panels stay still without a mouse", page.evaluate(EDGES) == [50, 50])
        context.close()

        # 2. The phone's bars
        for name, bar in (
            ("Cart", ".cart-bar"),
            ("Product in stock", ".buy-bar"),
            ("Interiors", ".in-bar"),
        ):
            for calm in (False, True):
                options = {"reduced_motion": "reduce"} if calm else {}
                context, page = visit(browser, base, items[name], "phone", **options)
                page.set_viewport_size(SHORT)
                page.evaluate(
                    "([bar]) => { window.bars = []; document.addEventListener('animationstart',"
                    " (e) => e.target.matches(bar) && window.bars.push(e.animationName)); }",
                    [bar],
                )
                for _ in range(120):
                    page.evaluate("scrollBy(0, 100)")
                    page.wait_for_timeout(60)
                    if page.locator(f"{bar}.is-shown").count():
                        break
                page.wait_for_timeout(350)
                played = page.evaluate("window.bars")
                if not page.locator(bar).count():
                    say(f"Bar {bar}", False, f"not on {page.url}")
                    context.close()
                    continue
                place = page.evaluate(
                    "(bar) => innerHeight - document.querySelector(bar)"
                    ".getBoundingClientRect().bottom",
                    bar,
                )
                ok = played == ([] if calm else ["bar-up"]) and abs(place) < 1
                say(f"Bar {bar}{', reduced motion' if calm else ''}", ok, f"{played}, {place}")
                context.close()

        # 3. The tick, 4. the progress line and the pulse
        for calm in (False, True):
            options = {"reduced_motion": "reduce"} if calm else {}
            words = ", reduced motion" if calm else ""
            record = """window.played = []; document.addEventListener('animationstart', (e) =>
              window.played.push(e.animationName + (e.pseudoElement || '')), true);"""
            for name, size, wanted in (
                ("Order placed", "phone", {"tick-draw"}),
                ("Order placed", "desktop", {"tick-draw"}),
                ("Tracking, dispatched", "phone", {"line-down::after", "step-pulse::after"}),
                ("Tracking, dispatched", "desktop", {"line-across::after", "step-pulse::after"}),
            ):
                item = {**items[name], "before": record}
                context, page = visit(browser, base, item, size, **options)
                page.locator(".co-done__tick, .co-progress").first.scroll_into_view_if_needed()
                page.wait_for_timeout(300)
                shown = page.evaluate(
                    "() => [...document.querySelectorAll('.co-done *, .co-status *')]"
                    ".every((el) => getComputedStyle(el).opacity === '1')"
                )
                page.wait_for_timeout(1500)
                played = page.evaluate("window.played")
                ok = set(played) == (set() if calm else wanted) and shown
                say(f"{name}, {size}{words}", ok, f"{played}, all shown: {shown}")
                going = page.evaluate(RUNNING, ".co-done, .co-status")
                endless = [["step-pulse", True]] if "Tracking" in name and not calm else []
                say(f"  what still moves after it{words}", going == endless, f"{going}")
                context.close()
        browser.close()
    return lines


# The account menu and what is open beside it.
MENU = """() => {
  const q = (s) => document.querySelector(s), panel = q("[data-account-panel]");
  const box = panel.getBoundingClientRect(), root = document.documentElement;
  return {
    open: panel.checkVisibility() && q("[data-account-toggle]").ariaExpanded === "true",
    mega: [...document.querySelectorAll("[data-mega-panel]")].some((p) => p.checkVisibility()),
    focus: document.activeElement.textContent.trim(),
    icon: document.activeElement === q("[data-account-toggle]"),
    cart: document.activeElement === q(".site-header__cart"),
    full: box.left === 0 && Math.round(box.width) === root.clientWidth,
    wide: root.scrollWidth > root.clientWidth, y: Math.round(scrollY), path: location.pathname,
    dialog: !!q("[data-auth-dialog][open]"), state: history.state,
  };
}"""


def menus(base, items):
    """The header's account menu (docs/DESIGN.md, "Account menu"): mouse, keyboard and phone."""
    lines = []
    icon, item = "[data-account-toggle]", ".account-menu__item"

    def say(name, page, wait=60, **wanted):
        page.wait_for_timeout(wait)
        state = page.evaluate(MENU)
        wrong = {k: state[k] for k, v in wanted.items() if state[k] != v}
        lines.append((f"Account menu: {name}", [f"{wrong}"] if wrong else [], ""))

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context, page = visit(browser, base, items["Home"], "desktop")
        page.evaluate(
            "() => { window.played = []; document.addEventListener('animationstart',"
            " (e) => window.played.push(e.animationName)); }"
        )
        page.hover(icon)
        say("hover waits", page, 40, open=False)
        say("hover opens", page, 250, open=True)
        played = page.evaluate("window.played")
        lines.append(
            ("Account menu: the mega menu's motion", [] if "mega-in" in played else [played], "")
        )
        box = page.locator(icon).bounding_box()
        below = box["y"] + box["height"]
        for step in range(1, 9):
            page.mouse.move(box["x"] + 20, below + step * 2)
            page.wait_for_timeout(90)
        say("the way down keeps it open", page, 300, open=True)
        page.mouse.move(300, 600)
        say("leaving waits", page, 100, open=True)
        say("leaving closes it", page, 350, open=False)
        page.hover(icon)
        page.wait_for_timeout(250)
        page.click(icon)
        say("a click keeps a hovered menu", page, open=True)
        page.click(icon)
        say("a second click closes it", page, open=False)
        page.click(icon)
        page.mouse.move(300, 110)
        page.hover(".site-nav__link")
        say("the mega menu takes over", page, 250, open=False, mega=True)
        page.hover(icon)
        say("and the other way round", page, 250, open=True, mega=False)
        page.mouse.click(300, 700)
        say("a click outside closes it", page, open=False)
        page.mouse.move(300, 600)
        page.focus(icon)
        for key, words in (
            ("Enter", "Sign in"),
            ("ArrowDown", "Create an account"),
            ("End", "Track an order"),
            ("ArrowDown", "Sign in"),
            ("ArrowUp", "Track an order"),
            ("Home", "Sign in"),
        ):
            page.keyboard.press(key)
            say(f"{key} goes to {words}", page, open=True, focus=words)
        page.keyboard.press("Escape")
        say("Escape goes back to the icon", page, open=False, icon=True)
        for key in ("Space", "ArrowDown"):
            page.keyboard.press(key)
            say(f"{key} opens it", page, open=True, focus="Sign in")
            page.keyboard.press("Tab")
            say(f"Tab leaves it, after {key}", page, open=False, cart=True)
            page.focus(icon)
        page.keyboard.press("Enter")
        page.keyboard.press("Enter")
        page.wait_for_selector("[data-auth-dialog][open]")
        say("Sign in opens the pop-up", page, open=False, dialog=True, path="/")
        page.keyboard.press("Escape")
        say("and focus comes back to the icon", page, dialog=False, icon=True)
        context.close()

        options = {"has_touch": True, "is_mobile": True}
        context, page = visit(browser, base, items["Contact"], "phone", **options)
        page.evaluate("scrollTo(0, 400)")
        page.tap(icon)
        say("phone, tap opens it full width", page, 300, open=True, full=True, wide=False)
        page.tap(icon)
        say("phone, a second tap closes it", page, 200, open=False, state=None, y=400)
        page.tap(icon)
        page.touchscreen.tap(200, 700)
        say("phone, a tap outside closes it", page, 200, open=False, state=None, y=400)
        page.tap(icon)
        page.keyboard.press("Escape")
        say("phone, Escape closes it", page, 200, open=False, state=None, icon=True)
        page.tap(icon)
        page.evaluate("scrollTo(0, 600)")
        page.evaluate("history.back()")
        say("phone, Back closes it and stays", page, 300, open=False, path="/contact/", y=600)
        page.tap(icon)
        page.tap(f"{item}:text('Track')")
        page.wait_for_url("**/track/")
        page.go_back(wait_until="load")
        say("phone, Back from its link", page, 500, open=False, path="/contact/", state=None)
        page.tap(icon)
        page.tap(f"{item}:text('Sign in')")
        page.wait_for_selector("[data-auth-dialog][open]")
        say("phone, Sign in opens the pop-up", page, 200, open=False, dialog=True, state=None)
        context.close()

        context, page = visit(
            browser, base, items["Contact"], "phone", reduced_motion="reduce", **options
        )
        page.tap(icon)
        moving = page.evaluate(RUNNING, ".account-menu")
        lines.append(("Account menu: still with reduced motion", [moving] if moving else [], ""))
        context.close()
        context, page = visit(browser, base, items["Contact"], "desktop", java_script_enabled=False)
        page.focus(icon)
        link = page.locator(f"{item}:text('Sign in')")
        ok = (
            link.is_visible()
            and link.get_attribute("href") == "/accounts/login/?next=%2Fcontact%2F"
        )
        lines.append(("Account menu: without JavaScript", [] if ok else ["no links"], ""))
        context.close()

        # Signed in: the name, then Log out.
        context, page = visit(browser, base, items["Payment"], "desktop")
        page.goto(base + "/contact/")
        page.click(icon)
        say("signed in", page, open=True)
        page.click(f"{item}:text('Log out')")
        page.wait_for_url(base + "/")
        words = page.locator("main").inner_text()
        label = page.get_attribute(icon, "aria-label")
        ok = "You've signed out" in words and label == "Account"
        lines.append(("Account menu: Log out", [] if ok else [label], ""))
        context.close()
        browser.close()
    return lines


def main() -> int:
    setup_test_environment(debug=False)
    connection.creation.create_test_db(verbosity=0, autoclobber=True, serialize=False)
    failed = 0
    try:
        with override_settings(ALLOWED_HOSTS=["127.0.0.1"], SHOW_SAMPLE_CONTENT=True):
            built = layout_check.Pages().list
            items = {name: find(built, name) for name in PAGES}
            from catalog import sample as catalog

            in_stock = next(
                product.slug
                for product in catalog.sample_products()
                if all(v.available for v in catalog.product_page(product.slug).variants)
            )
            items["Product in stock"] = {**items["Product"], "url": f"/product/{in_stock}/"}
            server = LiveServerThread("127.0.0.1", StaticFilesHandler)
            server.daemon = True
            server.start()
            server.is_ready.wait()
            try:
                base = f"http://127.0.0.1:{server.port}"
                todo = [(items[name], moves) for name, moves in PAGES.items()]
                with ThreadPoolExecutor(3) as pool:  # browsers at a time
                    jobs = [pool.submit(part, todo[n::3], base) for n in range(3)]
                    jobs.append(pool.submit(extras, base, items))
                    jobs.append(pool.submit(signals, base, items))
                    jobs.append(pool.submit(menus, base, items))
                    lines = [line for job in jobs for line in job.result()]
            finally:
                server.terminate()
        for name, problems, note in lines:
            failed += bool(problems)
            result = "FAIL" if problems else "ok  "
            print(f"  {result}  {name}  {'; '.join(map(str, problems)) or note}")
    finally:
        connections.close_all()
        connection.creation.destroy_test_db("layout_check", verbosity=0)
        teardown_test_environment()
    print(f"\n{len(lines)} checks, {failed} failed.")
    return 1 if failed else 0


def find(pages, name):
    """The page of that name, or the first whose name starts with it."""
    plain = [p for p in pages if p["url"] and not p["html"] and not p["press"]]
    plain.sort(key=lambda p: p["name"] != name)
    return next(p for p in plain if p["name"].startswith(name))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
