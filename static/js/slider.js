/* The home page's banner slider (templates/home/banner.html; docs/DESIGN.md section 8.0).
   Loaded only with two or more slides. Without it the first slide shows, the others are listed
   under it, and the controls stay hidden.

   - The current slide's line fills in amber over 6.5 seconds (home-night.css); when it is full,
     the next slide fades in. The line is the clock, so what stops the line stops the slides:
     the pause button, the mouse over the slider, keyboard focus in it, a finger on it, a hidden
     tab, and the slider off screen.
   - Previous, next and pause buttons, the lines (each a button), Left and Right arrow keys, and
     a sideways swipe.
   - Hidden slides are inert and not drawn. Screen readers hear a change only when the visitor
     makes it. When the slide that holds the focus goes, its button's focus moves to the new one.
   - The other slides' pictures load once the page has loaded.
   - With reduced motion nothing plays, fades or zooms, so there is no pause button. */
(function () {
  "use strict";

  var FADE = 900;

  function setUp(root) {
    var track = root.querySelector("[data-slider-track]");
    var slides = Array.prototype.slice.call(root.querySelectorAll("[data-slide]"));
    var controls = root.querySelector("[data-slider-controls]");
    var say = root.querySelector("[data-slider-say]");
    var n = slides.length;
    if (n < 2 || !track || !controls || !say) return;
    var marks = Array.prototype.slice.call(controls.querySelectorAll("[data-slider-mark]"));
    var pause = controls.querySelector("[data-slider-pause]");
    var still = window.matchMedia("(prefers-reduced-motion: reduce)");

    var at = 0; // the slide showing
    var turn = 0; // counts requests, so only the latest one is carried out
    var wanted = 0; // the slide asked for, which may still be loading
    var fade = null;

    /* The other slides' pictures wait in templates, so nothing is fetched until this. */
    function loadAll() {
      root.querySelectorAll("template[data-slide-picture]").forEach(function (template) {
        var picture = template.content.cloneNode(true);
        picture.querySelector("img").loading = "eager";
        template.replaceWith(picture);
      });
    }

    function paint() {
      slides.forEach(function (slide, i) {
        slide.classList.toggle("is-on", i === at);
        slide.inert = i !== at;
      });
      marks.forEach(function (mark, i) {
        mark.classList.toggle("is-now", i === at);
        if (i === at) mark.firstElementChild.setAttribute("aria-current", "true");
        else mark.firstElementChild.removeAttribute("aria-current");
      });
    }

    function endFade() {
      if (fade) fade.cancel();
      fade = null;
      slides.forEach(function (slide) {
        slide.classList.remove("was-on");
      });
    }

    /* The picture is decoded first, waiting at most 1.2 s. */
    function ready(slide) {
      var img = slide.querySelector("img");
      return Promise.race([
        img && img.decode ? img.decode().catch(function () {}) : Promise.resolve(),
        new Promise(function (done) {
          window.setTimeout(done, 1200);
        }),
      ]);
    }

    function swap(to, byHand) {
      var old = slides[at];
      var next = slides[to];
      var hadFocus = old.contains(document.activeElement);
      endFade();
      at = to;
      paint();
      if (hadFocus) next.querySelector("a").focus({ preventScroll: true });
      if (byHand) {
        say.textContent =
          "Slide " + (to + 1) + " of " + n + ": " + next.querySelector("h2").textContent;
      }
      if (still.matches || !next.animate) return;
      old.classList.add("was-on"); // stays under the new slide until it has faded in
      var mine = next.animate([{ opacity: 0 }, { opacity: 1 }], { duration: FADE, easing: "ease" });
      fade = mine;
      mine.onfinish = function () {
        if (fade === mine) endFade();
      };
    }

    function go(to, byHand) {
      wanted = (to + n) % n;
      turn += 1;
      if (wanted === at) return;
      var mine = turn;
      var target = wanted;
      loadAll();
      ready(slides[target]).then(function () {
        if (mine === turn) swap(target, byHand);
      });
    }

    controls.querySelector("[data-slider-prev]").addEventListener("click", function () {
      go(wanted - 1, true);
    });
    controls.querySelector("[data-slider-next]").addEventListener("click", function () {
      go(wanted + 1, true);
    });
    marks.forEach(function (mark, i) {
      mark.firstElementChild.addEventListener("click", function () {
        go(i, true);
      });
    });
    root.addEventListener("keydown", function (event) {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      if (event.key === "ArrowRight") go(wanted + 1, true);
      else if (event.key === "ArrowLeft") go(wanted - 1, true);
      else return;
      event.preventDefault();
    });

    pause.addEventListener("click", function () {
      var paused = root.classList.toggle("is-paused");
      pause.setAttribute("aria-label", paused ? "Play slides" : "Pause slides");
    });
    function showPause() {
      pause.hidden = still.matches;
    }
    if (still.addEventListener) still.addEventListener("change", showPause);

    // The clock: a full line opens the next slide.
    controls.addEventListener("animationend", function (event) {
      if (event.animationName === "slide-fill") go(at + 1, false);
    });

    /* The clock waits while any of these holds it. */
    var holds = new Set();
    function hold(key, on) {
      if (on) holds.add(key);
      else holds.delete(key);
      root.classList.toggle("is-holding", holds.size > 0);
    }
    root.addEventListener("pointerenter", function (event) {
      if (event.pointerType === "mouse") hold("mouse", true);
    });
    root.addEventListener("pointerleave", function () {
      hold("mouse", false);
    });
    root.addEventListener("focusin", function (event) {
      if (event.target.matches(":focus-visible")) hold("focus", true);
    });
    root.addEventListener("focusout", function (event) {
      if (!root.contains(event.relatedTarget)) hold("focus", false);
    });
    document.addEventListener("visibilitychange", function () {
      hold("tab", document.hidden);
    });
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(
        function (entries) {
          hold("away", !entries[entries.length - 1].isIntersecting);
        },
        { threshold: 0.25 }
      ).observe(root);
    }

    /* A sideways swipe with a finger or pen. The page still scrolls up and down (home-night.css:
       touch-action). */
    var swipe = null;
    var swiped = false;
    track.addEventListener("pointerdown", function (event) {
      swiped = false;
      if (event.pointerType === "mouse" || !event.isPrimary) return;
      swipe = { id: event.pointerId, x: event.clientX, y: event.clientY };
      hold("touch", true);
    });
    function lift(event) {
      if (!swipe || event.pointerId !== swipe.id) return;
      var dx = event.clientX - swipe.x;
      var dy = event.clientY - swipe.y;
      swipe = null;
      hold("touch", false);
      if (event.type === "pointercancel" || Math.abs(dx) < 40) return;
      if (Math.abs(dx) < 1.5 * Math.abs(dy)) return;
      swiped = true;
      go(wanted + (dx < 0 ? 1 : -1), true);
    }
    window.addEventListener("pointerup", lift);
    window.addEventListener("pointercancel", lift);
    // A swipe that ends on the button must not open its page.
    track.addEventListener(
      "click",
      function (event) {
        if (!swiped) return;
        swiped = false;
        event.preventDefault();
        event.stopPropagation();
      },
      true
    );

    paint();
    showPause();
    controls.hidden = false;
    if (document.readyState === "complete") loadAll();
    else window.addEventListener("load", loadAll);
  }

  document.querySelectorAll("[data-slider]").forEach(setUp);
})();
