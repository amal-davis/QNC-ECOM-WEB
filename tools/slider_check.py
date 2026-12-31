r"""The banner slider, tried in a real browser: dragging, the clock, keys and the phone layout.

Run by hand from the project folder after any change to the slider, with Docker's MySQL and
Redis running (docs/DESIGN.md section 8.0). Not part of the test suite. It needs the same browser
as tools/layout_check.py and shares its test database, so don't run the two together:

    .venv\Scripts\python tools\slider_check.py

It takes no screenshots. It prints one line for each check and exits with 1 if any fails.
"""

import sys
import time

import layout_check  # noqa: F401  sets up Django, with a test database and cache of its own
from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.db import connection, connections
from django.test import override_settings
from django.test.testcases import LiveServerThread
from django.test.utils import setup_test_environment, teardown_test_environment
from playwright.sync_api import sync_playwright

STATE = """() => {
  const slides = [...document.querySelectorAll('[data-slide]')];
  return {
    on: slides.findIndex((s) => s.classList.contains('is-on')) + 1,
    drawn: slides.filter((s) => getComputedStyle(s).visibility === 'visible').length,
    inert: slides.filter((s) => s.inert).length,
    moved: slides.filter((s) => s.style.transform).length,
    x: Math.round(document.querySelector('.slide.is-on').getBoundingClientRect().left),
    said: document.querySelector('[data-slider-say]').textContent,
    selected: String(getSelection()),
    held: document.querySelector('.slider').classList.contains('is-holding'),
    cursor: getComputedStyle(document.querySelector('.slider__track')).cursor,
    path: location.pathname,
  };
}"""
# How full the current line is, 0 to 1, and how far down the page is.
LINE = """() => {
  const a = document.getAnimations().find((a) => a.animationName === 'slide-fill');
  return a ? a.effect.getComputedTiming().progress : null;
}"""
LAYOUT = """() => {
  const q = (s) => document.querySelector(s), r = (e) => e.getBoundingClientRect();
  const slide = q('.slide.is-on'), text = r(slide.querySelector('.slide__text'));
  const pic = r(slide.querySelector('.slide__media')), box = r(slide), row = r(q('.slider__row'));
  const h1 = document.createRange();
  h1.selectNodeContents(q('#home-title'));
  const first = r(slide.querySelector('.slide__text').firstElementChild);
  return {
    height: Math.round(box.height), wanted: innerHeight - r(q('.site-header')).height,
    filled: Math.abs(pic.height - box.height) < 1 && Math.abs(pic.width - box.width) < 1,
    top: text.top - box.top, h1Clear: h1.getBoundingClientRect().bottom <= first.top + 1,
    apart: row.top - text.bottom, inside: box.bottom - row.bottom,
    src: slide.querySelector('img').currentSrc.split('/').pop(),
    taps: Math.min(...[...document.querySelectorAll('.slider__controls button')]
      .filter((b) => !b.hidden).flatMap((b) => [r(b).width, r(b).height])),
    rowInside: row.left >= 0 && row.right <= innerWidth + 0.5,
  };
}"""

failed = []


def check(name, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}{'' if ok else f'  {detail}'}")
    if not ok:
        failed.append(name)


class Visit:
    def __init__(self, browser, url, width=1280, height=800, touch=False, calm=False):
        self.context = browser.new_context(
            viewport={"width": width, "height": height},
            has_touch=touch,
            is_mobile=touch,
            reduced_motion="reduce" if calm else "no-preference",
        )
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(url)
        self.page.wait_for_selector("[data-slider-controls]:not([hidden])")
        self.cdp = self.context.new_cdp_session(self.page)
        self.width = width

    def state(self):
        return self.page.evaluate(STATE)

    def wait(self, ms):
        self.page.wait_for_timeout(ms)

    def mouse(self, x, y, dx, dy=0, steps=12, pause=20, stop=150, up=True):
        """A drag with the mouse; stop is how long it rests before letting go."""
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        for i in range(1, steps + 1):
            self.page.mouse.move(x + dx * i / steps, y + dy * i / steps)
            self.wait(pause)
        self.wait(stop)
        if up:
            self.page.mouse.up()

    def flick(self, x, y, dx):
        """A drag of 60 ms. The times are given, so a slow computer doesn't change its speed."""

        def send(kind, part, ms):
            event = {"type": kind, "x": x + dx * part, "y": y, "button": "left", "clickCount": 1}
            event |= {"buttons": 0 if kind == "mouseReleased" else 1, "timestamp": now + ms / 1000}
            self.cdp.send("Input.dispatchMouseEvent", event)

        self.page.mouse.move(x, y)
        now = time.time()
        send("mousePressed", 0, 0)
        for i in range(1, 5):
            send("mouseMoved", i / 4, i * 15)
        send("mouseReleased", 1, 62)

    def finger(self, x, y, dx, dy=0, steps=10, pause=20, stop=150):
        def send(kind, points):
            self.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

        send("touchStart", [{"x": x, "y": y}])
        for i in range(1, steps + 1):
            send("touchMove", [{"x": x + dx * i / steps, "y": y + dy * i / steps}])
            self.wait(pause)
        self.wait(stop)
        send("touchEnd", [])


