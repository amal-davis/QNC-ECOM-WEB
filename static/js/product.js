/* Product page (docs/DESIGN.md "Product page"). No libraries. Without it the page still
   works: the pictures and the related products are rows that scroll sideways, the variant
   choice is a form with a button, Add to cart goes to the cart page and the information
   sections open and close by themselves.

   - Cards in "You may also like" are set down as on the home page (motion.js).
   - Gallery: a thumbnail click (or the Left and Right arrow keys on a thumbnail, from
     901 px) changes the main picture, which fades in. Up to 900 px the main picture swipes,
     with the line indicators under it (a tap slides the row to that picture)
     keeping in step. The current thumbnail always scrolls into view. Previous and Next on
     the main picture (from 901 px).
   - Thumbnail row: Previous and Next at its ends when it does not fit (disabled at the
     ends), and mouse drag.
   - Hover zoom (from 901 px, mouse only, never with reduced motion): a lens follows the
     pointer and the zoom panel over the details column shows that area at a fixed 2.5x
     (ZOOM), from the largest picture file. The lens is the panel's size / 2.5.
   - Viewer: a modal <dialog> on the dark background. It fades and scales in; the hint
     shows once a visit and fades after 2 seconds. Pinch zooms 1x to 4x, a double-tap or
     double-click to 2.5x and back; while zoomed one finger drags the picture inside its
     edges. At 1x a sideways swipe changes the picture (the next follows the finger) and a
     swipe down (over 120 px, or a quick flick) closes it, the background fading as it is
     dragged. Previous and Next, the arrow keys, Escape and the close button. Opening adds
     a history entry, so Back closes it; every other close goes back in history. The page
     is locked while it is open, then put back at the same place, and focus returns to
     the picture that opened it.
   - Variants: choosing one redraws the price, size line, status, Dimensions panel, WhatsApp
     link and the buy bar's price, puts ?variant=<sku> in the URL without reloading, and
     announces the new price. The data comes from #product-variants (the server's).
   - Quantity: one less and one more, from 1 to 10.
   - Add to cart: sends the variant and quantity to /cart/add/ (the session cart) in the
     background, then shows "Added to cart" and the server's new count in the header
     (window.QNCCart in site.js). A refused variant shows the server's reason under the
     button. With no server behind the page (the GitHub Pages preview) it shows the panel
     only.
   - "You may also like": Previous and Next (one card per click, disabled at the ends), mouse
     drag and the Left and Right arrow keys, only when the cards do not all fit.
   - Phones: the buy bar shows once the main Add to cart button has scrolled up out of
     view, and hides when it comes back or while the footer is on screen. */
