/* Home page scroll motion (docs/DESIGN.md, "Motion"), from the approved motion design.
   Loaded only by templates/core/home.html. No libraries.

   It does nothing when the visitor has asked for reduced motion or the browser has no
   IntersectionObserver. Otherwise it marks the parts that move and adds .motion to <html>;
   home.css hides and reveals only what is marked, and only while .motion is there. If
   anything here fails, .motion is removed again, so every part of the page shows.

   Each reveal plays once. The 3D section's numbers come from the page (Python works out the
   GST and total for each stage); this file only shows them. */
(function () {
  "use strict";

  var root = document.documentElement;
  if (!window.matchMedia || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  if (!("IntersectionObserver" in window)) return;

  var desktop = window.matchMedia("(min-width: 56.3125em)");

  try {
    start();
  } catch (error) {
    root.classList.remove("motion", "motion-setup");
    if (window.console) window.console.error(error);
  }

  function clamp(value) {
    return Math.max(0, Math.min(1, value));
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
        new Promise(function (ok) {
          window.setTimeout(ok, 1500);
        }),
      ]);
    }

    // Really on screen now (the held 3D section changes the page height above Interiors).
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

    var marked = [];
    function mark(selector, className, delay, perRow) {
      document.querySelectorAll(selector).forEach(function (element, index) {
        if (className) element.classList.add(className);
        element.style.setProperty("--d", ((index % perRow) * delay).toFixed(2) + "s");
        marked.push(element);
      });
    }
    mark(".category-panels .tile", "motion-door", 0.12, 5);
    mark(".card-grid .product-card", "motion-set", 0.09, 4);
    mark(".rooms .tile", "motion-door", 0.12, 2);
    document.querySelectorAll(".rooms > li:nth-child(even) .tile").forEach(function (tile) {
      tile.classList.add("motion-door--right");
    });
    mark("main .section-heading", "", 0, 1);
    mark(".offer", "", 0, 1);
    mark(".showroom__media", "motion-door", 0, 1);
    mark(".showroom", "", 0, 1);
    mark(".help > *", "motion-set", 0.12, 2);
    // Reviews: the cards rise in one after another (0.09 s apart) when the slider comes
    // into view. The slider is watched, not each card, because cards out of view are clipped.
    mark(".reviews__slider", "", 0, 1);
    document.querySelectorAll(".reviews__card").forEach(function (card, index) {
      card.style.setProperty("--d", (Math.min(index, 3) * 0.09).toFixed(2) + "s");
    });

    // Apply the starting states in one step, with no transition, then start watching.
    root.classList.add("motion", "motion-setup");
    void document.body.offsetWidth;
    root.classList.remove("motion-setup");
    marked.forEach(function (element) {
      seen.observe(element);
      if (element.classList.contains("motion-door")) early.observe(element);
    });

    var hero = document.querySelector(".hero");
    var planSection = document.querySelector("[data-plan]");
    var plan = planSection ? setUpPlan(planSection) : null;

    var waiting = false;
    function frame() {
      waiting = false;
      var y = window.scrollY;
      // The banner picture moves slower than the page (desktop only; home.css applies
      // --slow as the picture's translateY).
      if (hero && y < window.innerHeight) {
        hero.style.setProperty("--slow", desktop.matches ? y * 0.18 + "px" : "0px");
      }
      if (plan) plan.update();
    }
    function ask() {
      if (waiting) return;
      waiting = true;
      window.requestAnimationFrame(frame);
    }
    window.addEventListener("scroll", ask, { passive: true });
    window.addEventListener("resize", ask);
    frame();
  }

  /* ---------- Plan your space in 3D ---------- */

  function setUpPlan(plan) {
    var stagesScript = document.getElementById(plan.id + "-stages");
    var estimate = plan.querySelector(".estimate");
    var steps = plan.querySelectorAll(".plan__steps li");
    var stage = plan.querySelector(".plan__stage");
    var inner = plan.querySelector(".plan__inner");
    var template = plan.querySelector("template[data-plan-rooms]");
    if (!stagesScript || !estimate || !stage || !template) return null;

    var stages = JSON.parse(stagesScript.textContent);
    var lines = estimate.querySelectorAll("[data-estimate-line]");
    var gst = estimate.querySelector("[data-estimate-gst]");
    var total = estimate.querySelector("[data-estimate-total]");

    // Screen readers get the full estimate once, from a still copy. The changing one is
    // hidden from them, so they never hear the numbers count.
    var still = document.createElement("div");
    still.className = "visually-hidden";
    still.innerHTML = estimate.innerHTML;
    estimate.parentNode.insertBefore(still, estimate);
    estimate.setAttribute("aria-hidden", "true");

    // The emptier rooms load just before the section is reached.
    var nearby = new IntersectionObserver(
      function (entries) {
        if (!entries.some(function (entry) { return entry.isIntersecting; })) return;
        template.parentNode.insertBefore(template.content.cloneNode(true), template);
        nearby.disconnect();
      },
      { rootMargin: "100% 0px 100% 0px" }
    );
    nearby.observe(plan);

    var pinned = window.matchMedia("(min-width: 56.3125em) and (min-height: 42.5em)");
    var shown = 0;
    var current = stages[stages.length - 1].total_value;
    var counting = 0;

    function rupees(amount) {
      return "\u20B9" + amount.toLocaleString("en-IN", { maximumFractionDigits: 0 });
    }

    // The total counts from the last stage's number to this one's, then shows the page's
    // own text for it.
    function countTo(data) {
      window.cancelAnimationFrame(counting);
      var from = current;
      var started = window.performance.now();
      function run(now) {
        var k = Math.min(1, (now - started) / 500);
        current = Math.round(from + (data.total_value - from) * k);
        total.textContent = k < 1 ? rupees(current) : data.total;
        if (k < 1) counting = window.requestAnimationFrame(run);
      }
      counting = window.requestAnimationFrame(run);
    }

    function show(step) {
      if (step === shown) return;
      shown = step;
      plan.setAttribute("data-step", String(step));
      var data = stages[step - 1];
      lines.forEach(function (row, index) {
        row.classList.toggle("is-waiting", index >= data.lines);
      });
      gst.textContent = data.gst;
      countTo(data);
      var done = [1, 2, 2, 3][step - 1];
      steps.forEach(function (item, index) {
        item.classList.toggle("is-on", index < done);
      });
    }

    function update() {
      var height = window.innerHeight;
      var progress;
      if (pinned.matches) {
        // How far through the held section the page has scrolled.
        var top = parseFloat(window.getComputedStyle(inner).top) || 0;
        var box = plan.getBoundingClientRect();
        progress = -(box.top - top) / (box.height - height + top);
      } else {
        // Phones and short screens: as the room scrolls past.
        progress = (height * 0.8 - stage.getBoundingClientRect().top) / (height * 0.62);
      }
      var k = clamp(progress);
      show(k < 0.24 ? 1 : k < 0.46 ? 2 : k < 0.68 ? 3 : 4);
      [[0, 0.24], [0.24, 0.68], [0.68, 0.92]].forEach(function (range, index) {
        if (steps[index]) {
          steps[index].style.setProperty("--p", clamp((k - range[0]) / (range[1] - range[0])));
        }
      });
    }

    return { update: update };
  }
})();
