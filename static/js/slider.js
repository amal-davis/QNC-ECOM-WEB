/* Banner slider (templates/home/banner.html), from the approved slider design
   (design/slider/slider.js): the same logic, timings and wording, with our class names.
   Loaded only with two or more slides. Without it, the first slide shows and the controls
   stay hidden. See docs/DESIGN.md, "Banner".

   - Numbered lines (each a button), and round pause, previous and next buttons.
   - The current line fills over 6.5 seconds (home.css); when it is full, the next slide
     opens. It waits during a drag, while the mouse is over the banner, during keyboard focus,
     while the tab is hidden and while the banner is off screen. Pause stops it.
   - A new slide opens like a door. Dragging with the mouse or a finger opens the next slide
     (pull left) or the previous one (pull right) as far as you pull; letting go after 18% of
     the width, or a quick flick, changes the slide.
   - Hidden slides are inert. Screen readers hear a change only when the visitor makes it.
   - With reduced motion: no automatic change and no door. */
(function () {
  "use strict";

  function setUp(hero) {
    var track = hero.querySelector("[data-slider-track]");
    var slides = Array.prototype.slice.call(hero.querySelectorAll("[data-slide]"));
    var controls = hero.querySelector("[data-slider-controls]");
    var say = hero.querySelector("[data-slider-say]");
    var n = slides.length;
    if (n < 2 || !track || !controls || !say) return;
    var marks = Array.prototype.slice.call(controls.querySelectorAll(".hero__mark"));
    var pause = controls.querySelector("[data-slider-pause]");

    controls.hidden = false;
    hero.classList.add("is-many");
    var calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var wrap = function (i) {
      return (i + n) % n;
    };
    var at = 0;
    var busy = false;

    function heading(slide) {
      return slide.querySelector("h1, h2").textContent;
    }
    function announce(index) {
      say.textContent = "Slide " + (index + 1) + " of " + n + ": " + heading(slides[index]);
    }

    function still(on) {
      hero.classList.toggle("is-still", on);
      pause.setAttribute("aria-label", on ? "Play slides" : "Pause slides");
    }
    function paint() {
      slides.forEach(function (slide, i) {
        slide.inert = i !== at;
      });
      marks.forEach(function (mark, i) {
        mark.classList.toggle("is-now", i === at);
        mark.firstElementChild.setAttribute("aria-current", i === at ? "true" : "false");
      });
    }
    // How far the new slide is open: 0 closed, 1 fully open. It opens from the side you pull
    // from.
    function gap(p, dir) {
      return dir > 0 ? "inset(0 0 0 " + (1 - p) * 100 + "%)" : "inset(0 " + (1 - p) * 100 + "% 0 0)";
    }
    function lift(next) {
      slides.forEach(function (slide, i) {
        slide.classList.toggle("is-over", slide === next);
        slide.classList.toggle("is-under", i === at && slide !== next);
      });
    }
    function clear() {
      slides.forEach(function (slide) {
        slide.classList.remove("is-over", "is-under");
        slide.style.clipPath = "";
      });
    }
    function settle(to) {
      slides[at].classList.remove("is-on", "is-entering");
      at = to;
      slides[at].classList.add("is-on");
      clear();
      paint();
      busy = false;
    }
    function ready(slide) {
      var img = slide.querySelector("img");
      return Promise.race([
        img && img.decode ? img.decode().catch(function () {}) : Promise.resolve(),
        new Promise(function (ok) {
          window.setTimeout(ok, 1200);
        }),
      ]);
    }

    function go(to, dir, byHand) {
      if (busy || to === at) return;
      busy = true;
      var next = slides[to];
      ready(next).then(function () {
        if (byHand) announce(to);
        if (calm) {
          settle(to);
          return;
        }
        lift(next);
        next.classList.add("is-entering");
        var img = next.querySelector("img");
        if (img) {
          img.animate([{ scale: 1.1 }, { scale: 1 }], {
            duration: 1400,
            easing: "cubic-bezier(.2,.7,.2,1)",
          });
        }
        marks.forEach(function (mark, i) {
          mark.classList.toggle("is-now", i === to);
        });
        var door = next.animate([{ clipPath: gap(0, dir) }, { clipPath: gap(1, dir) }], {
          duration: 950,
          easing: "cubic-bezier(.65,0,.15,1)",
        });
        door.finished.then(function () {
          settle(to);
        });
      });
    }
    function step(d, byHand) {
      go(wrap(at + d), d, byHand);
    }

    controls.querySelector("[data-slider-prev]").addEventListener("click", function () {
      step(-1, true);
    });
    controls.querySelector("[data-slider-next]").addEventListener("click", function () {
      step(1, true);
    });
    marks.forEach(function (mark, i) {
      mark.firstElementChild.addEventListener("click", function () {
        go(i, i > at ? 1 : -1, true);
      });
    });
    pause.addEventListener("click", function () {
      still(!hero.classList.contains("is-still"));
    });
    // The filling line is the clock: when it is full, the next slide opens.
    controls.addEventListener("animationend", function (event) {
      if (event.animationName === "hero-fill") step(1);
    });

    /* Drag with the mouse or a finger. The next slide opens as far as you pull. */
    var drag = null;
    track.addEventListener("pointerdown", function (event) {
      if (busy || drag || (event.pointerType === "mouse" && event.button !== 0)) return;
      drag = {
        id: event.pointerId,
        x: event.clientX,
        y: event.clientY,
        t: event.timeStamp,
        live: false,
        dir: 0,
        p: 0,
      };
    });
    window.addEventListener("pointermove", function (event) {
      if (!drag || event.pointerId !== drag.id) return;
      var dx = event.clientX - drag.x;
      if (!drag.live) {
        if (Math.abs(dx) < 8 || Math.abs(dx) < Math.abs(event.clientY - drag.y)) return;
        drag.live = true;
        busy = true;
        hero.classList.add("is-dragging");
        holding("drag", true);
        try {
          track.setPointerCapture(drag.id);
        } catch (error) {
          // The pointer may already be gone.
        }
      }
      var dir = dx < 0 ? 1 : -1;
      if (dir !== drag.dir) {
        clear();
        drag.dir = dir;
        drag.to = wrap(at + dir);
        lift(slides[drag.to]);
      }
      drag.p = Math.min(1, Math.abs(dx) / track.offsetWidth);
      drag.dx = dx;
      slides[drag.to].style.clipPath = gap(drag.p, dir);
    });
    function drop(event) {
      if (!drag || event.pointerId !== drag.id) return;
      var d = drag;
      drag = null;
      if (!d.live) return;
      hero.classList.remove("is-dragging");
      holding("drag", false);
      // A pull of 18% of the width, or a quick flick, changes the slide; anything less closes
      // it again.
      var flick = Math.abs(d.dx) / Math.max(1, event.timeStamp - d.t) > 0.45 && Math.abs(d.dx) > 30;
      var open = event.type !== "pointercancel" && (d.p > 0.18 || flick);
      var next = slides[d.to];
      function end() {
        if (open) {
          settle(d.to);
          announce(at);
        } else {
          clear();
          busy = false;
        }
      }
      if (calm) {
        end();
        return;
      }
      var finish = next.animate(
        [{ clipPath: gap(d.p, d.dir) }, { clipPath: gap(open ? 1 : 0, d.dir) }],
        {
          duration: 200 + 350 * (open ? 1 - d.p : d.p),
          easing: "cubic-bezier(.2,.7,.2,1)",
          fill: "forwards",
        }
      );
      finish.finished.then(function () {
        end();
        finish.cancel();
      });
    }
    window.addEventListener("pointerup", drop);
    window.addEventListener("pointercancel", drop);
    // Letting go after a drag must not press the link or button under the pointer.
    track.addEventListener(
      "click",
      function (event) {
        if (busy) {
          event.preventDefault();
          event.stopPropagation();
        }
      },
      true
    );
    track.addEventListener("dragstart", function (event) {
      event.preventDefault();
    });

    /* The clock waits while any of these holds it. */
    var hold = new Set();
    function holding(key, on) {
      if (on) hold.add(key);
      else hold.delete(key);
      hero.classList.toggle("is-holding", hold.size > 0);
    }
    hero.addEventListener("pointerenter", function (event) {
      if (event.pointerType === "mouse") holding("mouse", true);
    });
    hero.addEventListener("pointerleave", function () {
      holding("mouse", false);
    });
    hero.addEventListener("focusin", function (event) {
      if (event.target.matches(":focus-visible")) holding("focus", true);
    });
    hero.addEventListener("focusout", function () {
      holding("focus", false);
    });
    document.addEventListener("visibilitychange", function () {
      holding("tab", document.hidden);
    });
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(
        function (entries) {
          holding("away", !entries[0].isIntersecting);
        },
        { threshold: 0.25 }
      ).observe(hero);
    }
    hero.addEventListener("keydown", function (event) {
      if (event.key === "ArrowRight") step(1, true);
      if (event.key === "ArrowLeft") step(-1, true);
    });

    // Slides 2 and 3 load once the page has loaded.
    function loadAll() {
      slides.forEach(function (slide) {
        slide.querySelectorAll("img").forEach(function (img) {
          img.loading = "eager";
        });
      });
    }
    if (document.readyState === "complete") loadAll();
    else window.addEventListener("load", loadAll);

    paint();
    still(calm);
  }

  document.querySelectorAll("[data-slider]").forEach(setUp);
})();
