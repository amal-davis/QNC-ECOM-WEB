/* Banner slider (templates/home/banner.html). It never moves on its own.
   Previous and Next buttons, the "1 of 3" position, Left and Right arrow keys while focus is
   inside the slider, and a horizontal swipe. Slides change instantly: DESIGN.md keeps motion
   to opening, closing and the picture hover zoom. Loaded only with two or more slides.
   Without this file, the first slide shows and the controls stay hidden. */
(function () {
  "use strict";

  var SWIPE_MIN_PX = 40;

  function setUp(slider) {
    var slides = slider.querySelectorAll("[data-slide]");
    var controls = slider.querySelector("[data-slider-controls]");
    var position = slider.querySelector("[data-slider-position]");
    var track = slider.querySelector("[data-slider-track]");
    if (slides.length < 2 || !controls || !position || !track) return;

    var current = 0;

    function show(index) {
      // If focus is on a link in the slide being hidden, move it to the new slide.
      var focusWasInSlide = slides[current].contains(document.activeElement);
      current = (index + slides.length) % slides.length;
      slides.forEach(function (slide, i) {
        slide.hidden = i !== current;
      });
      position.textContent = current + 1 + " of " + slides.length;
      if (focusWasInSlide) slides[current].focus();
    }

    slider.querySelector("[data-slider-prev]").addEventListener("click", function () {
      show(current - 1);
    });
    slider.querySelector("[data-slider-next]").addEventListener("click", function () {
      show(current + 1);
    });

    slider.addEventListener("keydown", function (event) {
      var tag = event.target.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (event.key === "ArrowLeft") {
        show(current - 1);
        event.preventDefault();
      } else if (event.key === "ArrowRight") {
        show(current + 1);
        event.preventDefault();
      }
    });

    // Swipe: a mostly horizontal drag of at least SWIPE_MIN_PX. Vertical drags still scroll
    // the page (touch-action: pan-y in home.css).
    var startX = null;
    var startY = null;
    track.addEventListener("pointerdown", function (event) {
      if (event.pointerType === "mouse") return;
      startX = event.clientX;
      startY = event.clientY;
    });
    track.addEventListener("pointerup", function (event) {
      if (startX === null) return;
      var dx = event.clientX - startX;
      var dy = event.clientY - startY;
      startX = null;
      if (Math.abs(dx) >= SWIPE_MIN_PX && Math.abs(dx) > Math.abs(dy)) {
        show(dx < 0 ? current + 1 : current - 1);
      }
    });
    track.addEventListener("pointercancel", function () {
      startX = null;
    });

    controls.hidden = false;
    show(0);
  }

  document.querySelectorAll("[data-slider]").forEach(setUp);
})();
