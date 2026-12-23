/* The order pages (docs/DESIGN.md 8.10 and 8.11): the copy buttons, and the tracking
   progress line, which fills after the page settles. Without this script the copy buttons
   are hidden (checkout.css) and the line is simply filled (orders.css). */
(function () {
  "use strict";

  // For pages without the clipboard API (it needs https): select a copy and use the old way.
  function copyOldWay(text) {
    var box = document.createElement("textarea");
    box.value = text;
    box.setAttribute("readonly", "");
    box.style.position = "fixed";
    box.style.opacity = "0";
    document.body.appendChild(box);
    box.select();
    var ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (error) {
      ok = false;
    }
    box.remove();
    return ok;
  }

  function copy(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(
        function () { return true; },
        function () { return copyOldWay(text); }
      );
    }
    return Promise.resolve(copyOldWay(text));
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-copy]");
    var source = button && document.getElementById(button.dataset.copy);
    if (!source) return;
    copy(source.textContent.trim()).then(function (ok) {
      var label = button.querySelector("[data-copy-label]");
      window.clearTimeout(button.copyTimer);
      button.classList.toggle("is-copied", ok);
      label.textContent = ok ? "Copied" : "Not copied";
      button.focus({ preventScroll: true });
      button.copyTimer = window.setTimeout(function () {
        button.classList.remove("is-copied");
        label.textContent = "Copy";
      }, 1800);
    });
  });

  document.querySelectorAll("[data-progress]").forEach(function (line) {
    window.setTimeout(function () {
      line.classList.add("is-go");
    }, 350);
  });
})();
