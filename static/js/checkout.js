/* Checkout (docs/DESIGN.md §8.9). Without this script every step is a normal form post and the
   page reloads at the next step. With it, a step is sent in the background (with the form's
   CSRF token) and the server answers with the steps, the summary and the phone's bar as HTML,
   which take the place of the old ones; focus moves to the error summary or to the open
   step's heading. "Edit" loads the steps the same way. The money always comes from the server.
   If anything goes wrong the form is sent normally, or the link is followed. */
(function () {
  "use strict";

  var root = document.querySelector("[data-co]");
  var steps = root && root.querySelector("[data-co-steps]");
  if (!steps || !window.fetch || !window.FormData) return;
  var announce = root.querySelector("[data-co-announce]");
  var bar = document.querySelector("[data-co-bar]");

  function apply(answer) {
    if (answer.redirect) {
      window.location.assign(answer.redirect);
      return;
    }
    steps.innerHTML = answer.steps;
    document.querySelectorAll("[data-co-summary]").forEach(function (box) {
      box.innerHTML = answer.summary;
    });
    var mini = root.querySelector("[data-co-mini]");
    if (mini) mini.innerHTML = answer.mini;
    if (bar) bar.innerHTML = answer.bar;
    setUpBilling();
    var errors = steps.querySelector("[data-form-errors]");
    var target = errors || steps.querySelector("#step-" + answer.open + "-title");
    if (target) {
      target.focus({ preventScroll: true });
      target.scrollIntoView({ block: "start", behavior: "smooth" });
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

  // Billing: the address form shows only while "Same as delivery address" is unticked.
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
