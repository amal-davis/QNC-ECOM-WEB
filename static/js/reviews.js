/* "What our customers say" slider (docs/DESIGN.md, "What our customers say"). No libraries.
   Loaded by templates/core/home.html when there are two or more reviews.

   Shows as many cards as the CSS fits (3 from 1100 px, 2 from 700 px, 1 and 12% of the next
   below), moves one card at a time with a 0.5 s slide (CSS; none with reduced motion), and
   never moves on its own. Buttons, the Left and Right arrow keys (when the slider has focus),
   and dragging with the mouse or a finger all move it; letting go snaps to the nearest card.
   Cards out of view are inert, so the keyboard and screen readers skip them. Without this
   script the cards scroll sideways and the controls stay hidden. */
(function () {
  "use strict";

  var DRAG_START = 6; // px of sideways movement before a drag starts

  document.querySelectorAll(".reviews").forEach(function (section) {
    var slider = section.querySelector("[data-reviews]");
    var track = section.querySelector(".reviews__track");
    var cards = Array.prototype.slice.call(section.querySelectorAll(".reviews__card"));
    var prev = section.querySelector("[data-reviews-prev]");
    var next = section.querySelector("[data-reviews-next]");
    var count = section.querySelector("[data-reviews-count]");
    var status = section.querySelector("[data-reviews-status]");
    var progress = section.querySelector(".reviews__progress");
    if (!slider || !track || cards.length < 2 || !prev || !next) return;

    var index = 0;
    var spoken = false;

    function step() {
      var gap = parseFloat(window.getComputedStyle(track).columnGap) || 0;
      return cards[0].getBoundingClientRect().width + gap;
    }

    // How many whole cards fit (on phones 1, with part of the next showing).
    function perView() {
      var gap = parseFloat(window.getComputedStyle(track).columnGap) || 0;
      var fit = Math.floor((slider.clientWidth + gap + 1) / step());
      return Math.max(1, Math.min(cards.length, fit));
    }

    function last() {
      return cards.length - perView();
    }

    function show(target, announce) {
      index = Math.max(0, Math.min(last(), target));
      var view = perView();
      track.style.setProperty("--offset", -index * step() + "px");
      cards.forEach(function (card, n) {
        card.inert = n < index || n >= index + view;
      });
      prev.disabled = index === 0;
      next.disabled = index >= last();
      // A button that has just been disabled would drop focus: move it to the other one.
      if (document.activeElement === prev && prev.disabled) next.focus();
      if (document.activeElement === next && next.disabled) prev.focus();
      var first = index + 1;
      var end = index + view;
      var range = view === 1 ? String(first) : first + "\u2013" + end;
      if (count) count.textContent = range + " / " + cards.length;
      if (progress) progress.style.setProperty("--progress", String(end / cards.length));
      if (status && (announce || spoken)) {
        spoken = true;
        status.textContent =
          view === 1
            ? "Review " + first + " of " + cards.length
            : "Reviews " + first + " to " + end + " of " + cards.length;
      }
    }

    prev.addEventListener("click", function () {
      show(index - 1, true);
    });
    next.addEventListener("click", function () {
      show(index + 1, true);
    });

    slider.addEventListener("keydown", function (event) {
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        show(index - 1, true);
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        show(index + 1, true);
      }
    });

    /* Dragging. touch-action: pan-y in the CSS leaves up and down scrolling to the browser. */
    var startX = 0;
    var startY = 0;
    var dragging = false;
    var pointer = null;
    var base = 0;

    slider.addEventListener("pointerdown", function (event) {
      if (event.button !== 0) return;
      pointer = event.pointerId;
      startX = event.clientX;
      startY = event.clientY;
      base = -index * step();
    });

    slider.addEventListener("pointermove", function (event) {
      if (event.pointerId !== pointer) return;
      var dx = event.clientX - startX;
      if (!dragging) {
        if (Math.abs(dx) < DRAG_START || Math.abs(dx) < Math.abs(event.clientY - startY)) return;
        dragging = true;
        section.classList.add("is-dragging");
        slider.setPointerCapture(event.pointerId);
      }
      // Past either end, the track moves only a third as far.
      var offset = base + dx;
      var min = -last() * step();
      if (offset > 0) offset /= 3;
      if (offset < min) offset = min + (offset - min) / 3;
      track.style.setProperty("--offset", offset + "px");
    });

    function endDrag(event) {
      if (event.pointerId !== pointer) return;
      pointer = null;
      if (!dragging) return;
      dragging = false;
      section.classList.remove("is-dragging");
      var offset = parseFloat(track.style.getPropertyValue("--offset")) || 0;
      show(Math.round(-offset / step()), true);
    }
    slider.addEventListener("pointerup", endDrag);
    slider.addEventListener("pointercancel", endDrag);
    // No picture or text is dragged out of the slider.
    slider.addEventListener("dragstart", function (event) {
      event.preventDefault();
    });

    var waiting = false;
    window.addEventListener("resize", function () {
      if (waiting) return;
      waiting = true;
      window.requestAnimationFrame(function () {
        waiting = false;
        show(index, false);
      });
    });

    section.classList.add("is-slider");
    show(0, false);
  });
})();
