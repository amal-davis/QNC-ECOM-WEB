/* The site's motion (docs/DESIGN.md section 13), on every page. No libraries.
   static/css/motion.css has the matching rules.

   - The parts in REVEAL fade up the first time they come into view. Cards in one row follow
     each other. Whatever is on the screen when the page opens is never hidden.
   - The pictures in ZOOM grow slowly, once, from the first time they are seen.
   - The order's progress line (STATUS) fills once, when it is seen.
   - LIGHT pages (cart, checkout, payment, orders, log in) have only the banner's zoom and STATUS.

   It does nothing with reduced motion or without IntersectionObserver. If anything fails,
   .motion goes from <html> and every part shows. One observer watches everything; a part is
   let go once it has been seen. The banner slider and the 3D scene have scripts of their own;
   plan-scene.js uses window.QNCMotion (ok, fail) and runs only while .motion is on. */
(function () {
  "use strict";

  // Never a form, a price outside a card, a button on its own, an error or a message.
  var REVEAL = [
    // Home
    ".night-heading, .night-offer, .night-main-action, .night-tiles > li, .night .card-grid > li",
    ".night .reviews, .band__text, .night-help",
    // The words of the 3D scene (plan-scene.css: they only fade)
    ".plan3d__text",
    // Home interior, its rooms, About and Contact
    ".in-bar-rooms li, .in-contact li, .in-spreads > .section-heading, .in-spread__media, .in-spread__text",
    ".in-head, .in-gallery > li, .in-details, .in-process > .section-heading, .in-steps > li, .in-video",
    ".in-enquiry__side, .in-more > .section-heading, .in-more__grid > li",
    ".about-panel, .about-story__rest, .about-range > .section-heading, .about-range > .about-text",
    ".category-panels > li, .about-interior, .about-more > section, .about-business",
    ".showroom__media, .showroom__card, .grievance > h2, .grievance__group",
    // Order history: its cards, when the page is first opened (historyChanged)
    ".co-history > li",
    // The shop: product cards only
    ".shop-grid > li",
    // Product page: only what is under the product
    ".product-top ~ .section .section-heading, .product-top ~ .section .rail > li, .product-top ~ .section .help",
  ].join(",");
  // Boxes with a picture (.pic) that they cut off at their edges.
  var ZOOM =
    ".paths__media, .night-tile__media, .band__media, .in-hero, .in-room__media, .in-spread__media, " +
    ".in-photo, .in-more__room, .category-panels .tile, .about-interior, .showroom__media, " +
    ".co-track, .co-done__picture, .co-band__picture";
  var STATUS = ".co-progress";
  var LIGHT = ".cart-body, .checkout-body, .account-body";
  var STEP = 0.07; // seconds between two cards in a row
  var MOST = 6; // cards that follow each other; any more come with the sixth

  var root = document.documentElement;
  var ok =
    !!window.matchMedia &&
    !window.matchMedia("(prefers-reduced-motion: reduce)").matches &&
    "IntersectionObserver" in window;

  // Until the visitor does something, the page is still opening: a part that comes into view
  // (a link to #enquiry, Back, a reload half way down) shows at once.
  var used = false;

  function fail(error) {
    root.classList.remove("motion");
    if (window.console) window.console.error(error);
  }

  function all(selector) {
    return Array.prototype.slice.call(document.querySelectorAll(selector));
  }

  // The part of a shop address that names the category: "steel", or "" for the whole shop.
  function category(path) {
    var rest = path.split("/shop/")[1];
    return rest === undefined ? null : rest.split("/")[0];
  }

  // Product cards fade up when a shop page is opened, not when its filters, sort or page
  // change. A product type ticked on /shop/ opens that category's page, so coming from /shop/
  // counts as a change too.
  function shopChanged() {
    var changed = false;
    new URLSearchParams(window.location.search).forEach(function (value, key) {
      if (key !== "q") changed = true;
    });
    if (changed || !document.referrer) return changed;
    var from = new URL(document.referrer);
    var before = from.origin === window.location.origin ? category(from.pathname) : null;
    return before === "" || (before !== null && before === category(window.location.pathname));
  }

  // Order history: still on ?page=N, and when coming from another of its pages.
  function historyChanged() {
    if (new URLSearchParams(window.location.search).has("page")) return true;
    if (!document.referrer) return false;
    var from = new URL(document.referrer);
    return from.origin === window.location.origin && from.pathname === window.location.pathname;
  }

  function start() {
    var waiting = [];

    if (!document.body.matches(LIGHT)) {
      var shopStill = document.querySelector(".shop-grid") && shopChanged();
      var historyStill = document.querySelector(".co-history") && historyChanged();
      // Measure everything first, then hide.
      waiting = all(REVEAL).filter(function (part) {
        if (shopStill && part.parentNode.matches(".shop-grid")) return false;
        if (historyStill && part.parentNode.matches(".co-history")) return false;
        return part.getClientRects().length && part.getBoundingClientRect().top >= window.innerHeight;
      });
    }

    function show(part, place) {
      part.style.setProperty("--d", (Math.min(place, MOST - 1) * STEP).toFixed(2) + "s");
      part.classList.add("is-in");
      window.setTimeout(function () {
        part.classList.remove("motion-rise");
        part.style.removeProperty("--d");
      }, 1400);
    }

    function showAtOnce(part) {
      part.classList.remove("motion-rise");
      if (!part.classList.contains("motion-zoom")) observer.unobserve(part);
    }

    // The whole row comes with its first card, also the cards past the edge of a sliding row.
    // Parts the visitor jumped over (a link further down) show at once, above the screen.
    function reveal(part) {
      var top = part.getBoundingClientRect().top;
      var row = waiting.filter(function (other) {
        return (
          other === part ||
          (other.parentNode === part.parentNode &&
            Math.abs(other.getBoundingClientRect().top - top) < 2)
        );
      });
      var passed = waiting.filter(function (other) {
        return row.indexOf(other) < 0 && other.getBoundingClientRect().bottom <= 0;
      });
      waiting = waiting.filter(function (other) {
        return row.indexOf(other) < 0 && passed.indexOf(other) < 0;
      });
      passed.forEach(showAtOnce);
      row.forEach(function (other, place) {
        if (!used) return showAtOnce(other);
        show(other, place);
        if (!other.classList.contains("motion-zoom")) observer.unobserve(other);
      });
    }

    var observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          var part = entry.target;
          if (!entry.isIntersecting) return;
          if (waiting.indexOf(part) >= 0) reveal(part);
          part.classList.add("is-in");
          observer.unobserve(part);
        });
      },
      { rootMargin: "0px 0px -8% 0px" }
    );

    ["wheel", "touchstart", "pointerdown", "mousedown", "keydown"].forEach(function (name) {
      window.addEventListener(
        name,
        function () {
          used = true;
        },
        { capture: true, once: true, passive: true }
      );
    });

    waiting.forEach(function (part) {
      part.classList.add("motion-rise");
    });
    var pictures = all(ZOOM);
    pictures.forEach(function (box) {
      box.classList.add("motion-zoom");
    });
    root.classList.add("motion");
    waiting.concat(pictures, all(STATUS)).forEach(function (part) {
      observer.observe(part);
    });
  }

  window.QNCMotion = { ok: ok, fail: fail };
  if (!ok) return;
  try {
    start();
  } catch (error) {
    fail(error);
  }
})();
