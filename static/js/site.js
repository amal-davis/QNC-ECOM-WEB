/* Site-wide behaviour: the menu drawer and the phone search row. No libraries.
   Every header on a page has its own ids, so each button controls only the element named by
   its aria-controls. See docs/DESIGN.md, "Header". */
(function () {
  "use strict";

  var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  /* ---------- Drawer: a modal <dialog> ---------- */

  function closeDrawer(dialog) {
    if (!dialog.open || dialog.classList.contains("is-closing")) return;
    if (reducedMotion.matches) {
      dialog.close();
      return;
    }
    dialog.classList.add("is-closing");
    var done = function () {
      dialog.removeEventListener("animationend", done);
      dialog.classList.remove("is-closing");
      dialog.close();
    };
    dialog.addEventListener("animationend", done);
  }

  function setUpDrawer(button) {
    var dialog = document.getElementById(button.getAttribute("aria-controls"));
    if (!dialog || typeof dialog.showModal !== "function") return;

    button.addEventListener("click", function () {
      dialog.showModal();
      button.setAttribute("aria-expanded", "true");
    });

    // Escape: animate the close instead of the browser's instant one.
    dialog.addEventListener("cancel", function (event) {
      event.preventDefault();
      closeDrawer(dialog);
    });

    // A click on the dimmed backdrop lands on the dialog itself.
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) closeDrawer(dialog);
    });

    dialog.querySelectorAll("[data-drawer-close]").forEach(function (closeButton) {
      closeButton.addEventListener("click", function () {
        closeDrawer(dialog);
      });
    });

    // However it closed, focus goes back to the button that opened it.
    dialog.addEventListener("close", function () {
      button.setAttribute("aria-expanded", "false");
      button.focus();
    });
  }

  /* ---------- Search row on phones ---------- */

  function setUpSearch(button) {
    var form = document.getElementById(button.getAttribute("aria-controls"));
    if (!form) return;
    var input = form.querySelector("input");

    function setOpen(open) {
      form.classList.toggle("is-open", open);
      button.setAttribute("aria-expanded", open ? "true" : "false");
    }

    button.addEventListener("click", function () {
      var open = !form.classList.contains("is-open");
      setOpen(open);
      if (open && input) input.focus();
    });

    form.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && form.classList.contains("is-open")) {
        setOpen(false);
        button.focus();
      }
    });
  }

  document.querySelectorAll("[data-drawer-open]").forEach(setUpDrawer);
  document.querySelectorAll("[data-search-toggle]").forEach(setUpSearch);
})();
