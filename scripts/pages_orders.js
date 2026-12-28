/* GitHub Pages preview only: scripts/build_pages.py puts this in the checkout, payment and
   tracking pages. There is no server, so the answers it gave to a sample customer during the
   build (scripts/pages_orders.py) are used instead. Nothing typed here is sent or kept. */
(function () {
  "use strict";

  var data = JSON.parse(document.querySelector("[data-pages-orders]").textContent);
  var STEPS = ["contact", "address", "delivery", "billing", "review"];

  // The first field on screen that the browser finds wrong, or nothing.
  function firstWrong(form) {
    return Array.prototype.find.call(form.elements, function (field) {
      return field.willValidate && !field.closest("[hidden]") && !field.validity.valid;
    });
  }

  /* ---------- Checkout: static/js/checkout.js asks, the recorded answers reply ---------- */

  if (data.answers) {
    var done = 0; // how many steps, from the first
    window.fetch = function (url, options) {
      var answer;
      if (options && options.method === "POST") {
        var step = options.body.get("step");
        if (step === "review") {
          answer = options.body.get("agree") ? { redirect: data.pay } : data.answers.terms;
        } else {
          done = Math.max(done, STEPS.indexOf(step) + 1);
          answer = data.answers.next[done];
        }
      } else {
        var edit = new URL(url, document.baseURI).searchParams.get("edit");
        answer = data.answers.edit[done][edit] || data.answers.next[done];
      }
      return Promise.resolve({
        ok: true,
        json: function () {
          return Promise.resolve(answer);
        },
      });
    };
    // Before checkout.js sees it. The terms box has its own message from the site.
    document.addEventListener(
      "submit",
      function (event) {
        var form = event.target;
        if (!form.matches("[data-co-form]") || form.id === "co-form-review") return;
        var wrong = firstWrong(form);
        if (!wrong) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        wrong.reportValidity();
      },
      true
    );
  }

  /* ---------- Sample payment ---------- */

  if (data.placed) {
    document.addEventListener("submit", function (event) {
      if (!event.target.querySelector(".co-methods")) return;
      event.preventDefault();
      var paid = !event.submitter || event.submitter.value === "paid";
      var method = event.target.elements.method.value;
      window.location.assign(paid ? data.placed[method] : data.failed);
    });
  }

  /* ---------- Tracking ---------- */

  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form.matches("[data-track-form]")) return;
    event.preventDefault();
    var wrong = firstWrong(form);
    if (wrong) {
      wrong.reportValidity();
      return;
    }
    // As orders.sample.lookup: spaces and capitals don't matter.
    var number = form.elements.number.value.replace(/\s+/g, "").toUpperCase();
    var contact = form.elements.contact.value.trim().toLowerCase();
    var phone = contact.replace(/\D/g, "").replace(/^(91|0)(?=\d{10}$)/, "");
    var found = data.tracked.find(function (order) {
      var same = contact.indexOf("@") > -1 ? order.email === contact : order.phone === phone;
      return order.number === number && same;
    });
    window.location.assign((found ? found.url : data.notFound) + "#result");
  });
})();
