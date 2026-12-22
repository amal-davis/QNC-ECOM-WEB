/* Account pages (templates/accounts/, docs/DESIGN.md §8.8):
   - Show / Hide on password boxes (aria-pressed; the box's type switches between password
     and text). Without JavaScript the button is hidden and the password stays hidden.
   - The error summary takes focus on load, so keyboard and screen reader users start there. */
(function () {
  "use strict";

  document.querySelectorAll("[data-password]").forEach(function (box) {
    var input = box.querySelector("input");
    var toggle = box.querySelector("[data-password-toggle]");
    var word = box.querySelector("[data-password-word]");
    if (!input || !toggle) return;
    toggle.addEventListener("click", function () {
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      toggle.setAttribute("aria-pressed", show ? "true" : "false");
      word.textContent = show ? "Hide" : "Show";
    });
    // Never leave the password readable in the form that is sent.
    if (input.form) {
      input.form.addEventListener("submit", function () {
        input.type = "password";
      });
    }
  });

  // Only on an account page itself (not the /ui/ preview, where the panels sit in frames).
  var errors = document.querySelector("main > .account-page [data-form-errors]");
  if (errors) errors.focus();
})();
