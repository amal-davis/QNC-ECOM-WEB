/* The home page's banner slider (templates/home/banner.html; docs/DESIGN.md section 8.0).
   Loaded only with two or more slides. Without it the first slide shows, the others are listed
   under it, and the controls stay hidden.

   - The current slide's line fills in amber over 6.5 seconds (home-night.css); when it is full,
     the next slide fades in. The line is the clock, so what stops the line stops the slides:
     the pause button, the mouse over the slider, keyboard focus in it, a drag, a hidden tab, and
     the slider off screen. After a drag the line starts again.
   - Previous, next and pause buttons, the lines (each a button), Left and Right arrow keys, and
     dragging with the mouse, a finger or a pen: the slide follows, and on letting go the next
     or previous one snaps into place after 15% of the width or a quick flick; otherwise the
     slide springs back.
   - Hidden slides are inert and not drawn. Screen readers hear a change only when the visitor
     makes it. When the slide that holds the focus goes, its button's focus moves to the new one.
   - The other slides' pictures load once the page has loaded.
   - With reduced motion nothing plays, fades or zooms, so there is no pause button. A drag still
     follows the hand, then jumps into place. */
(function () {
  "use strict";

  var FADE = 900; // ms
  var SLOP = 8; // px before a press becomes a drag
  var SNAP = 0.15; // of the width
  var FLICK = 0.45; // px a ms, over the last 100 ms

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

    /* Makes the slide the current one, at once. */
    function place(to, byHand) {
      var old = slides[at];
      var next = slides[to];
      var hadFocus = old.contains(document.activeElement);
      endFade();
      at = to;
      wanted = to;
      paint();
      if (hadFocus) next.querySelector("a").focus({ preventScroll: true });
      if (byHand) {
        say.textContent =
          "Slide " + (to + 1) + " of " + n + ": " + next.querySelector("h2").textContent;
      }
    }

    function swap(to, byHand) {
      var old = slides[at];
      var next = slides[to];
      place(to, byHand);
      if (still.matches || !next.animate) return;
      old.classList.add("was-on"); // stays under the new slide until it has faded in
      var mine = next.animate([{ opacity: 0 }, { opacity: 1 }], { duration: FADE, easing: "ease" });
      fade = mine;
      mine.onfinish = function () {
        if (fade === mine) endFade();
      };
    }

    function go(to, byHand) {
      if (press && press.live) return; // the hand has the slide
      endDrag();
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
    // Also when a click put the focus here and the keys are used after it.
    root.addEventListener("keydown", function () {
      hold("focus", true);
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

    /* The line starts again from empty. */
    function restartClock() {
      var mark = marks[at];
      mark.classList.remove("is-now");
      void mark.offsetWidth;
      mark.classList.add("is-now");
    }

    /* ---------- Dragging ----------
       Pointer events only. touch-action: pan-y (home-night.css) leaves up and down to the
       browser, which then ends the press with pointercancel. */
    var press = null; // a pointer that is down, and may become a drag
    var landing = null; // finishes the movement after letting go
    var dragged = false; // the click that follows a drag is not a click

    function endDrag() {
      if (landing) landing();
    }

    function shift(slide, x) {
      slide.style.transform = x === null ? "" : "translateX(" + x + "px)";
    }

    /* The slide beside the current one, on the side the drag opens. */
    function neighbour(dx) {
      var to = (at + (dx < 0 ? 1 : -1) + n) % n;
      if (press.to !== to && press.to !== null) {
        slides[press.to].classList.remove("was-on");
        shift(slides[press.to], null);
      }
      press.to = to;
      slides[to].classList.add("was-on");
      return slides[to];
    }

    function start() {
      turn += 1; // a slide still loading no longer opens
      wanted = at;
      endFade();
      loadAll();
      press.live = true;
      press.width = track.offsetWidth;
      root.classList.add("is-dragging");
      hold("drag", true);
      try {
        track.setPointerCapture(press.id);
      } catch (error) {
        // The pointer has already gone.
      }
    }

    function follow() {
      var dx = Math.max(-press.width, Math.min(press.width, press.dx));
      if (!dx) return;
      shift(neighbour(dx), dx + (dx < 0 ? press.width : -press.width));
      shift(slides[at], dx);
    }

    /* How fast the pointer was going when it let go, in px a ms. */
    function speed(event) {
      var recent = press.points.filter(function (point) {
        return event.timeStamp - point.t <= 100;
      });
      if (!recent.length) return 0; // it had stopped
      return (event.clientX - recent[0].x) / Math.max(1, event.timeStamp - recent[0].t);
    }

    function land(open) {
      var from = slides[at];
      var to = press.to;
      var width = press.width;
      var dx = Math.max(-width, Math.min(width, press.dx));
      var side = dx < 0 ? -1 : 1;
      var moves = [];
      root.classList.remove("is-dragging");

      landing = function () {
        landing = null;
        moves.forEach(function (move) {
          move.onfinish = null;
          move.cancel();
        });
        shift(from, null);
        if (to !== null) {
          shift(slides[to], null);
          slides[to].classList.remove("was-on");
        }
        if (open) place(to, true);
        hold("drag", false);
        restartClock();
      };

      if (still.matches || !from.animate || to === null) {
        landing();
        return;
      }
      var left = open ? width - Math.abs(dx) : Math.abs(dx);
      var timing = { duration: 180 + (320 * left) / width, easing: "cubic-bezier(.2,.7,.2,1)" };
      timing.fill = "forwards";
      function move(slide, x, end) {
        var frames = [x, end].map(function (px) {
          return { transform: "translateX(" + px + "px)" };
        });
        moves.push(slide.animate(frames, timing));
      }
      move(from, dx, open ? side * width : 0);
      move(slides[to], dx - side * width, open ? 0 : -side * width);
      moves[1].onfinish = landing;
    }

    track.addEventListener("pointerdown", function (event) {
      if (press || !event.isPrimary || (event.pointerType === "mouse" && event.button !== 0)) return;
      endDrag();
      press = { id: event.pointerId, x: event.clientX, y: event.clientY, dx: 0, to: null };
      press.live = false;
      press.points = [{ x: event.clientX, t: event.timeStamp }];
    });
    window.addEventListener("pointermove", function (event) {
      if (!press || event.pointerId !== press.id) return;
      press.dx = event.clientX - press.x;
      if (!press.live) {
        var dy = Math.abs(event.clientY - press.y);
        if (Math.abs(press.dx) < SLOP && dy < SLOP) return;
        if (Math.abs(press.dx) <= dy) {
          press = null; // mainly up or down: the page's own scroll, or nothing
          return;
        }
        start();
      }
      press.points.push({ x: event.clientX, t: event.timeStamp });
      if (press.points.length > 40) press.points.shift();
      follow();
    });
    function lift(event) {
      if (!press || event.pointerId !== press.id) return;
      if (press.live) {
        var cancelled = event.type === "pointercancel";
        if (!cancelled) press.dx = event.clientX - press.x;
        var fast = cancelled ? 0 : speed(event);
        var far = Math.abs(press.dx) > SNAP * press.width;
        // A flick goes the way it was thrown: back again after a long pull closes the slide.
        var open = Math.abs(fast) > FLICK ? fast * press.dx > 0 : far;
        if (press.dx) follow();
        dragged = true;
        window.setTimeout(function () {
          dragged = false;
        }, 0);
        land(open && !cancelled && press.to !== null);
      }
      press = null;
    }
    window.addEventListener("pointerup", lift);
    window.addEventListener("pointercancel", lift);
    root.addEventListener(
      "click",
      function (event) {
        if (!dragged) return;
        dragged = false;
        event.preventDefault();
        event.stopPropagation();
      },
      true
    );
    // The browser's own dragging of links and pictures would end ours.
    track.addEventListener("dragstart", function (event) {
      event.preventDefault();
    });

    paint();
    showPause();
    controls.hidden = false;
    if (document.readyState === "complete") loadAll();
    else window.addEventListener("load", loadAll);
  }

  document.querySelectorAll("[data-slider]").forEach(setUp);
})();
