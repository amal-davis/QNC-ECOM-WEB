/* Product page (docs/DESIGN.md "Product page"). No libraries. Without it the page still
   works: the pictures scroll sideways, the variant choice is a form with a button, Add to
   cart goes to the cart page and the information sections open and close by themselves.

   - Cards in "You may also like" are set down as on the home page (motion.js).
   - Gallery: the thumbnails (from 901 px) move the row to their picture; swiping (phones)
     updates "1 / 4" and the current thumbnail. A picture opens the viewer.
   - Viewer: a modal <dialog> (focus stays inside, Escape closes it), Previous and Next, and
     the Left and Right arrow keys. Focus goes back to the picture that opened it.
   - Variants: choosing one redraws the price, size line, status, Dimensions panel, WhatsApp
     link and the buy bar's price, puts ?variant=<sku> in the URL without reloading, and
     announces the new price. The data comes from #product-variants (the server's).
   - Quantity: one less and one more, from 1 to 10.
   - Add to cart (UI only until the cart is built): shows "Added to cart" and adds the
     quantity to the header's count for this visit (window.QNCCart in site.js).
   - "You may also like": Previous and Next buttons when the row is wider than the screen.
   - Phones: the buy bar shows once the main Add to cart button has scrolled up out of
     view, and hides when it comes back or while the footer is on screen. */
(function () {
  "use strict";

  var root = document.documentElement;
  var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  var phone = window.matchMedia("(max-width: 56.25em)");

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

  /* ---------- Gallery ---------- */

  var gallery = document.querySelector("[data-gallery]");
  var slides = gallery && gallery.querySelector("[data-gallery-slides]");
  var thumbs = gallery ? gallery.querySelectorAll("[data-gallery-thumb]") : [];
  var counter = gallery && gallery.querySelector("[data-gallery-index]");

  function slideIndex() {
    if (!slides || !slides.clientWidth) return 0;
    return Math.round(slides.scrollLeft / slides.clientWidth);
  }

  function showSlide(index) {
    if (!slides) return;
    slides.scrollTo({ left: index * slides.clientWidth, behavior: behaviour() });
  }

  function markSlide(index) {
    if (counter) counter.textContent = String(index + 1);
    thumbs.forEach(function (thumb, i) {
      if (i === index) {
        thumb.setAttribute("aria-current", "true");
      } else {
        thumb.removeAttribute("aria-current");
      }
    });
  }

  if (slides) {
    var waiting = false;
    slides.addEventListener(
      "scroll",
      function () {
        if (waiting) return;
        waiting = true;
        window.requestAnimationFrame(function () {
          waiting = false;
          markSlide(slideIndex());
        });
      },
      { passive: true }
    );
    thumbs.forEach(function (thumb) {
      thumb.addEventListener("click", function () {
        var index = Number(thumb.getAttribute("data-gallery-thumb"));
        markSlide(index);
        showSlide(index);
      });
    });
  }

  /* ---------- Viewer ---------- */

  var viewer = document.querySelector("[data-viewer]");
  if (viewer && typeof viewer.showModal === "function") {
    var pictures = viewer.querySelectorAll("[data-viewer-picture]");
    var viewerIndex = viewer.querySelector("[data-viewer-index]");
    var current = 0;
    var opener = null;

    var show = function (index) {
      current = (index + pictures.length) % pictures.length;
      pictures.forEach(function (picture, i) {
        picture.hidden = i !== current;
        if (i === current) picture.loading = "eager";
      });
      if (viewerIndex) viewerIndex.textContent = String(current + 1);
    };

    document.querySelectorAll("[data-viewer-open]").forEach(function (button) {
      button.addEventListener("click", function () {
        opener = button;
        show(Number(button.getAttribute("data-viewer-open")));
        viewer.showModal();
      });
    });

    viewer.querySelectorAll("[data-viewer-step]").forEach(function (button) {
      button.addEventListener("click", function () {
        show(current + Number(button.getAttribute("data-viewer-step")));
      });
    });

    viewer.querySelector("[data-viewer-close]").addEventListener("click", function () {
      viewer.close();
    });

    viewer.addEventListener("keydown", function (event) {
      if (pictures.length < 2) return;
      if (event.key === "ArrowRight") {
        event.preventDefault();
        show(current + 1);
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        show(current - 1);
      }
    });

    // Back in the page: the gallery shows the picture last seen, and focus returns.
    viewer.addEventListener("close", function () {
      markSlide(current);
      if (slides) slides.scrollTo({ left: current * slides.clientWidth, behavior: "auto" });
      if (opener) {
        var target = document.querySelector('[data-viewer-open="' + current + '"]') || opener;
        target.focus({ preventScroll: true });
      }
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

  /* ---------- Add to cart (UI only until the cart is built) ---------- */

  var buy = document.querySelector("[data-buy]");
  var addButton = document.querySelector("[data-add]");
  var added = document.querySelector("[data-added]");
  var returnTo = null;

  function closeAdded() {
    if (!added || added.hidden) return;
    added.hidden = true;
    if (returnTo) returnTo.focus({ preventScroll: true });
  }

  function addToCart(from) {
    var cart = window.QNCCart;
    if (cart) cart.set(cart.get() + readQuantity());
    returnTo = from;
    if (added) {
      added.hidden = false;
      added.focus();
    }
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

  var rail = document.querySelector("[data-rail-list]");
  var railButtons = document.querySelector("[data-rail-buttons]");
  if (rail && railButtons) {
    var previous = railButtons.querySelector('[data-rail-step="-1"]');
    var next = railButtons.querySelector('[data-rail-step="1"]');
    var updateRail = function () {
      var room = rail.scrollWidth - rail.clientWidth;
      railButtons.hidden = room <= 1;
      previous.disabled = rail.scrollLeft <= 1;
      next.disabled = rail.scrollLeft >= room - 1;
    };
    [previous, next].forEach(function (button) {
      button.addEventListener("click", function () {
        var step = Number(button.getAttribute("data-rail-step"));
        rail.scrollBy({ left: step * rail.clientWidth, behavior: behaviour() });
      });
    });
    rail.addEventListener("scroll", updateRail, { passive: true });
    window.addEventListener("resize", updateRail);
    updateRail();
  }
})();
