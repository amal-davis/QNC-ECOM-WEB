/* Checkout (docs/DESIGN.md 8.9). Without this script every step is a normal form post and the
   page reloads at the next step. With it, a step is sent in the background (with the form's
   CSRF token) and the server answers with the step line, the cards, the summary and the
   phone's bar as HTML. The cards on the page are kept and brought up to date one by one, so
   the old one closes while the new one opens (checkout.css). Which step is open, and every
   amount, always come from the server. If anything goes wrong the form is sent normally, or
   the link is followed. */
(function () {
  "use strict";

  var root = document.querySelector("[data-co]");
  if (!root) return;
  var CLOSING = 600; // ms: a little more than the card's 0.55 s
  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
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
  var scrollTimer = 0;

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

  // The step line: the same elements with new states, so the amber line grows.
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

  // One card. The form of a card that closes stays until it has closed, without its ids (the
  // next form may use the same ones) and out of the keyboard's way.
  function updateCard(old, fresh) {
    var inner = old.querySelector(".co-step__inner");
    var wasOpen = old.classList.contains("is-open");
    var opens = fresh.classList.contains("is-open");
    [".co-step__number", ".co-step__text", ".co-step__action"].forEach(function (part) {
      old.querySelector(part).innerHTML = fresh.querySelector(part).innerHTML;
    });
    if (opens) {
      window.clearTimeout(old.closeTimer);
      inner.innerHTML = fresh.querySelector(".co-step__inner").innerHTML;
      inner.inert = false;
    } else if (wasOpen) {
      inner.inert = true;
      inner.querySelectorAll("[id]").forEach(function (element) {
        element.removeAttribute("id");
      });
      old.closeTimer = window.setTimeout(function () {
        inner.innerHTML = "";
        inner.inert = false;
      }, reduced.matches ? 0 : CLOSING);
    }
    matchState(old, fresh);
    return wasOpen && !opens;
  }

  function apply(answer) {
    if (answer.redirect) {
      window.location.assign(answer.redirect);
      return;
    }
    var closing = false;
    parse(answer.steps).querySelectorAll(".co-step").forEach(function (fresh) {
      if (updateCard(document.getElementById(fresh.id), fresh)) closing = true;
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
      // The page moves only once the card above has closed, or the place would be wrong.
      window.clearTimeout(scrollTimer);
      scrollTimer = window.setTimeout(function () {
        (errors || document.getElementById("step-" + answer.open)).scrollIntoView({
          block: "start",
          behavior: reduced.matches ? "auto" : "smooth",
        });
      }, closing && !reduced.matches ? CLOSING : 0);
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
