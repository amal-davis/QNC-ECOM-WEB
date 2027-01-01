/* The 3D scene (docs/DESIGN.md section 8.1.1; templates/components/plan_scene.html), on the home
   page, Home interior, its room pages and About. Loaded only with a scene, after motion.js,
   which starts the page's motion.

   Four stages follow the scroll: the empty room with its size, two with more furniture, and the
   finished room. Every figure is written in the page by Python; this only shows the right one.

   It does nothing with reduced motion or when the page's motion has not started: the scene then
   stands still, finished. If anything here fails, .motion is removed again (QNCMotion.fail).
   plan-scene.css hides and moves things only under .motion. */
(function () {
  "use strict";

  var motion = window.QNCMotion;
  var scene = document.querySelector("[data-scene]"); // one on a page
  if (!scene || !motion || !motion.ok) return;
  if (!document.documentElement.classList.contains("motion")) return;

  try {
    setUpScene(scene);
  } catch (error) {
    motion.fail(error);
  }

  function setUpScene(scene) {
    var inner = scene.querySelector(".scene__inner");
    var stage = scene.querySelector(".scene__stage");
    var template = scene.querySelector("template[data-scene-rooms]");
    var steps = scene.querySelectorAll(".plan3d__steps li");
    // With real pictures on production there is no estimate.
    var estimate = scene.querySelector("[data-scene-estimate]");
    var gst = scene.querySelector("[data-scene-gst]");
    var total = scene.querySelector("[data-scene-total]");
    var lines = scene.querySelectorAll("[data-from-stage]");

    var held = window.matchMedia("(min-width: 56.3125em) and (min-height: 42.5em)");
    var reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    var from = 0; // where on the page the scene starts, and the scrolling it takes
    var length = 1;
    var last = -1;
    var shown = 0;
    var value = 0;
    var counting = 0;
    var waiting = false;

    if (estimate) {
      // Screen readers get the full estimate once, from a still copy. The changing one is
      // hidden from them, so they never hear the numbers count.
      var still = document.createElement("div");
      still.className = "visually-hidden";
      still.innerHTML = estimate.innerHTML;
      estimate.parentNode.insertBefore(still, estimate);
      estimate.setAttribute("aria-hidden", "true");
      value = Number(total.getAttribute("data-value-4"));
      // Lines that come in the same stage follow one another.
      var turn = 0;
      lines.forEach(function (line, index) {
        var before = lines[index - 1];
        var same = before && before.getAttribute("data-from-stage") === line.getAttribute("data-from-stage");
        turn = same ? turn + 1 : 0;
        if (turn) line.style.setProperty("--d", turn * 0.2 + "s");
      });
    }

    // The earlier rooms load just before the section is reached.
    var nearby = new IntersectionObserver(
      function (entries) {
        if (!entries.some(function (entry) { return entry.isIntersecting; })) return;
        template.parentNode.insertBefore(template.content.cloneNode(true), template);
        nearby.disconnect();
      },
      { rootMargin: "100% 0px 100% 0px" }
    );
    nearby.observe(scene);

    // The total counts from the figure on show to this stage's, then shows the page's own text.
    function countTo(step) {
      window.cancelAnimationFrame(counting);
      var start = value;
      var end = Number(total.getAttribute("data-value-" + step));
      var began = window.performance.now();
      function run(now) {
        var part = Math.max(0, Math.min(1, (now - began) / 500));
        value = Math.round(start + (end - start) * part);
        total.textContent = part < 1
          ? "\u20B9" + value.toLocaleString("en-IN")
          : total.getAttribute("data-stage-" + step);
        if (part < 1) counting = window.requestAnimationFrame(run);
      }
      counting = window.requestAnimationFrame(run);
    }

    function show(step) {
      if (step === shown) return;
      shown = step;
      scene.setAttribute("data-step", String(step));
      var now = [0, 1, 1, 2][step - 1];
      steps.forEach(function (item, index) {
        item.classList.toggle("is-now", index === now);
      });
      if (!estimate) return;
      lines.forEach(function (line) {
        line.classList.toggle("is-waiting", Number(line.getAttribute("data-from-stage")) > step);
      });
      gst.textContent = gst.getAttribute("data-stage-" + step);
      countTo(step);
    }

    // Reads only the scroll position: everything else was measured before.
    function frame() {
      waiting = false;
      var k = reduced.matches ? 1 : Math.max(0, Math.min(1, (window.scrollY - from) / length));
      if (k === last) return;
      last = k;
      show(k < 0.24 ? 1 : k < 0.46 ? 2 : k < 0.68 ? 3 : 4);
      [[0, 0.24], [0.24, 0.68], [0.68, 0.92]].forEach(function (range, index) {
        var part = (k - range[0]) / (range[1] - range[0]);
        steps[index].style.setProperty("--p", Math.max(0, Math.min(1, part)).toFixed(3));
      });
    }

    function ask() {
      if (waiting) return;
      waiting = true;
      window.requestAnimationFrame(frame);
    }

    function measure() {
      var height = window.innerHeight;
      if (held.matches) {
        // The scrolling the held section takes, once it stands under the header.
        var top = parseFloat(window.getComputedStyle(inner).top) || 0;
        var box = scene.getBoundingClientRect();
        from = box.top + window.scrollY - top;
        length = box.height - height + top;
      } else {
        // Phones and short screens: from 80% down the screen, over 62% of its height.
        from = stage.getBoundingClientRect().top + window.scrollY - height * 0.8;
        length = height * 0.62;
      }
      ask();
    }

    window.addEventListener("scroll", ask, { passive: true });
    window.addEventListener("resize", measure);
    window.addEventListener("load", measure);
    reduced.addEventListener("change", ask);
    // Anything above that changes its height moves the scene.
    if (window.ResizeObserver) new ResizeObserver(measure).observe(document.body);
    measure();
  }
})();
