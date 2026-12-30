/* Shared scroll reveals (docs/DESIGN.md, "Motion"): the picture door and the card set-down.
   Used by the shop listing (shop.js), the Home interior pages (interiors.js) and the home page
   (home.js, for its own fades); static/css/motion.css has
   the matching rules. No libraries.

   window.QNCMotion:
     ok            false with reduced motion or without IntersectionObserver: then the page
                   only marks nothing and every part simply shows.
     mark(selector, className, delay, perRow)
                   marks the parts to reveal. className is "motion-door" (the picture opens
                   like a wardrobe door, once its pictures are ready, at most 1.5 s), or
                   "motion-set" (set down), or "" (the page's own CSS reveals it with .is-in).
                   Each gets --d, its delay: (index % perRow) * delay seconds.
     start()       applies the starting states in one step (.motion and .motion-setup on
                   <html>), then reveals each marked part once, when 15% of it is on screen.
     fail(error)   removes .motion again, so every part of the page shows.

   Each reveal plays once. .is-done follows 1.8 s after .is-in. */
(function () {
  "use strict";

  var root = document.documentElement;
  var ok =
    !!window.matchMedia &&
    !window.matchMedia("(prefers-reduced-motion: reduce)").matches &&
    "IntersectionObserver" in window;
  var marked = [];

  function mark(selector, className, delay, perRow) {
    document.querySelectorAll(selector).forEach(function (element, index) {
      if (className) element.classList.add(className);
      element.style.setProperty("--d", ((index % perRow) * delay).toFixed(2) + "s");
      marked.push(element);
    });
  }

  function start() {
    // Door pictures load early. Chrome does not load a loading="lazy" picture while it is
    // fully clipped, so without this the door would open on an empty box. One screen before
    // a door is reached, its pictures switch to eager loading.
    var early = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          entry.target.querySelectorAll("img").forEach(function (img) {
            img.loading = "eager";
          });
          early.unobserve(entry.target);
        });
      },
      { rootMargin: "100% 0px" }
    );

    // A door opens only when its pictures are ready to show, but never waits more than
    // 1.5 seconds.
    function ready(element) {
      return Promise.race([
        Promise.all(
          Array.prototype.map.call(element.querySelectorAll("img"), function (img) {
            return img.decode ? img.decode().catch(function () {}) : null;
          })
        ),
        new Promise(function (resolve) {
          window.setTimeout(resolve, 1500);
        }),
      ]);
    }

    // Really on screen now (the page may have moved since this was reported).
    function onScreen(element) {
      var box = element.getBoundingClientRect();
      return box.bottom > 0 && box.top < window.innerHeight;
    }

    // Reveal each marked part once, when a little of it is on screen.
    var seen = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          var element = entry.target;
          if (!entry.isIntersecting || !onScreen(element)) return;
          seen.unobserve(element);
          var open = function () {
            element.classList.add("is-in");
            window.setTimeout(function () {
              element.classList.add("is-done");
            }, 1800);
          };
          if (element.classList.contains("motion-door")) {
            ready(element).then(open);
          } else {
            open();
          }
        });
      },
      { threshold: 0.15, rootMargin: "0px 0px -6% 0px" }
    );

    // Apply the starting states in one step, with no transition, then start watching.
    root.classList.add("motion", "motion-setup");
    void document.body.offsetWidth;
    root.classList.remove("motion-setup");
    marked.forEach(function (element) {
      seen.observe(element);
      if (element.classList.contains("motion-door")) early.observe(element);
    });
  }

  function fail(error) {
    root.classList.remove("motion", "motion-setup");
    if (window.console) window.console.error(error);
  }

  window.QNCMotion = { ok: ok, mark: mark, start: start, fail: fail };
})();
