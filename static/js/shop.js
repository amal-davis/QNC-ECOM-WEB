/* Shop listing (docs/DESIGN.md §8.5). No libraries. Without it the page still works: the
   filters are a normal form with every group open, the price as two drop-downs (inside
   <noscript>) and Apply, and Sort is a select with its own button.

   - The product cards are set down as on the home page (motion.js).
   - Filter groups open and close (their heading buttons, aria-expanded); closed groups are
     kept in sessionStorage for the visit. "Show all (N)" shows a long group's other options.
   - Price: the slider is static/js/price-slider.js (loaded first). Here its value goes in
     the hidden "price" field (price=<min>-<max>, either end open; none when both are):
     "qnc:price-change" (a handle let go) applies it from 1100 px, and in the phone panel
     "qnc:price-input" and "qnc:price-change" only update the count.
   - The form sends to the category URL; the server sends one product type on to its clean
     URL (/shop/steel/lockers/) and keeps two or more as type=<slug>.
   - From 1100 px a choice applies at once (a handle when it is let go).
   - Up to 1099 px the bar's Filter button opens the filters as a full-height panel: focus
     stays inside, Escape and the close button shut it, the page behind does not scroll,
     and "Show N products" counts the matches from the products' filter values on the page
     (#shop-filter-data). "Clear" and "Clear all" untick there instead of leaving the page.
   - Sort: a button opens the list of sort links (a small panel from the bottom up to
     1099 px). */
