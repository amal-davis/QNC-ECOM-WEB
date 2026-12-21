/* QNC price range slider
   Markup: see price-slider.html. Each range input moves through step
   numbers 0..n-1; data-steps on the wrapper holds the rupee value of each
   step. The page reads the result from the "qnc:price-change" event
   (fired on release) and "qnc:price-input" (fired while dragging). */
(function () {
  "use strict";

  var inr = new Intl.NumberFormat("en-IN");
  function rupees(v) { return "\u20B9" + inr.format(v); }

  function init(root) {
    if (root.dataset.ready) return;
    root.dataset.ready = "1";

    var steps = root.dataset.steps.split(",").map(Number);
    var last = steps.length - 1;
    var lo = root.querySelector(".price-slider__input--lo");
    var hi = root.querySelector(".price-slider__input--hi");
    var outLo = root.querySelector("[data-out='lo']");
    var outHi = root.querySelector("[data-out='hi']");

    // An exact amount from the URL that is not on a step. It is shown until
    // that handle is moved.
    var exactLo = root.dataset.exactLo ? Number(root.dataset.exactLo) : null;
    var exactHi = root.dataset.exactHi ? Number(root.dataset.exactHi) : null;

    lo.min = hi.min = 0;
    lo.max = hi.max = last;
    lo.step = hi.step = 1;

    function value(which) {
      if (which === "lo") return exactLo !== null ? exactLo : steps[+lo.value];
      return exactHi !== null ? exactHi : steps[+hi.value];
    }

    function paint() {
      var a = +lo.value, b = +hi.value;
      root.style.setProperty("--ps-lo-n", (a / last).toFixed(4));
      root.style.setProperty("--ps-hi-n", (b / last).toFixed(4));
      outLo.textContent = rupees(value("lo"));
      outHi.textContent = rupees(value("hi"));
      lo.setAttribute("aria-valuetext", rupees(value("lo")));
      hi.setAttribute("aria-valuetext", rupees(value("hi")));
      if (!hovering) root.classList.toggle("is-lo-on-top", a > last / 2);
    }

    // The URL value: an end left at the outer step is open.
    function result() {
      var min = +lo.value === 0 && exactLo === null ? null : value("lo");
      var max = +hi.value === last && exactHi === null ? null : value("hi");
      return { min: min, max: max,
        param: (min === null && max === null) ? "" :
          (min === null ? "" : min) + "-" + (max === null ? "" : max) };
    }

    function emit(type) {
      root.dispatchEvent(new CustomEvent(type, { bubbles: true, detail: result() }));
    }

    function onInput(e) {
      var moved = e.target;
      if (moved === lo) {
        exactLo = null;
        if (+lo.value > +hi.value) lo.value = hi.value;  // never cross
      } else {
        exactHi = null;
        if (+hi.value < +lo.value) hi.value = lo.value;
      }
      paint();
      emit("qnc:price-input");
    }

    // With a mouse, lift whichever handle is nearer to the pointer before
    // it is pressed. (Not while dragging.)
    var hovering = false;
    var track = root.querySelector(".price-slider__track");
    track.addEventListener("pointermove", function (e) {
      if (e.pointerType !== "mouse" || e.buttons) return;
      var r = track.getBoundingClientRect();
      var usable = r.width - 44;
      var xLo = r.left + 22 + usable * (+lo.value / last);
      var xHi = r.left + 22 + usable * (+hi.value / last);
      var dLo = Math.abs(e.clientX - xLo), dHi = Math.abs(e.clientX - xHi);
      hovering = true;
      var tie = dLo === dHi && (e.clientX < xLo || +lo.value > last / 2);
      root.classList.toggle("is-lo-on-top", dLo < dHi || tie);
    });
    track.addEventListener("pointerleave", function () { hovering = false; paint(); });

    lo.addEventListener("input", onInput);
    hi.addEventListener("input", onInput);
    lo.addEventListener("change", function () { emit("qnc:price-change"); });
    hi.addEventListener("change", function () { emit("qnc:price-change"); });

    root.qncPrice = { result: result, reset: function () {
      exactLo = exactHi = null; lo.value = 0; hi.value = last; paint();
    } };
    paint();
  }

  function initAll(scope) {
    (scope || document).querySelectorAll(".price-slider[data-steps]").forEach(init);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () { initAll(); });
  } else {
    initAll();
  }
  window.QNCPriceSlider = { init: initAll };
})();
