/* Checkout (docs/DESIGN.md 8.9). Without this script every step is a normal form post and the
   page reloads at the next step. With it, a step is sent in the background (with the form's
   CSRF token) and the server answers with the step line, the cards, the summary and the
   phone's bar as HTML. The cards on the page are kept and brought up to date one by one.
   Which step is open, and every amount, always come from the server. If anything goes wrong
   the form is sent normally, or the link is followed. */
(function () {
  "use strict";

  var root = document.querySelector("[data-co]");
  if (!root) return;
  var side = root.querySelector(".co-side");
  var mini = root.querySelector("[data-co-mini]");

  // The phone's summary button. The summary itself is shown and hidden by checkout.css.
  function labelMini() {
    var open = side.classList.contains("is-shown");
    mini.setAttribute("aria-expanded", String(open));
    mini.querySelector("[data-co-mini-label]").textContent = open ? "Hide summary" : "Order summary";
  }
  if (mini && side) {
    mini.addEventListener("click", function () {
      side.classList.toggle("is-shown");
      labelMini();
    });
  }

  var steps = root.querySelector("[data-co-steps]");
  if (!steps || !window.fetch || !window.FormData) return;
  var announce = root.querySelector("[data-co-announce]");
  var bar = document.querySelector("[data-co-bar]");
  var line = document.querySelector("[data-co-line]");

  function parse(html) {
    var box = document.createElement("template");
    box.innerHTML = html;
    return box.content;
  }

  function matchState(old, fresh) {
    old.className = fresh.className;
    if (fresh.hasAttribute("aria-current")) old.setAttribute("aria-current", "step");
    else old.removeAttribute("aria-current");
  }

  // The step line: the same elements with new states.
  function updateLine(html) {
    var fresh = parse(html);
    var oldItems = line.querySelectorAll(".co-line__step");
    fresh.querySelectorAll(".co-line__step").forEach(function (item, index) {
      matchState(oldItems[index], item);
      oldItems[index].querySelector(".co-line__name").innerHTML = item.querySelector(".co-line__name").innerHTML;
    });
    line.querySelector(".co-line").setAttribute("style", fresh.querySelector(".co-line").getAttribute("style"));
    line.querySelector(".co-line-now").innerHTML = fresh.querySelector(".co-line-now").innerHTML;
  }

  // One card. A closed card has no form.
  function updateCard(old, fresh) {
    var inner = old.querySelector(".co-step__inner");
    [".co-step__number", ".co-step__text", ".co-step__action"].forEach(function (part) {
      old.querySelector(part).innerHTML = fresh.querySelector(part).innerHTML;
    });
    inner.innerHTML = fresh.classList.contains("is-open")
      ? fresh.querySelector(".co-step__inner").innerHTML
      : "";
    matchState(old, fresh);
  }

  function apply(answer) {
    if (answer.redirect) {
      window.location.assign(answer.redirect);
      return;
    }
    parse(answer.steps).querySelectorAll(".co-step").forEach(function (fresh) {
      updateCard(document.getElementById(fresh.id), fresh);
    });
    if (line) updateLine(answer.line);
    document.querySelectorAll("[data-co-summary]").forEach(function (box) {
      box.innerHTML = answer.summary;
    });
    if (mini) {
      mini.innerHTML = answer.mini;
      labelMini();
    }
    if (bar) bar.innerHTML = answer.bar;
    setUpBilling();
    var errors = steps.querySelector(".co-step.is-open [data-form-errors]");
    var target = errors || steps.querySelector("#step-" + answer.open + "-title");
    if (target) {
      target.focus({ preventScroll: true });
      (errors || document.getElementById("step-" + answer.open)).scrollIntoView({ block: "start" });
    }
    if (announce && !errors && target) announce.textContent = target.textContent;
  }

  function read(response) {
    if (!response.ok) throw new Error("status " + response.status);
    return response.json();
  }

  // Sent from the step's own button or the phone bar's (form attribute): both fire submit.
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form.matches || !form.matches("[data-co-form]")) return;
    event.preventDefault();
    if (form.classList.contains("is-busy")) return;
    form.classList.add("is-busy");
    form.setAttribute("aria-busy", "true");
    fetch(form.action, {
      method: "POST",
      body: new FormData(form),
      headers: { Accept: "application/json" },
      credentials: "same-origin",
    })
      .then(read)
      .then(apply)
      .catch(function () {
        form.submit();
      });
  });

  // "Edit" on a done step, and "Change the delivery address".
  root.addEventListener("click", function (event) {
    var link = event.target.closest("[data-co-edit]");
    if (!link) return;
    event.preventDefault();
    fetch(link.href, { headers: { Accept: "application/json" }, credentials: "same-origin" })
      .then(read)
      .then(apply)
      .catch(function () {
        window.location.assign(link.href);
      });
  });

  // Billing: the address form shows only while "the same as the delivery address" is unticked.
  function setUpBilling() {
    var box = steps.querySelector('input[name="same_as_delivery"]');
    var fields = steps.querySelector("[data-co-billing-address]");
    if (!box || !fields) return;
    var update = function () {
      fields.hidden = box.checked;
    };
    box.addEventListener("change", update);
    update();
  }

  setUpBilling();
})();