(function () {
  "use strict";

  var motion = window.QNCMotion;
  if (motion && motion.ok) {
    try {
      motion.mark(".shop-grid .product-card", "motion-set", 0.09, 4);
      motion.start();
    } catch (error) {
      motion.fail(error);
    }
  }

  var root = document.documentElement;
  var wide = window.matchMedia("(min-width: 68.75em)");
  var STORE = "qnc-shop-closed-groups";

  // ---------- Dialog helpers: focus stays inside, Escape closes ----------

  function focusable(box) {
    return Array.prototype.filter.call(
      box.querySelectorAll("a[href], button, input, select, [tabindex]:not([tabindex='-1'])"),
      function (element) {
        return !element.disabled && element.getClientRects().length > 0;
      }
    );
  }

  function trap(box, close) {
    return function (event) {
      if (event.key === "Escape") {
        event.preventDefault();
        close();
        return;
      }
      if (event.key !== "Tab") return;
      var items = focusable(box);
      if (!items.length) return;
      var first = items[0];
      var last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
  }

  // ---------- Sort ----------

  var sortToggle = document.querySelector("[data-sort-toggle]");
  var sortPanel = document.querySelector("[data-sort-panel]");
  if (sortToggle && sortPanel) setUpSort();

  function setUpSort() {
    var sheet = sortPanel.querySelector(".sort__sheet");
    var keys = trap(sheet, function () {
      closeSort(false);
    });

    function openSort() {
      sortPanel.hidden = false;
      sortToggle.setAttribute("aria-expanded", "true");
      if (!wide.matches) {
        // Up to 1099 px it is a small panel over a dimmed page.
        sheet.setAttribute("role", "dialog");
        sheet.setAttribute("aria-modal", "true");
        root.classList.add("has-drawer");
      }
      document.addEventListener("keydown", keys);
      var current = sortPanel.querySelector("[aria-current]") || sortPanel.querySelector("a");
      if (current) current.focus();
    }

    function closeSort(quiet) {
      if (sortPanel.hidden) return;
      sortPanel.hidden = true;
      sortToggle.setAttribute("aria-expanded", "false");
      sheet.setAttribute("role", "group");
      sheet.removeAttribute("aria-modal");
      root.classList.remove("has-drawer");
      document.removeEventListener("keydown", keys);
      if (!quiet) sortToggle.focus();
    }

    sortToggle.addEventListener("click", function () {
      if (sortPanel.hidden) openSort();
      else closeSort(false);
    });
    sortPanel.querySelector("[data-sort-close]").addEventListener("click", function () {
      closeSort(false);
    });
    // A click on the dimmed page (phones) or anywhere outside the list (desktop) closes it.
    document.addEventListener("click", function (event) {
      if (sortPanel.hidden) return;
      if (sortToggle.contains(event.target) || sheet.contains(event.target)) return;
      closeSort(true);
    });
    wide.addEventListener("change", function () {
      closeSort(true);
    });
  }

  // ---------- Filters ----------

  var panel = document.querySelector("[data-filters]");
  if (!panel) return;
  var form = panel.querySelector("form");
  var openButton = document.querySelector("[data-filters-open]");
  var closeButton = panel.querySelector("[data-filters-close]");
  var apply = panel.querySelector("[data-filters-apply]");
  var clearAll = panel.querySelector("[data-filters-clear]");
  var status = panel.querySelector("[data-filters-status]");
  var dataScript = document.getElementById("shop-filter-data");
  var products = dataScript ? JSON.parse(dataScript.textContent) : [];
  var lastFocus = null;

  function isPanel() {
    return panel.classList.contains("is-open");
  }

  // Groups open and close; closed ones are remembered for the visit.
  function closedGroups() {
    try {
      return JSON.parse(window.sessionStorage.getItem(STORE)) || [];
    } catch (error) {
      return [];
    }
  }
  function saveClosed(list) {
    try {
      window.sessionStorage.setItem(STORE, JSON.stringify(list));
    } catch (error) {
      /* Storage may be off: the groups simply start open. */
    }
  }
  function setGroup(group, open) {
    var toggle = group.querySelector("[data-group-toggle]");
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    document.getElementById(toggle.getAttribute("aria-controls")).hidden = !open;
  }
  var closed = closedGroups();
  panel.querySelectorAll("[data-group]").forEach(function (group) {
    var key = group.getAttribute("data-group");
    if (closed.indexOf(key) !== -1) setGroup(group, false);
    group.querySelector("[data-group-toggle]").addEventListener("click", function () {
      var open = this.getAttribute("aria-expanded") !== "true";
      setGroup(group, open);
      var list = closedGroups().filter(function (item) {
        return item !== key;
      });
      if (!open) list.push(key);
      saveClosed(list);
    });

    // "Show all (N)" and "Show fewer".
    var more = group.querySelector("[data-show-all]");
    if (more) {
      more.addEventListener("click", function () {
        var showAll = more.getAttribute("aria-expanded") !== "true";
        more.setAttribute("aria-expanded", showAll ? "true" : "false");
        more.textContent = showAll ? "Show fewer" : more.getAttribute("data-label-all");
        if (showAll) group.removeAttribute("data-collapsed");
        else group.setAttribute("data-collapsed", "");
      });
    }

    // "Clear": in the phone panel it unticks the group; elsewhere it is a link.
    var clear = group.querySelector("[data-group-clear]");
    if (clear) {
      clear.addEventListener("click", function (event) {
        if (!isPanel()) return;
        event.preventDefault();
        clearGroup(group);
        changed();
      });
    }
  });

  function clearGroup(group) {
    group.querySelectorAll("input[type=checkbox], input[type=radio]").forEach(function (box) {
      box.checked = false;
    });
    if (group.getAttribute("data-group") === "price" && price) price.reset();
  }

  // ---------- Price ----------

  var price = setUpPrice(panel.querySelector("[data-price]"));

  function setUpPrice(box) {
    if (!box) return null;
    var slider = box.querySelector(".price-slider");
    var value = box.querySelector("[data-price-value]");
    if (window.QNCPriceSlider) window.QNCPriceSlider.init(box);
    if (!slider || !slider.qncPrice) return null;
    var current = slider.qncPrice.result();

    // The hidden field sends the slider's value with the form; it is left out when empty.
    function keep(result) {
      current = result;
      value.value = result.param;
      value.disabled = !result.param;
    }
    keep(current);

    slider.addEventListener("qnc:price-input", function (event) {
      keep(event.detail);
      if (isPanel()) showCount();
    });
    slider.addEventListener("qnc:price-change", function (event) {
      keep(event.detail);
      changed();
    });

    return {
      reset: function () {
        slider.qncPrice.reset();
        keep(slider.qncPrice.result());
      },
      // [low, high] in rupees, null for an open end.
      limits: function () {
        return [current.min, current.max];
      },
    };
  }

  // ---------- Live count and applying ----------

  function chosen() {
    var groups = {};
    form.querySelectorAll("input[type=checkbox]:checked").forEach(function (box) {
      (groups[box.name] = groups[box.name] || []).push(box.value);
    });
    return groups;
  }

  // The "Show N products" count follows every group.
  function count() {
    var groups = chosen();
    var limits = price ? price.limits() : [null, null];
    var types = groups.type || [];
    var discount = form.querySelector("input[name=discount]:checked");
    return products.filter(function (product) {
      if (limits[0] !== null && product.price < limits[0]) return false;
      if (limits[1] !== null && product.price > limits[1]) return false;
      if (types.length && types.indexOf(product.type) === -1) return false;
      if (discount && product.discount < Number(discount.value)) return false;
      return true;
    }).length;
  }

  function showCount() {
    var n = count();
    apply.textContent = "Show " + n + " product" + (n === 1 ? "" : "s");
    status.textContent = n + " product" + (n === 1 ? "" : "s") + " match";
  }

  function changed() {
    if (isPanel()) showCount();
    else if (wide.matches) form.submit();
  }

  // Ticks apply at once. The price applies on "qnc:price-change" (above), not on the range
  // inputs' own "change".
  form.addEventListener("change", function (event) {
    if (event.target.type !== "range") changed();
  });

  // ---------- The phone and tablet panel ----------

  var panelKeys = trap(panel, close);

  function open() {
    lastFocus = document.activeElement;
    panel.classList.add("is-open");
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-modal", "true");
    openButton.setAttribute("aria-expanded", "true");
    root.classList.add("has-drawer");
    showCount();
    document.addEventListener("keydown", panelKeys);
    if (closeButton) closeButton.focus();
  }

  function close() {
    if (!isPanel()) return;
    panel.classList.remove("is-open");
    panel.removeAttribute("role");
    panel.removeAttribute("aria-modal");
    openButton.setAttribute("aria-expanded", "false");
    root.classList.remove("has-drawer");
    document.removeEventListener("keydown", panelKeys);
    status.textContent = "";
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  if (openButton) openButton.addEventListener("click", open);
  if (closeButton) closeButton.addEventListener("click", close);

  // In the panel, "Clear all" unticks everything; "Show N products" then applies it.
  if (clearAll) {
    clearAll.addEventListener("click", function (event) {
      if (!isPanel()) return;
      event.preventDefault();
      panel.querySelectorAll("[data-group]").forEach(clearGroup);
      showCount();
    });
  }

  // Grown past 1099 px with the panel open: the filters are a column again.
  wide.addEventListener("change", function () {
    if (wide.matches) close();
  });
})();
