/* Site-wide behaviour: the menu drawer and the phone search row. No libraries.
   A drawer link to a part of the current page closes the drawer before the page moves.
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

    // A link to a part of this page (such as /#design-3d on the home page): close the drawer
    // first, then go there. Links to other pages simply load the other page.
    var pendingHash = null;
    dialog.querySelectorAll("a[href*='#']").forEach(function (link) {
      link.addEventListener("click", function (event) {
        if (link.pathname !== window.location.pathname || !link.hash) return;
        event.preventDefault();
        pendingHash = link.hash;
        closeDrawer(dialog);
      });
    });

    // However it closed, focus goes back to the button that opened it, unless the drawer
    // closed to go to a part of the page: then the page moves there, and so does focus.
    dialog.addEventListener("close", function () {
      button.setAttribute("aria-expanded", "false");
      if (pendingHash) {
        var hash = pendingHash;
        pendingHash = null;
        var target = document.getElementById(decodeURIComponent(hash.slice(1)));
        if (window.location.hash === hash && target) {
          target.scrollIntoView();
        } else {
          window.location.hash = hash;
        }
        if (target) {
          if (!target.hasAttribute("tabindex")) target.setAttribute("tabindex", "-1");
          target.focus({ preventScroll: true });
        }
        return;
      }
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
