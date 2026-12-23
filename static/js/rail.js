/* Sideways rows (docs/DESIGN.md: "You may also like" on the product page, "Picked for your
   cart" on the cart page). Each [data-rail] section: Previous and Next (one card per click,
   disabled at the ends, hidden when every card fits), mouse drag and the Left and Right
   arrow keys, only when the cards do not all fit. Touch screens swipe the row natively.

   window.QNCRow gives product.js the same helpers for the gallery's thumbnails. Load this
   before product.js. */
(function () {
  "use strict";

  var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  function behaviour() {
    return reducedMotion.matches ? "auto" : "smooth";
  }

  /* A row that scrolls sideways can also be dragged with the mouse. Touch screens scroll it
     natively. A drag never counts as a click on what is under the pointer. */
  function dragScroll(list) {
    var start = null;
    var moved = false;
    var swallow = false;

    list.addEventListener("pointerdown", function (event) {
      if (event.pointerType !== "mouse" || event.button !== 0) return;
      if (list.scrollWidth <= list.clientWidth + 1) return;
      start = { x: event.clientX, left: list.scrollLeft, id: event.pointerId };
      moved = false;
    });
    list.addEventListener("pointermove", function (event) {
      if (!start) return;
      var dx = event.clientX - start.x;
      if (!moved && Math.abs(dx) > 5) {
        moved = true;
        list.classList.add("is-dragging");
        try {
          list.setPointerCapture(start.id);
        } catch (error) {
          /* The pointer is already gone. */
        }
      }
      if (moved) list.scrollLeft = start.left - dx;
    });
    var end = function () {
      if (!start) return;
      start = null;
      if (!moved) return;
      list.classList.remove("is-dragging");
      swallow = true;
      window.setTimeout(function () {
        swallow = false;
      }, 0);
    };
    list.addEventListener("pointerup", end);
    list.addEventListener("pointercancel", end);
    list.addEventListener(
      "click",
      function (event) {
        if (!swallow) return;
        event.preventDefault();
        event.stopPropagation();
        swallow = false;
      },
      true
    );
    list.addEventListener("dragstart", function (event) {
      event.preventDefault();
    });
  }

  /* Scrolls `list` sideways just enough to show `item` whole. */
  function scrollIntoRow(list, item, smooth) {
    var box = list.getBoundingClientRect();
    var rect = item.getBoundingClientRect();
    var left = list.scrollLeft;
    if (rect.left < box.left) {
      left += rect.left - box.left;
    } else if (rect.right > box.right) {
      left += rect.right - box.right;
    } else {
      return;
    }
    list.scrollTo({ left: left, behavior: smooth ? behaviour() : "auto" });
  }

  /* Previous and Next for a sideways row: hidden when everything fits, disabled at the
     ends. `size` gives the distance of one step. Returns the update function. */
  function rowButtons(list, previous, next, size, onUpdate) {
    var update = function () {
      var room = list.scrollWidth - list.clientWidth;
      var sliding = room > 1;
      previous.hidden = !sliding;
      next.hidden = !sliding;
      previous.disabled = list.scrollLeft <= 1;
      next.disabled = list.scrollLeft >= room - 1;
      if (onUpdate) onUpdate(sliding);
    };
    [previous, next].forEach(function (button, index) {
      button.addEventListener("click", function () {
        list.scrollBy({ left: (index ? 1 : -1) * size(), behavior: behaviour() });
      });
    });
    var waiting = false;
    list.addEventListener(
      "scroll",
      function () {
        if (waiting) return;
        waiting = true;
        window.requestAnimationFrame(function () {
          waiting = false;
          update();
        });
      },
      { passive: true }
    );
    window.addEventListener("resize", update);
    update();
    return update;
  }

  function setUp(related) {
    var rail = related.querySelector("[data-rail-list]");
    var railButtons = related.querySelector("[data-rail-buttons]");
    if (!rail || !railButtons) return;
    var slider = rail.parentNode;
    var cardStep = function () {
      var first = rail.firstElementChild;
      var gap = parseFloat(window.getComputedStyle(rail).columnGap) || 0;
      return first ? first.getBoundingClientRect().width + gap : rail.clientWidth;
    };
    // The buttons beside the row (from 901 px) sit level with the middle of the pictures.
    var placeButtons = function (sliding) {
      railButtons.hidden = !sliding;
      related.classList.toggle("is-sliding", sliding);
      var media = rail.querySelector(".product-card__media");
      if (media) {
        var middle =
          media.getBoundingClientRect().top -
          slider.getBoundingClientRect().top +
          media.offsetHeight / 2;
        slider.style.setProperty("--rail-middle", middle + "px");
      }
    };
    var previous = railButtons.querySelector('[data-rail-step="-1"]');
    var next = railButtons.querySelector('[data-rail-step="1"]');
    var updateRail = rowButtons(rail, previous, next, cardStep, placeButtons);
    rail.addEventListener("keydown", function (event) {
      if (railButtons.hidden) return;
      if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
      event.preventDefault();
      var step = event.key === "ArrowRight" ? 1 : -1;
      rail.scrollBy({ left: step * cardStep(), behavior: behaviour() });
    });
    dragScroll(rail);
    window.addEventListener("load", updateRail);
  }

  window.QNCRow = {
    dragScroll: dragScroll,
    scrollIntoRow: scrollIntoRow,
    rowButtons: rowButtons,
  };
  document.querySelectorAll("[data-rail]").forEach(setUp);
})();
