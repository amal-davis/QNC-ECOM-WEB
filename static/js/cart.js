/* Cart page (docs/DESIGN.md §8.7). Without this script every button is a form that reloads
   the page.

   Money: no maths here. Each line carries core.tax.calculate_gst's line total and GST in paise
   for quantities 1 to 10 (data-cart-totals and data-cart-gst, from the server).
   - A line's own total always changes at once, from those numbers.
   - Without a coupon, the summary changes at once too: its numbers are the lines' sums (GST
     is rounded per line, so the sums equal calculate_gst over the whole cart).
   - With a coupon, the summary is dimmed until the server answers: the discount and its split
     across the lines are worked out only on the server (cart.coupons).
   Every change is the page's own form, sent in the background; the server answers with the
   new summary (the same partials as the page), which replaces the one shown. With no server
   behind the page (the GitHub Pages preview, where there are no coupons) only the page
   changes.

   - Quantity (1 to 10, or to the stock: data-cart-max; a typed 0 removes the line), Remove, Undo and Clear cart, announced
     politely, and the header count (window.QNCCart in site.js).
   - Remove puts "<name> removed. Undo" in place of the line. Removing the last line shows the
     empty cart.
   - When the server took out or lowered a line (sold out, no longer sold), the page loads
     again and says so.
   - The coupon: Apply and Remove without reloading; the server's message shows under the box.
   - Phones: the bar with the total and Checkout shows once the summary's checkout button has
     scrolled up out of view, and hides when it comes back or while the footer is on screen. */