def check_mouse(browser, url):
    print("Mouse, 1280 px")
    v = Visit(browser, url)
    check("the cursor is a grabbing hand's", v.state()["cursor"] == "grab")
    v.mouse(900, 400, -300, up=False)
    s = v.state()
    check("the slide follows the pointer", s["x"] == -300 and s["drawn"] == 2, s)
    check("the cursor grabs", s["cursor"] == "grabbing", s)
    before = v.page.evaluate(LINE)
    v.wait(500)
    after = v.page.evaluate(LINE)
    waits = before is not None and after == before
    check("autoplay waits during the drag", waits, (before, after))
    v.page.mouse.up()
    v.wait(700)
    s = v.state()
    check("past 15% it snaps to the next slide", (s["on"], s["x"], s["moved"]) == (2, 0, 0), s)
    check("only that slide is drawn and reachable", (s["drawn"], s["inert"]) == (1, 2), s)
    check("the change is announced", s["said"].startswith("Slide 2 of 3: "), s)
    v.mouse(400, 400, 300)
    v.wait(700)
    check("dragging right opens the previous one", v.state()["on"] == 1)
    v.mouse(900, 400, -150)
    v.wait(700)
    s = v.state()
    check("under 15% it springs back", (s["on"], s["x"], s["moved"], s["drawn"]) == (1, 0, 0, 1), s)
    v.flick(900, 400, -90)
    v.wait(700)
    check("a quick flick changes the slide", v.state()["on"] == 2)
    v.mouse(900, 400, 0, dy=-200)
    v.wait(300)
    check("a drag up or down does nothing", v.state()["on"] == 2)

    box = v.page.locator(".slide.is-on a").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    v.mouse(x, y, 40)
    v.wait(500)
    s = v.state()
    check("a drag on the button doesn't open its page", (s["path"], s["on"]) == ("/", 2), s)
    v.mouse(x, y, 260)
    v.wait(700)
    s = v.state()
    check("nor does one that changes the slide", (s["path"], s["on"]) == ("/", 1), s)
    box = v.page.locator(".slide.is-on h2").bounding_box()
    v.mouse(box["x"] + 5, box["y"] + 10, 150)
    v.wait(500)
    check("no text is selected", v.state()["selected"] == "", v.state())

    v.page.mouse.move(640, 5)  # off the slider
    v.wait(1500)
    v.page.mouse.move(640, 400)
    v.wait(100)
    before = v.page.evaluate(LINE)
    v.wait(500)
    after = v.page.evaluate(LINE)
    waits = before is not None and after == before
    check("the mouse over the slider holds the clock", waits, (before, after))
    v.mouse(900, 400, -60)
    v.wait(600)
    v.page.mouse.move(640, 5)
    v.wait(100)
    line = v.page.evaluate(LINE)
    check("the timer starts again after a drag", line is not None and line < 0.1, line)

    v.page.click("[data-slider-next]")
    v.wait(1200)
    on = v.state()["on"]
    v.page.keyboard.press("ArrowLeft")
    v.wait(1200)
    check("buttons and arrow keys still work", (on, v.state()["on"]) == (2, 1), on)
    v.page.mouse.move(640, 5)
    v.wait(100)
    before = v.page.evaluate(LINE)
    v.wait(500)
    after = v.page.evaluate(LINE)
    waits = before is not None and after == before
    check("keyboard focus holds the clock", waits, (before, after))
    v.page.evaluate("document.activeElement.blur()")
    v.wait(100)
    let_go = not v.state()["held"]
    v.page.keyboard.press("Shift+Tab")
    v.wait(100)
    check("so does the Tab key's focus, until it leaves", let_go and v.state()["held"], let_go)
    v.page.click("[data-slider-pause]")
    v.wait(300)
    check("the pause button stops it", v.page.evaluate(LINE) is None)
    v.page.click("[data-slider-pause]")
    v.page.click("[data-slider-mark]:nth-child(3) button")
    v.wait(1200)
    check("so do the lines", v.state()["on"] == 3)
    v.page.click(".slide.is-on a")
    v.page.wait_for_url("**/home-interior/")
    check("a plain click still opens the page", v.page.url.endswith("/home-interior/"))
    check("no script errors", not v.errors, v.errors)
    v.context.close()


