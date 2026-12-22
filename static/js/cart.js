/* Cart page (docs/DESIGN.md, "Cart"). Without this script every button is a form that
   reloads the page.

   Money: no maths here. Each line carries core.tax.calculate_gst's line total and GST in paise
   for quantities 1 to 10 (data-cart-totals and data-cart-gst, from the server). A quantity
   change picks the matching numbers; the subtotal, total and GST are their sums (GST is
   rounded per line, so the sums equal calculate_gst over the whole cart).

   - Quantity (1 to 10), Remove, Undo and Clear cart change the page at once, announce the
     change, update the header count (window.QNCCart in site.js) and send the same form in
     the background, so a reload shows the same cart. With no server behind the page (the
     GitHub Pages preview) only the page changes.
   - Remove puts "<name> removed. Undo" in place of the line. Removing the last line shows the
     empty cart.
   - Phones: the bar with the total and Checkout shows once the summary's Checkout button has
     scrolled up out of view, and hides when it comes back or while the footer is on screen. */
(function () {
  "use strict";

  var cart = document.querySelector("[data-cart]");
  var list = cart && cart.querySelector("[data-cart-lines]");
  if (!list) return;

  var root = document.documentElement;
  var MAX = 10;
  var announce = document.querySelector("[data-cart-announce]");
  var empty = document.querySelector("[data-cart-empty]");
  var summary = cart.querySelector(".cart-summary");
  var clearForm = cart.querySelector("[data-cart-clear]");
  var bar = document.querySelector("[data-cart-bar]");

  /* ---------- Rupees, as core/templatetags/money.py inr shows them ---------- */

  function rupees(paise) {
    var whole = String(Math.floor(paise / 100));
    var cents = paise % 100;
    if (whole.length > 3) {
      whole = whole.slice(0, -3).replace(/\B(?=(\d{2})+$)/g, ",") + "," + whole.slice(-3);
    }
    return "\u20b9" + whole + (cents ? "." + (cents < 10 ? "0" : "") + cents : "");
  }

  function numbers(line, name) {
    return line.getAttribute(name).split(",").map(Number);
  }

  function liveLines() {
    return Array.prototype.filter.call(list.querySelectorAll("[data-cart-line]"), function (line) {
      return !line.hidden;
    });
  }

  function quantityOf(line) {
    var input = line.querySelector("[data-cart-qty-input]");
    var value = parseInt(input.value, 10);
    if (isNaN(value)) value = 1;
    return Math.min(MAX, Math.max(1, value));
  }

  function items(count) {
    return "(" + count + " item" + (count === 1 ? "" : "s") + ")";
  }

  function setAll(selector, text) {
    document.querySelectorAll(selector).forEach(function (element) {
      element.textContent = text;
    });
  }

  /* ---------- The summary ---------- */

  function refresh() {
    var lines = liveLines();
    var total = 0;
    var gst = 0;
    var count = 0;
    lines.forEach(function (line) {
      var quantity = quantityOf(line);
      var lineTotal = numbers(line, "data-cart-totals")[quantity - 1];
      total += lineTotal;
      gst += numbers(line, "data-cart-gst")[quantity - 1];
      count += quantity;
      line.querySelector("[data-cart-line-total]").textContent = rupees(lineTotal);
      line.querySelectorAll("[data-cart-step]").forEach(function (button) {
        var step = Number(button.getAttribute("data-cart-step"));
        button.disabled = step < 0 ? quantity <= 1 : quantity >= MAX;
      });
    });
    setAll("[data-cart-subtotal]", rupees(total));
    setAll("[data-cart-total]", rupees(total));
    setAll("[data-cart-bar-total]", rupees(total));
    setAll("[data-cart-gst-total]", rupees(gst));
    setAll("[data-cart-items]", items(count));
    setAll("[data-cart-count]", items(count));
    document.querySelectorAll("[data-cart-count]").forEach(function (heading) {
      heading.hidden = count === 0;
    });
    if (window.QNCCart) window.QNCCart.set(count);

    var none = lines.length === 0;
    if (summary) summary.hidden = none;
    if (clearForm) clearForm.hidden = none;
    if (empty) empty.hidden = !none;
    if (none) showBar(false);
    return count;
  }

  /* ---------- Sending a change in the background ---------- */

  function send(form, values) {
    if (!window.fetch || !window.FormData) return;
    var data = new FormData(form);
    Object.keys(values || {}).forEach(function (key) {
      data.set(key, values[key]);
    });
    window
      .fetch(form.action, {
        method: "POST",
        body: data,
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      })
      .then(function (response) {
        return response.json();
      })
      .then(function (answer) {
        // The server's count wins: it is the cart a reload would show.
        if (answer && typeof answer.count === "number" && window.QNCCart) {
          window.QNCCart.set(answer.count);
        }
      })
      .catch(function () {
        // No server (the GitHub Pages preview): the page has already changed.
      });
  }

  function say(text) {
    if (!announce) return;
    announce.textContent = "";
    window.setTimeout(function () {
      announce.textContent = text;
    }, 60);
  }

  /* ---------- Quantity ---------- */

  function changeQuantity(line, quantity) {
    var form = line.querySelector("[data-cart-qty]");
    var input = line.querySelector("[data-cart-qty-input]");
    quantity = Math.min(MAX, Math.max(1, quantity));
    input.value = String(quantity);
    refresh();
    say(
      line.getAttribute("data-cart-name") +
        ": " +
        quantity +
        ". Total " +
        line.querySelector("[data-cart-line-total]").textContent +
        "."
    );
    send(form, { quantity: String(quantity), step: "0" });
  }

  /* ---------- Remove and Undo ---------- */

  function removeLine(line) {
    var name = line.getAttribute("data-cart-name");
    var quantity = quantityOf(line);
    var position = liveLines().indexOf(line);
    var notice = document.createElement("li");
    notice.className = "cart-line cart-line--removed";
    var box = document.createElement("div");
    box.className = "cart-undo";
    var text = document.createElement("p");
    text.textContent = name + " removed.";
    var undo = document.createElement("button");
    undo.className = "cart-link";
    undo.type = "button";
    undo.textContent = "Undo";
    var hidden = document.createElement("span");
    hidden.className = "visually-hidden";
    hidden.textContent = " removing " + name;
    undo.appendChild(hidden);
    box.appendChild(text);
    box.appendChild(undo);
    notice.appendChild(box);

    line.hidden = true;
    line.parentNode.insertBefore(notice, line);
    var count = refresh();
    say(name + " removed." + (count === 0 ? " Your cart is empty." : ""));
    undo.focus();
    send(line.querySelector("[data-cart-remove]"));

    undo.addEventListener("click", function () {
      notice.remove();
      line.hidden = false;
      refresh();
      say(name + " is back in your cart.");
      line.querySelector("[data-cart-link]").focus();
      send(line.querySelector("[data-cart-remove]"), {
        action: "restore",
        quantity: String(quantity),
        position: String(position),
      });
    });
  }

  /* ---------- Wiring ---------- */

  list.querySelectorAll("[data-cart-line]").forEach(function (line) {
    var form = line.querySelector("[data-cart-qty]");
    var input = line.querySelector("[data-cart-qty-input]");
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var step = event.submitter ? Number(event.submitter.value) || 0 : 0;
      changeQuantity(line, quantityOf(line) + step);
    });
    input.addEventListener("change", function () {
      changeQuantity(line, quantityOf(line));
    });
    line.querySelector("[data-cart-remove]").addEventListener("submit", function (event) {
      event.preventDefault();
      removeLine(line);
    });
  });

  if (clearForm) {
    clearForm.addEventListener("submit", function (event) {
      event.preventDefault();
      list.textContent = "";
      refresh();
      say("Your cart is empty.");
      if (empty) {
        empty.setAttribute("tabindex", "-1");
        empty.focus();
      }
      send(clearForm);
    });
  }

  /* ---------- The phone's bar ---------- */

  var phone = window.matchMedia("(max-width: 56.25em)");
  var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  var checkout = cart.querySelector("[data-cart-checkout]");
  var buttonGone = false;
  var footerShown = false;

  function showBar(wanted) {
    if (!bar) return;
    var shown = wanted && phone.matches && buttonGone && !footerShown && liveLines().length > 0;
    if (shown) bar.hidden = false;
    bar.classList.toggle("is-shown", shown);
    root.classList.toggle("has-cart-bar", shown);
    if (!shown) {
      window.setTimeout(function () {
        if (!bar.classList.contains("is-shown")) bar.hidden = true;
      }, reducedMotion.matches ? 0 : 240);
    }
  }

  if (bar && checkout && "IntersectionObserver" in window) {
    // Gone means scrolled up past it, not still below on the way down.
    new IntersectionObserver(function (entries) {
      var entry = entries[entries.length - 1];
      buttonGone = !entry.isIntersecting && entry.boundingClientRect.bottom < 0;
      showBar(true);
    }).observe(checkout);

    var footer = document.querySelector(".site-footer");
    if (footer) {
      new IntersectionObserver(function (entries) {
        footerShown = entries[entries.length - 1].isIntersecting;
        showBar(true);
      }).observe(footer);
    }
    phone.addEventListener("change", function () {
      showBar(true);
    });
  }
})();