(function () {
  "use strict";

  var layout = document.querySelector("[data-cart]");
  var list = layout && layout.querySelector("[data-cart-lines]");
  if (!list) return;

  var root = document.documentElement;
  var MAX = 10;
  var announce = document.querySelector("[data-cart-announce]");
  var empty = layout.querySelector("[data-cart-empty]");
  var side = layout.querySelector("[data-cart-side]");
  var totalsBox = layout.querySelector("[data-cart-totals-box]");
  var couponBox = layout.querySelector("[data-cart-coupon-box]");
  var clearForm = layout.querySelector("[data-cart-clear]");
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

  function limitOf(line) {
    return Number(line.getAttribute("data-cart-max")) || MAX;
  }

  function quantityOf(line) {
    var input = line.querySelector("[data-cart-qty-input]");
    var value = parseInt(input.value, 10);
    if (isNaN(value)) value = 1;
    return Math.min(limitOf(line), Math.max(0, value));
  }

  function hasCoupon() {
    return Boolean(totalsBox && totalsBox.querySelector("[data-cart-discount]"));
  }

  function setAll(selector, text) {
    document.querySelectorAll(selector).forEach(function (element) {
      element.textContent = text;
    });
  }

  function say(text) {
    if (!announce || !text) return;
    announce.textContent = "";
    window.setTimeout(function () {
      announce.textContent = text;
    }, 60);
  }

  /* ---------- The page from the lines ---------- */

  function refresh() {
    var lines = liveLines();
    var total = 0;
    var gst = 0;
    var count = 0;
    lines.forEach(function (line) {
      var quantity = Math.max(1, quantityOf(line));
      var lineTotal = numbers(line, "data-cart-totals")[quantity - 1];
      total += lineTotal;
      gst += numbers(line, "data-cart-gst")[quantity - 1];
      count += quantity;
      line.querySelector("[data-cart-line-total]").textContent = rupees(lineTotal);
      var unit = line.querySelector("[data-cart-unit]");
      if (unit) unit.hidden = quantity <= 1 && !line.hasAttribute("data-cart-saving");
      line.querySelectorAll("[data-cart-step]").forEach(function (button) {
        var step = Number(button.getAttribute("data-cart-step"));
        button.disabled = step < 0 ? quantity <= 1 : quantity >= limitOf(line);
      });
      var stock = line.querySelector("[data-cart-stock]");
      if (stock) stock.hidden = quantity < limitOf(line);
    });
    setAll("[data-cart-count]", "(" + count + " item" + (count === 1 ? "" : "s") + ")");
    document.querySelectorAll("[data-cart-count]").forEach(function (heading) {
      heading.hidden = count === 0;
    });
    if (window.QNCCart) window.QNCCart.set(count);

    if (hasCoupon()) {
      // The server works out the discount: wait for its summary.
      if (totalsBox) totalsBox.classList.add("is-busy");
    } else {
      setAll("[data-cart-items]", "(" + count + ")");
      setAll("[data-cart-subtotal]", rupees(total));
      setAll("[data-cart-total]", rupees(total));
      setAll("[data-cart-bar-total]", rupees(total));
      setAll("[data-cart-gst-total]", rupees(gst));
    }

    var none = lines.length === 0;
    layout.classList.toggle("is-empty", none);
    if (side) side.hidden = none;
    if (clearForm) clearForm.hidden = none;
    if (empty) empty.hidden = !none;
    if (none) showBar(false);
    return count;
  }

  /* ---------- Sending a change; the server's summary ---------- */

  function useSummary(answer, couponToo) {
    var summary = answer && answer.summary;
    if (!summary) return;
    if (totalsBox) {
      totalsBox.innerHTML = summary.totals;
      totalsBox.classList.remove("is-busy");
    }
    if (couponBox && (couponToo || summary.dropped)) {
      couponBox.innerHTML = summary.coupon;
      wireCoupon();
    }
    setAll("[data-cart-bar-total]", summary.total);
    if (summary.dropped) say(summary.dropped);
  }

  function send(form, values, couponToo) {
    if (!window.fetch || !window.FormData) return Promise.resolve(null);
    var data = new FormData(form);
    Object.keys(values || {}).forEach(function (key) {
      data.set(key, values[key]);
    });
    return window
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
        if (answer && answer.reload) window.location.reload();
        // The server's count wins: it is the cart a reload would show.
        if (answer && typeof answer.count === "number" && window.QNCCart) {
          window.QNCCart.set(answer.count);
        }
        useSummary(answer, couponToo);
        return answer;
      })
      .catch(function () {
        // No server (the GitHub Pages preview): the page has already changed.
        if (totalsBox) totalsBox.classList.remove("is-busy");
        return null;
      });
  }

  /* ---------- Quantity ---------- */

  function changeQuantity(line, quantity) {
    quantity = Math.min(limitOf(line), quantity);
    if (quantity <= 0) {
      removeLine(line);
      return;
    }
    line.querySelector("[data-cart-qty-input]").value = String(quantity);
    line.setAttribute("data-cart-last", String(quantity));
    refresh();
    var stock = line.querySelector("[data-cart-stock]");
    say(
      line.getAttribute("data-cart-name") +
        ": " +
        quantity +
        ". " +
        line.querySelector("[data-cart-line-total]").textContent +
        "." +
        (stock && !stock.hidden ? " " + stock.textContent : "")
    );
    send(line.querySelector("[data-cart-qty]"), { quantity: String(quantity), step: "0" });
  }

  /* ---------- Remove and Undo ---------- */

  function removeLine(line) {
    var name = line.getAttribute("data-cart-name");
    // Undo brings back the last quantity above 0 (a typed 0 is what removed it).
    var input = line.querySelector("[data-cart-qty-input]");
    var quantity = quantityOf(line) || Number(line.getAttribute("data-cart-last")) || 1;
    input.value = String(quantity);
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
    var removeForm = line.querySelector("[data-cart-remove]");
    send(removeForm);

    undo.addEventListener("click", function () {
      notice.remove();
      line.hidden = false;
      refresh();
      say(name + " is back in your cart.");
      line.querySelector("[data-cart-link]").focus();
      send(removeForm, {
        action: "restore",
        quantity: String(quantity),
        position: String(position),
      });
    });
  }

  /* ---------- The coupon ---------- */

  function wireCoupon() {
    if (!couponBox) return;
    var apply = couponBox.querySelector("[data-coupon-form]");
    var remove = couponBox.querySelector("[data-coupon-remove]");
    if (apply) {
      apply.addEventListener("submit", function (event) {
        event.preventDefault();
        if (totalsBox) totalsBox.classList.add("is-busy");
        send(apply, {}, true).then(function (answer) {
          if (!answer) return;
          var message = couponBox.querySelector(".coupon__message");
          if (message) say(message.textContent);
          var field = couponBox.querySelector(".coupon__input");
          if (!answer.ok && field) field.focus();
        });
      });
    }
    if (remove) {
      remove.addEventListener("submit", function (event) {
        event.preventDefault();
        if (totalsBox) totalsBox.classList.add("is-busy");
        send(remove, {}, true).then(function (answer) {
          if (!answer) return;
          say(answer.message);
          var field = couponBox.querySelector(".coupon__input");
          if (field) field.focus();
        });
      });
    }
  }

  /* ---------- Wiring ---------- */

  list.querySelectorAll("[data-cart-line]").forEach(function (line) {
    var form = line.querySelector("[data-cart-qty]");
    var input = line.querySelector("[data-cart-qty-input]");
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var step = event.submitter ? Number(event.submitter.value) || 0 : 0;
      // One less stops at 1; only a typed 0 removes the line.
      changeQuantity(line, step ? Math.max(1, quantityOf(line) + step) : quantityOf(line));
    });
    input.addEventListener("change", function () {
      changeQuantity(line, quantityOf(line));
    });
    line.querySelector("[data-cart-remove]").addEventListener("submit", function (event) {
      event.preventDefault();
      removeLine(line);
    });
  });
  wireCoupon();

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
  var checkout = layout.querySelector("[data-cart-checkout]");
  var buttonGone = false;
  var footerShown = false;

  function showBar(wanted) {
    if (!bar) return;
    var shown = wanted && phone.matches && buttonGone && !footerShown && liveLines().length > 0;
    bar.hidden = !shown;
    bar.classList.toggle("is-shown", shown);
    root.classList.toggle("has-cart-bar", shown);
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