(function () {
  "use strict";

  var root = document.documentElement;
  var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  var phone = window.matchMedia("(max-width: 56.25em)");
  var desktop = window.matchMedia("(min-width: 56.3125em)");
  // A mouse (or other fine pointer that can hover) on a wide screen.
  var mouseScreen = window.matchMedia(
    "(min-width: 56.3125em) and (hover: hover) and (pointer: fine)"
  );
  // The hover zoom: the panel shows the area under the lens at this size (DESIGN.md 8.6).
  var ZOOM = 2.5;
  // The viewer: a pinch zooms from 1x up to MAX_ZOOM; a double-tap goes to TAP_ZOOM.
  var MAX_ZOOM = 4;
  var TAP_ZOOM = 2.5;
  // The viewer closes when a picture at 1x is dragged down further than this (px).
  var CLOSE_DRAG = 120;

  var motion = window.QNCMotion;
  if (motion && motion.ok) {
    try {
      motion.mark(".rail .product-card", "motion-set", 0.09, 4);
      motion.start();
    } catch (error) {
      motion.fail(error);
    }
  }

  function behaviour() {
    return reducedMotion.matches ? "auto" : "smooth";
  }

  function clamp(value, low, high) {
    return Math.min(high, Math.max(low, value));
  }

  function onChange(query, handler) {
    if (query.addEventListener) {
      query.addEventListener("change", handler);
    } else if (query.addListener) {
      query.addListener(handler);
    }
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

  /* ---------- Gallery ---------- */

  var gallery = document.querySelector("[data-gallery]");
  var galleryIndex = 0;
  var markSlide = function () {};
  var hideZoom = function () {};

  if (gallery) {
    var main = gallery.querySelector("[data-gallery-main]");
    var slides = gallery.querySelector("[data-gallery-slides]");
    var slideItems = gallery.querySelectorAll("[data-gallery-slide]");
    var opens = gallery.querySelectorAll("[data-viewer-open]");
    var thumbs = gallery.querySelectorAll("[data-gallery-thumb]");
    var lines = gallery.querySelectorAll("[data-gallery-line]");
    var thumbList = gallery.querySelector("[data-thumbs-list]");
    var total = slideItems.length;

    gallery.classList.add("is-ready");

    var scrollSlides = function (index, smooth) {
      if (!desktop.matches && slides.clientWidth) {
        slides.scrollTo({
          left: index * slides.clientWidth,
          behavior: smooth ? behaviour() : "auto",
        });
      }
    };

    // Marks picture `index` as the current one everywhere (the stacked pictures from
    // 901 px, the line indicators, the thumbnails), without moving the phone's row.
    markSlide = function (index) {
      galleryIndex = clamp(index, 0, total - 1);
      slideItems.forEach(function (slide, i) {
        slide.classList.toggle("is-current", i === galleryIndex);
      });
      lines.forEach(function (line, i) {
        if (i === galleryIndex) {
          line.setAttribute("aria-current", "true");
        } else {
          line.removeAttribute("aria-current");
        }
      });
      thumbs.forEach(function (thumb, i) {
        if (i === galleryIndex) {
          thumb.setAttribute("aria-current", "true");
          thumb.tabIndex = 0;
        } else {
          thumb.removeAttribute("aria-current");
          thumb.tabIndex = -1;
        }
      });
      if (thumbList && thumbs[galleryIndex]) {
        scrollIntoRow(thumbList, thumbs[galleryIndex].parentNode, true);
      }
    };

    var choose = function (index) {
      hideZoom();
      markSlide((index + total) % total);
      scrollSlides(galleryIndex, true);
    };

    // Phones: swiping the main picture.
    var waiting = false;
    slides.addEventListener(
      "scroll",
      function () {
        if (waiting || desktop.matches) return;
        waiting = true;
        window.requestAnimationFrame(function () {
          waiting = false;
          if (!slides.clientWidth) return;
          var index = Math.round(slides.scrollLeft / slides.clientWidth);
          if (index !== galleryIndex) markSlide(index);
        });
      },
      { passive: true }
    );
    // Back to the phone layout: the row shows the current picture.
    onChange(desktop, function () {
      hideZoom();
      scrollSlides(galleryIndex, false);
    });

    // Phones and tablets: the line indicators under the main picture.
    var lineBox = gallery.querySelector("[data-gallery-lines]");
    if (lineBox) lineBox.hidden = false;
    lines.forEach(function (line) {
      line.addEventListener("click", function () {
        choose(Number(line.getAttribute("data-gallery-line")));
      });
    });

    gallery.querySelectorAll("[data-gallery-step]").forEach(function (button) {
      button.hidden = false;
      button.addEventListener("click", function () {
        choose(galleryIndex + Number(button.getAttribute("data-gallery-step")));
      });
    });

    thumbs.forEach(function (thumb, i) {
      thumb.tabIndex = i === 0 ? 0 : -1;
      thumb.addEventListener("click", function () {
        choose(Number(thumb.getAttribute("data-gallery-thumb")));
      });
    });

    if (thumbList) {
      // The Left and Right arrow keys move along the thumbnails, Home and End to the ends.
      thumbList.addEventListener("keydown", function (event) {
        var target = galleryIndex;
        if (event.key === "ArrowRight") target += 1;
        else if (event.key === "ArrowLeft") target -= 1;
        else if (event.key === "Home") target = 0;
        else if (event.key === "End") target = total - 1;
        else return;
        event.preventDefault();
        choose(clamp(target, 0, total - 1));
        thumbs[galleryIndex].focus({ preventScroll: true });
      });
      dragScroll(thumbList);
      var thumbStep = function () {
        var first = thumbList.firstElementChild;
        var gap = parseFloat(window.getComputedStyle(thumbList).columnGap) || 0;
        var one = first ? first.getBoundingClientRect().width + gap : 96;
        return Math.max(one, thumbList.clientWidth - one);
      };
      rowButtons(
        thumbList,
        gallery.querySelector('[data-thumbs-step="-1"]'),
        gallery.querySelector('[data-thumbs-step="1"]'),
        thumbStep
      );
    }

    /* ---------- Hover zoom ---------- */

    var lens = gallery.querySelector("[data-zoom-lens]");
    var panel = gallery.querySelector("[data-zoom-panel]");
    var zoom = null;

    hideZoom = function () {
      zoom = null;
      if (lens) lens.hidden = true;
      if (panel) panel.hidden = true;
    };

    // Where the picture under the pointer sits in the frame (object-fit: contain), and the
    // lens. null: no zoom (touch, below 901 px, reduced motion).
    var zoomSetup = function (button) {
      if (!mouseScreen.matches || reducedMotion.matches || !lens || !panel) return null;
      var box = button.getBoundingClientRect();
      var width = Number(button.getAttribute("data-zoom-width"));
      var height = Number(button.getAttribute("data-zoom-height"));
      if (!width || !height || !box.width || !box.height) return null;
      var fit = Math.min(box.width / width, box.height / height);
      var shownWidth = width * fit;
      var shownHeight = height * fit;
      // A fixed zoom: the panel (the main picture's size) shows the lens's area at 2.5x. The
      // largest file is stretched to 2.5x the shown picture; the browser enlarges it if it
      // is smaller (2000 px photos stay sharp).
      var lensSize = box.width / ZOOM;
      return {
        box: box,
        scale: ZOOM,
        x: (box.width - shownWidth) / 2,
        y: (box.height - shownHeight) / 2,
        width: shownWidth,
        height: shownHeight,
        lensWidth: Math.min(lensSize, shownWidth),
        lensHeight: Math.min(lensSize, shownHeight),
        src: button.getAttribute("data-zoom-src"),
      };
    };

    var moveZoom = function (event) {
      var z = zoom;
      var left = clamp(event.clientX - z.box.left - z.lensWidth / 2, z.x, z.x + z.width - z.lensWidth);
      var top = clamp(event.clientY - z.box.top - z.lensHeight / 2, z.y, z.y + z.height - z.lensHeight);
      lens.style.width = z.lensWidth + "px";
      lens.style.height = z.lensHeight + "px";
      lens.style.transform = "translate(" + left + "px, " + top + "px)";
      panel.style.backgroundSize = z.width * z.scale + "px " + z.height * z.scale + "px";
      panel.style.backgroundPosition =
        -(left - z.x) * z.scale + "px " + -(top - z.y) * z.scale + "px";
    };

    opens.forEach(function (button) {
      button.addEventListener("pointerenter", function (event) {
        if (event.pointerType !== "mouse") return;
        zoom = zoomSetup(button);
        if (!zoom) return;
        panel.style.backgroundImage = 'url("' + zoom.src.replace(/"/g, "%22") + '")';
        lens.hidden = false;
        panel.hidden = false;
        moveZoom(event);
      });
      button.addEventListener("pointermove", function (event) {
        if (zoom && event.pointerType === "mouse") moveZoom(event);
      });
      button.addEventListener("pointerleave", hideZoom);
      button.addEventListener("click", hideZoom);
    });
    if (main) main.addEventListener("pointerleave", hideZoom);
    window.addEventListener("scroll", hideZoom, { passive: true });
    window.addEventListener("resize", hideZoom);
    onChange(reducedMotion, hideZoom);
  }

  /* ---------- Viewer ---------- */

  var viewer = document.querySelector("[data-viewer]");
  if (viewer && typeof viewer.showModal === "function") {
    var stage = viewer.querySelector("[data-viewer-stage]");
    var track = viewer.querySelector("[data-viewer-track]");
    var pictures = viewer.querySelectorAll("[data-viewer-picture]");
    var viewerIndex = viewer.querySelector("[data-viewer-index]");
    var hint = viewer.querySelector("[data-viewer-hint]");
    var HINT_KEY = "qnc-viewer-hint";
    var current = 0;
    var opener = null;
    var savedScroll = 0;
    var inHistory = false;
    var view = { scale: 1, x: 0, y: 0 };

    var picture = function () {
      return pictures[current];
    };

    var eased = function (element, ease) {
      element.classList.toggle("is-easing", Boolean(ease) && !reducedMotion.matches);
    };

    // The track shows picture `current`, moved `dx` px sideways while a finger drags it.
    var placeTrack = function (dx, ease) {
      eased(track, ease);
      track.style.transform =
        "translate3d(" + (-current * stage.clientWidth + dx) + "px, 0, 0)";
    };

    var apply = function (ease) {
      var img = picture();
      eased(img, ease);
      stage.classList.toggle("is-zoomed", view.scale > 1);
      var still = view.scale === 1 && !view.x && !view.y;
      img.style.transform = still
        ? ""
        : "translate(" + view.x + "px, " + view.y + "px) scale(" + view.scale + ")";
    };

    // The dark background, lowered while a picture is dragged down to close.
    var fade = function (amount) {
      viewer.style.setProperty("--viewer-fade", String(amount));
    };

    // While zoomed, the picture's edges never come inside the stage's edges.
    var keepInside = function () {
      var img = picture();
      var roomX = Math.max(0, (img.offsetWidth * view.scale - stage.clientWidth) / 2);
      var roomY = Math.max(0, (img.offsetHeight * view.scale - stage.clientHeight) / 2);
      view.x = clamp(view.x, -roomX, roomX);
      view.y = clamp(view.y, -roomY, roomY);
    };

    // Zooms to `scale` (1x to 4x), keeping the point under (clientX, clientY) where it is.
    var zoomAt = function (scale, clientX, clientY) {
      var rect = stage.getBoundingClientRect();
      var cx = clientX - (rect.left + rect.width / 2);
      var cy = clientY - (rect.top + rect.height / 2);
      var px = (cx - view.x) / view.scale;
      var py = (cy - view.y) / view.scale;
      view.scale = clamp(scale, 1, MAX_ZOOM);
      if (view.scale === 1) {
        view.x = 0;
        view.y = 0;
      } else {
        view.x = cx - px * view.scale;
        view.y = cy - py * view.scale;
        keepInside();
      }
    };

    // A double-tap or double-click: 2.5x at that point, or back to 1x.
    var toggleZoom = function (clientX, clientY) {
      zoomAt(view.scale > 1 ? 1 : TAP_ZOOM, clientX, clientY);
      apply(true);
    };

    // Shows picture `index`. The zoom resets; the current picture and the ones either side
    // load now. Going round from the last picture to the first does not slide.
    var show = function (index, ease) {
      var count = pictures.length;
      var next = (index + count) % count;
      pictures.forEach(function (img) {
        img.style.transform = "";
        img.classList.remove("is-easing");
      });
      view = { scale: 1, x: 0, y: 0 };
      stage.classList.remove("is-zoomed", "is-moving");
      current = next;
      pictures.forEach(function (img, i) {
        var apart = Math.abs(i - current);
        if (apart <= 1 || apart === count - 1) img.loading = "eager";
        if (i === current) {
          img.parentNode.removeAttribute("aria-hidden");
        } else {
          img.parentNode.setAttribute("aria-hidden", "true");
        }
      });
      if (viewerIndex) viewerIndex.textContent = String(current + 1);
      placeTrack(0, ease && next === index);
    };

    // The hint, the first time in a visit: it fades after 2 seconds.
    var showHint = function () {
      if (!hint) return;
      var seen = false;
      try {
        seen = window.sessionStorage.getItem(HINT_KEY) === "1";
        window.sessionStorage.setItem(HINT_KEY, "1");
      } catch (error) {
        /* No storage: show it each time. */
      }
      if (seen) return;
      hint.classList.remove("is-fading");
      hint.hidden = false;
      window.setTimeout(function () {
        hint.classList.add("is-fading");
        window.setTimeout(
          function () {
            hint.hidden = true;
          },
          reducedMotion.matches ? 0 : 400
        );
      }, 2000);
    };

    // The page behind never scrolls (position: fixed on <body>, which iPhone Safari needs)
    // and comes back at exactly the same place.
    var lockPage = function () {
      savedScroll = window.scrollY || window.pageYOffset || 0;
      document.body.style.top = -savedScroll + "px";
      root.classList.add("has-viewer");
    };
    var unlockPage = function () {
      root.classList.remove("has-viewer");
      document.body.style.top = "";
      var smooth = root.style.scrollBehavior;
      root.style.scrollBehavior = "auto";
      window.scrollTo(0, savedScroll);
      root.style.scrollBehavior = smooth;
    };

    var openViewer = function (index, button) {
      opener = button;
      fade(1);
      // A history entry, so the phone's Back button closes the viewer. Added before the
      // page is locked, so the entry keeps the page's place.
      try {
        window.history.pushState({ qncViewer: true }, "");
        inHistory = true;
      } catch (error) {
        inHistory = false;
      }
      lockPage();
      viewer.showModal();
      show(index, false);
      showHint();
    };

    document.querySelectorAll("[data-viewer-open]").forEach(function (button) {
      button.addEventListener("click", function () {
        openViewer(Number(button.getAttribute("data-viewer-open")), button);
      });
    });

    viewer.querySelectorAll("[data-viewer-step]").forEach(function (button) {
      button.addEventListener("click", function () {
        show(current + Number(button.getAttribute("data-viewer-step")), true);
      });
    });

    viewer.querySelector("[data-viewer-close]").addEventListener("click", function () {
      viewer.close();
    });

    viewer.addEventListener("keydown", function (event) {
      if (pictures.length < 2) return;
      if (event.key === "ArrowRight") {
        event.preventDefault();
        show(current + 1, true);
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        show(current - 1, true);
      }
    });

    window.addEventListener("resize", function () {
      if (!viewer.open) return;
      keepInside();
      apply(false);
      placeTrack(0, false);
    });

    /* Gestures on the stage only (touch-action: none there). Two fingers: pinch. One
       finger (or the mouse), zoomed: drag the picture. At 1x: sideways changes the
       picture, down closes the viewer. A double-tap (or double-click) zooms. */
    var points = {};
    var gesture = null;
    var lastTap = null;

    var count = function () {
      return Object.keys(points).length;
    };
    var pair = function () {
      var list = Object.keys(points).map(function (id) {
        return points[id];
      });
      return {
        distance: Math.hypot(list[0].x - list[1].x, list[0].y - list[1].y) || 1,
        x: (list[0].x + list[1].x) / 2,
        y: (list[0].y + list[1].y) / 2,
      };
    };
    var startDrag = function (x, y) {
      gesture = {
        type: "drag",
        mode: "",
        x: x,
        y: y,
        time: Date.now(),
        viewX: view.x,
        viewY: view.y,
        moved: false,
      };
    };

    stage.addEventListener("pointerdown", function (event) {
      if (event.target.closest("button")) return;
      if (event.pointerType === "mouse" && event.button !== 0) return;
      points[event.pointerId] = { x: event.clientX, y: event.clientY };
      try {
        stage.setPointerCapture(event.pointerId);
      } catch (error) {
        /* The pointer is already gone. */
      }
      if (count() === 1) {
        startDrag(event.clientX, event.clientY);
      } else if (count() === 2) {
        // A pinch takes over from a sideways or downward drag.
        placeTrack(0, false);
        fade(1);
        gesture = { type: "pinch", distance: pair().distance, scale: view.scale };
      }
    });

    stage.addEventListener("pointermove", function (event) {
      if (!points[event.pointerId] || !gesture) return;
      points[event.pointerId] = { x: event.clientX, y: event.clientY };
      if (gesture.type === "pinch") {
        if (count() < 2) return;
        // Centred between the fingers.
        var p = pair();
        zoomAt((gesture.scale * p.distance) / gesture.distance, p.x, p.y);
        apply(false);
        return;
      }
      var dx = event.clientX - gesture.x;
      var dy = event.clientY - gesture.y;
      if (!gesture.moved) {
        if (Math.abs(dx) + Math.abs(dy) <= 6) return;
        gesture.moved = true;
        if (view.scale > 1) gesture.mode = "pan";
        else gesture.mode = Math.abs(dx) >= Math.abs(dy) ? "swipe" : "drop";
      }
      if (gesture.mode === "pan") {
        stage.classList.add("is-moving");
        view.x = gesture.viewX + dx;
        view.y = gesture.viewY + dy;
        keepInside();
        apply(false);
      } else if (gesture.mode === "swipe") {
        if (pictures.length < 2) return;
        // The next picture follows the finger; past the first or last it only gives a little.
        var end = (dx > 0 && current === 0) || (dx < 0 && current === pictures.length - 1);
        placeTrack(end ? dx * 0.3 : dx, false);
      } else {
        var down = Math.max(0, dy);
        eased(picture(), false);
        picture().style.transform = "translate(0, " + down + "px)";
        fade(1 - Math.min(down / 400, 0.7));
      }
    });

    var release = function (event) {
      if (!points[event.pointerId]) return;
      delete points[event.pointerId];
      stage.classList.remove("is-moving");
      if (!gesture) return;
      if (gesture.type === "pinch") {
        if (view.scale < 1.05) zoomAt(1, 0, 0);
        apply(true);
        gesture = null;
        // One finger stays down: it moves the picture from here.
        var left = Object.keys(points)[0];
        if (left) startDrag(points[left].x, points[left].y);
        return;
      }
      var dx = event.clientX - gesture.x;
      var dy = event.clientY - gesture.y;
      var time = Math.max(1, Date.now() - gesture.time);
      var mode = gesture.mode;
      gesture = null;
      if (mode === "swipe") {
        lastTap = null;
        var quick = Math.abs(dx) / time > 0.5 && Math.abs(dx) > 30;
        var step = Math.abs(dx) > stage.clientWidth / 3 || quick ? (dx < 0 ? 1 : -1) : 0;
        var target = current + step;
        if (step && target >= 0 && target < pictures.length) {
          show(target, true);
        } else {
          placeTrack(0, true);
        }
        return;
      }
      if (mode === "drop") {
        lastTap = null;
        // Down more than 120 px, or a quick flick: close. Otherwise it springs back.
        var flick = dy / time > 0.5 && dy > 40;
        if (dy > CLOSE_DRAG || flick) {
          viewer.close();
        } else {
          fade(1);
          apply(true);
        }
        return;
      }
      if (mode === "pan") return;
      // A tap: two quick taps close together zoom in or out (the mouse uses dblclick).
      if (event.pointerType === "mouse" || event.type === "pointercancel") return;
      var now = Date.now();
      if (
        lastTap &&
        now - lastTap.time < 300 &&
        Math.hypot(event.clientX - lastTap.x, event.clientY - lastTap.y) < 30
      ) {
        lastTap = null;
        toggleZoom(event.clientX, event.clientY);
      } else {
        lastTap = { time: now, x: event.clientX, y: event.clientY };
      }
    };
    stage.addEventListener("pointerup", release);
    stage.addEventListener("pointercancel", release);

    stage.addEventListener("dblclick", function (event) {
      if (event.target.closest("button")) return;
      toggleZoom(event.clientX, event.clientY);
    });
    stage.addEventListener("dragstart", function (event) {
      event.preventDefault();
    });

    // Every close comes here: the close button, Escape, a swipe down or Back. The page is
    // unlocked at the same place, the gallery shows the picture last seen, and focus goes
    // back to the picture that opened the viewer.
    viewer.addEventListener("close", function () {
      points = {};
      gesture = null;
      unlockPage();
      markSlide(current);
      if (gallery) {
        var row = gallery.querySelector("[data-gallery-slides]");
        if (row && !desktop.matches) {
          row.scrollTo({ left: current * row.clientWidth, behavior: "auto" });
        }
      }
      if (opener) {
        var target = document.querySelector('[data-viewer-open="' + current + '"]') || opener;
        target.focus({ preventScroll: true });
      }
      // Not closed by Back: take the viewer's history entry away again, so none is left.
      if (inHistory) {
        inHistory = false;
        window.history.back();
      }
    });

    // The phone's Back button.
    window.addEventListener("popstate", function () {
      if (!inHistory) return;
      inHistory = false;
      if (viewer.open) viewer.close();
    });
  }

  /* ---------- Variants ---------- */

  var dataScript = document.getElementById("product-variants");
  var variants = dataScript ? JSON.parse(dataScript.textContent) : [];
  var options = document.querySelector("[data-options]");
  var announce = document.querySelector("[data-announce]");

  function make(tag, className, text) {
    var element = document.createElement(tag);
    if (className) element.className = className;
    if (text) element.textContent = text;
    return element;
  }

  function priceBlock(data) {
    var block = make("p", "price price--large");
    var now = make("span", "price__now");
    now.appendChild(make("span", "visually-hidden", "Price "));
    now.appendChild(document.createTextNode(data.price));
    block.appendChild(now);
    if (data.mrp) {
      var mrp = make("s", "price__mrp");
      mrp.appendChild(make("span", "visually-hidden", "MRP "));
      mrp.appendChild(document.createTextNode(data.mrp));
      block.appendChild(document.createTextNode(" "));
      block.appendChild(mrp);
    }
    if (data.off) {
      block.appendChild(document.createTextNode(" "));
      block.appendChild(make("span", "price__off", data.off));
    }
    return block;
  }

  function statusBlock(box, data) {
    box.textContent = "";
    if (data.status === "made_to_order") {
      box.appendChild(make("p", "product__tag", "Made to order"));
      var days = data.leadDays;
      box.appendChild(
        make(
          "p",
          "product__note",
          days
            ? "Ready about " + days + " day" + (days === 1 ? "" : "s") + " after your order."
            : "We'll confirm the delivery date after your order."
        )
      );
    } else if (data.status === "out_of_stock") {
      box.appendChild(make("p", "product__out", "Out of stock"));
    } else {
      box.appendChild(make("p", "product__in", "In stock"));
    }
  }

  function setText(selector, text) {
    document.querySelectorAll(selector).forEach(function (element) {
      element.textContent = text;
    });
  }

  function chooseVariant(sku) {
    var data = null;
    variants.forEach(function (variant) {
      if (variant.sku === sku) data = variant;
    });
    if (!data) return;
    var price = document.querySelector("[data-price]");
    if (price) {
      price.textContent = "";
      price.appendChild(priceBlock(data));
    }
    setText("[data-size-line]", data.sizeLine);
    setText("[data-option-chosen]", data.label);
    setText("[data-bar-price]", data.price);
    var status = document.querySelector("[data-status]");
    if (status) statusBlock(status, data);
    var skuField = document.querySelector("[data-buy-sku]");
    if (skuField) skuField.value = data.sku;
    var whatsapp = document.querySelector("[data-whatsapp]");
    if (whatsapp && data.whatsapp) whatsapp.href = data.whatsapp;
    document.querySelectorAll("[data-dims]").forEach(function (panel) {
      panel.hidden = panel.getAttribute("data-dims") !== data.sku;
    });
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, "", data.url);
    }
    if (announce) {
      announce.textContent =
        data.label + ": price " + data.price + (data.off ? ", " + data.off : "");
    }
  }

  if (options) {
    options.addEventListener("change", function (event) {
      if (event.target && event.target.name === "variant") chooseVariant(event.target.value);
    });
    // The form's own button is only for pages without JavaScript.
    options.addEventListener("submit", function (event) {
      event.preventDefault();
    });
  }

  /* ---------- Quantity ---------- */

  var quantity = document.querySelector("[data-qty]");
  var MIN = 1;
  var MAX = quantity ? Number(quantity.max) || 10 : 10;

  function readQuantity() {
    var value = quantity ? parseInt(quantity.value, 10) : MIN;
    if (isNaN(value)) value = MIN;
    return Math.min(MAX, Math.max(MIN, value));
  }

  function setQuantity(value) {
    if (!quantity) return;
    quantity.value = String(Math.min(MAX, Math.max(MIN, value)));
    document.querySelectorAll("[data-qty-step]").forEach(function (button) {
      var step = Number(button.getAttribute("data-qty-step"));
      button.disabled = step < 0 ? readQuantity() <= MIN : readQuantity() >= MAX;
    });
  }

  document.querySelectorAll("[data-qty-step]").forEach(function (button) {
    button.addEventListener("click", function () {
      setQuantity(readQuantity() + Number(button.getAttribute("data-qty-step")));
    });
  });
  if (quantity) {
    quantity.addEventListener("change", function () {
      setQuantity(readQuantity());
    });
  }

  /* ---------- Add to cart ---------- */

  var buy = document.querySelector("[data-buy]");
  var addButton = document.querySelector("[data-add]");
  var added = document.querySelector("[data-added]");
  var buyError = document.querySelector("[data-buy-error]");
  var addedNote = document.querySelector("[data-added-note]");
  var returnTo = null;
  var sending = false;

  function closeAdded() {
    if (!added || added.hidden) return;
    added.hidden = true;
    if (returnTo) returnTo.focus({ preventScroll: true });
  }

  function showAdded(note) {
    if (addedNote) {
      addedNote.textContent = note || "";
      addedNote.hidden = !note;
    }
    if (added) {
      added.hidden = false;
      added.focus();
    }
  }

  function showRefused(message) {
    if (!buyError) return;
    buyError.textContent = message || "";
    buyError.hidden = !message;
  }

  function addToCart(from) {
    if (sending || !buy) return;
    returnTo = from;
    showRefused("");
    if (quantity) quantity.value = String(readQuantity());
    if (!window.fetch || !window.FormData) {
      showAdded("");
      return;
    }
    sending = true;
    window
      .fetch(buy.action, {
        method: "POST",
        body: new FormData(buy),
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      })
      .then(function (response) {
        return response.json().then(
          function (answer) {
            return { ok: response.ok, answer: answer };
          },
          function () {
            return null; // Not the cart's answer: no server behind the page.
          }
        );
      })
      .then(function (result) {
        sending = false;
        if (!result) {
          showAdded("");
        } else if (result.ok) {
          if (window.QNCCart) window.QNCCart.set(result.answer.count);
          // A note only when the quantity was limited to 10.
          var note = result.answer.message || "";
          showAdded(/the most for one item/.test(note) ? note : "");
        } else {
          showRefused(result.answer.message);
          if (buyError) buyError.focus();
        }
      })
      .catch(function () {
        sending = false;
        showAdded("");
      });
  }

  if (buy) {
    buy.addEventListener("submit", function (event) {
      event.preventDefault();
      addToCart(addButton);
    });
  }
  if (added) {
    added.querySelector("[data-added-close]").addEventListener("click", closeAdded);
    added.addEventListener("keydown", function (event) {
      if (event.key === "Escape") closeAdded();
    });
  }

  /* ---------- The phone's buy bar ---------- */

  var bar = document.querySelector("[data-buy-bar]");
  if (bar && addButton && "IntersectionObserver" in window) {
    var buttonGone = false;
    var footerShown = false;

    var update = function () {
      var shown = phone.matches && buttonGone && !footerShown;
      if (shown) bar.hidden = false;
      bar.classList.toggle("is-shown", shown);
      root.classList.toggle("has-buy-bar", shown);
      if (!shown) {
        window.setTimeout(function () {
          if (!bar.classList.contains("is-shown")) bar.hidden = true;
        }, reducedMotion.matches ? 0 : 240);
      }
    };

    // Gone means scrolled up past it, not still below on the way down.
    new IntersectionObserver(function (entries) {
      var entry = entries[entries.length - 1];
      buttonGone = !entry.isIntersecting && entry.boundingClientRect.bottom < 0;
      update();
    }).observe(addButton);

    var footer = document.querySelector(".site-footer");
    if (footer) {
      new IntersectionObserver(function (entries) {
        footerShown = entries[entries.length - 1].isIntersecting;
        update();
      }).observe(footer);
    }

    phone.addEventListener("change", update);
    bar.querySelector("[data-bar-add]").addEventListener("click", function (event) {
      addToCart(event.currentTarget);
    });
  }

  /* ---------- You may also like ---------- */

  var related = document.querySelector("[data-rail]");
  var rail = related && related.querySelector("[data-rail-list]");
  var railButtons = related && related.querySelector("[data-rail-buttons]");
  if (rail && railButtons) {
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
})();