def check_calm(browser, url):
    print("Reduced motion")
    v = Visit(browser, url, calm=True)
    v.mouse(900, 400, -300)
    s = v.state()
    moving = v.page.evaluate("document.getAnimations().length")
    check("a drag jumps into place", (s["on"], s["x"], moving) == (2, 0, 0), (s, moving))
    v.mouse(900, 400, -100)
    s = v.state()
    check("a short one jumps back", (s["on"], s["x"], s["moved"]) == (2, 0, 0), s)
    check("nothing plays", v.page.evaluate(LINE) is None)
    v.context.close()


def check_finger(browser, url):
    print("Finger, 390 px")
    v = Visit(browser, url, 390, 844, touch=True)
    v.finger(320, 500, -200, 20)
    v.wait(700)
    check("a swipe left opens the next slide", v.state()["on"] == 2, v.state())
    v.finger(80, 500, 200, 20)
    v.wait(700)
    check("a swipe right opens the previous one", v.state()["on"] == 1)
    v.finger(300, 500, -45)
    v.wait(700)
    s = v.state()
    check("a short swipe springs back", (s["on"], s["x"], s["moved"]) == (1, 0, 0), s)
    box = v.page.locator(".slide.is-on a").bounding_box()
    v.finger(box["x"] + box["width"] - 10, box["y"] + 20, -150)
    v.wait(700)
    s = v.state()
    check("a swipe on the button doesn't open its page", (s["path"], s["on"]) == ("/", 2), s)
    v.finger(200, 600, 15, -300)
    v.wait(400)
    scrolled = v.page.evaluate("scrollY")
    check("up and down scrolls the page", scrolled > 200 and v.state()["on"] == 2, scrolled)
    check("no script errors", not v.errors, v.errors)
    v.context.close()


def check_layout(browser, url):
    print("Layout, each slide, normal and large text")
    for width, height in (
        *((320, 568), (360, 640), (390, 844), (430, 932), (599, 900)),
        *((600, 900), (768, 1024), (900, 700)),
    ):
        v = Visit(browser, url, width, height, touch=True, calm=True)
        for size in ("100%", "125%"):
            v.page.evaluate("(s) => { document.documentElement.style.fontSize = s; }", size)
            for number in (1, 2, 3):
                v.page.evaluate(
                    "(n) => document.querySelectorAll('[data-slider-mark] button')[n].click()",
                    number - 1,
                )
                v.page.wait_for_selector(f"[data-slide]:nth-child({number}).is-on")
                v.page.wait_for_function(
                    "document.querySelector('.slide.is-on img').currentSrc !== ''"
                )
                m = v.page.evaluate(LAYOUT)
                phone = width < 600
                least = max(600, min(m["wanted"], 780)) if phone else 560
                right = [
                    m["height"] >= least - 1 and (size != "100%" or m["height"] <= least + 1),
                    m["filled"] and ("-phone-" in m["src"]) is phone,
                    m["top"] < 110 and m["h1Clear"],
                    m["apart"] >= 0 and 0 <= m["inside"] <= 60,
                    m["taps"] >= 44 and m["rowInside"],
                ]
                check(f"{width} px, {size}, slide {number}", all(right), (right, m))
        v.context.close()


def main() -> int:
    setup_test_environment(debug=False)
    with override_settings(SHOW_SAMPLE_CONTENT=True, ALLOWED_HOSTS=["*"]):
        connection.creation.create_test_db(verbosity=0, autoclobber=True, serialize=False)
        server = None
        try:
            server = LiveServerThread("127.0.0.1", StaticFilesHandler)
            server.daemon = True
            server.start()
            server.is_ready.wait()
            if server.error:
                raise server.error
            url = f"http://127.0.0.1:{server.port}/"
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                for part in (check_mouse, check_calm, check_finger, check_layout):
                    part(browser, url)
                browser.close()
        finally:
            if server:
                server.terminate()
            connections.close_all()
            connection.creation.destroy_test_db("layout_check", verbosity=0)
            teardown_test_environment()
    print(f"\n{len(failed)} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
