/* Log in, register and password reset (templates/accounts/, docs/DESIGN.md §8.8). No libraries.
   - The eye button in password boxes: "Show password" / "Hide password", aria-pressed, the
     box's type switching between password and text. Hidden again when the form is sent.
   - On a full account page, the error summary takes focus on load.
   - The log in pop-up (templates/accounts/_dialog.html), on pages for logged-out visitors: the
     header's account menu and the drawer's "Sign in" tile ([data-auth-open]) open a <dialog> and load
     the form part into it from the server (X-Auth-Dialog: 1), with next set to this page's
     path and query. Forms are sent in the background (with their CSRF token); the server
     answers the form again (errors, or "Check your email") or {"ok": true, "redirect"}, and
     then this page reloads, logged in. Links marked data-auth-swap ("Create one", "Forgot
     password?", "Log in") swap the pop-up's content, and focus moves to the new heading.
     Esc, the close button and a click on the backdrop close it; focus goes back to what
     opened it. The page behind does not scroll (window.QNCScrollLock in site.js).
     If the form part cannot be loaded (no server, as on the GitHub Pages preview), the link
     is followed to the full page instead. Without JavaScript the links go there too. */
(function () {
  "use strict";

  function setUpPasswords(scope) {
    scope.querySelectorAll("[data-password-toggle]").forEach(function (toggle) {
      var input = document.getElementById(toggle.getAttribute("aria-controls"));
      if (!input) return;
      toggle.addEventListener("click", function () {
        var show = input.type === "password";
        input.type = show ? "text" : "password";
        toggle.setAttribute("aria-pressed", show ? "true" : "false");
        toggle.setAttribute("aria-label", show ? "Hide password" : "Show password");
      });
      // Never leave the password readable in the form that is sent.
      if (input.form) {
        input.form.addEventListener("submit", function () {
          input.type = "password";
          toggle.setAttribute("aria-pressed", "false");
          toggle.setAttribute("aria-label", "Show password");
        });
      }
    });
  }

  setUpPasswords(document);

  // A full account page: start at the error summary.
  var pageErrors = document.querySelector("main > .account-page [data-form-errors]");
  if (pageErrors) pageErrors.focus();

  // ---------- The pop-up ----------

  var dialog = document.querySelector("[data-auth-dialog]");
  if (!dialog || typeof dialog.showModal !== "function" || !window.fetch || !window.FormData) {
    return;
  }
  var body = dialog.querySelector("[data-auth-body]");
  var EMPTY = body.innerHTML; // a hidden "Log in" heading, so the dialog always has its label
  var HEADERS = { "X-Auth-Dialog": "1" };
  var opener = null;
  var busy = false;

  function here() {
    return window.location.pathname + window.location.search;
  }

  // The link's address, with next set to this page unless the link already has one.
  function withNext(href) {
    var url = new URL(href, window.location.href);
    if (!url.searchParams.has("next")) url.searchParams.set("next", here());
    return url.pathname + url.search;
  }

  // Only the server's form part (marked X-Auth-Part) goes into the pop-up.
  function readPart(response) {
    if (response.headers.get("X-Auth-Part") !== "1") throw new Error("not a form part");
    return response.text();
  }

  function focusIn(what) {
    var target = null;
    if (what === "errors") target = body.querySelector("[data-form-errors]");
    if (what === "field") target = body.querySelector("input:not([type=hidden])");
    if (!target) target = body.querySelector("#auth-title");
    if (target) target.focus();
  }

  function show(html, what) {
    body.innerHTML = html;
    setUpPasswords(body);
    wire();
    if (!dialog.open) {
      dialog.showModal();
      window.QNCScrollLock.lock();
    }
    focusIn(body.querySelector("[data-form-errors]") ? "errors" : what);
  }

  function load(href, what) {
    return window
      .fetch(withNext(href), { headers: HEADERS, credentials: "same-origin" })
      .then(readPart)
      .then(function (html) {
        show(html, what);
      });
  }

  function send(form) {
    if (busy) return;
    busy = true;
    form.setAttribute("aria-busy", "true");
    window
      .fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: HEADERS,
        credentials: "same-origin",
      })
      .then(function (response) {
        var type = response.headers.get("Content-Type") || "";
        if (type.indexOf("application/json") === 0) {
          return response.json().then(function (answer) {
            if (!answer.ok) throw new Error("refused");
            // Logged in: this page again (next is this page), now with the header logged in.
            if (answer.redirect === here()) window.location.reload();
            else window.location.assign(answer.redirect);
          });
        }
        return readPart(response).then(function (html) {
          busy = false;
          show(html, "heading");
        });
      })
      .catch(function () {
        // Something unexpected (such as a lost connection): send the form the usual way.
        busy = false;
        form.submit();
      });
  }

  function wire() {
    body.querySelectorAll("[data-auth-form]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        event.preventDefault();
        send(form);
      });
    });
    body.querySelectorAll("[data-auth-swap]").forEach(function (link) {
      link.addEventListener("click", function (event) {
        event.preventDefault();
        load(link.href, "heading").catch(function () {
          window.location.assign(link.href);
        });
      });
    });
  }

  document.querySelectorAll("[data-auth-open]").forEach(function (link) {
    link.addEventListener("click", function (event) {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.button > 0) return;
      event.preventDefault();
      // From the phone menu: close it first; focus later returns to its menu button.
      var drawer = link.closest("dialog");
      opener = link;
      // From the header's account menu, which site.js closes: focus later returns to its icon.
      var accountMenu = link.closest("[data-account-menu]");
      if (accountMenu) opener = accountMenu.querySelector("[data-account-toggle]");
      if (drawer && drawer !== dialog) {
        var menuButton = document.querySelector('[aria-controls="' + drawer.id + '"]');
        if (menuButton) opener = menuButton;
        if (drawer.open) drawer.close();
      }
      load(link.href, "field").catch(function () {
        window.location.assign(link.href);
      });
    });
  });

  dialog.querySelector("[data-auth-close]").addEventListener("click", function () {
    dialog.close();
  });
  // A click on the backdrop (the dialog element itself, outside the panel) closes it.
  dialog.addEventListener("click", function (event) {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener("close", function () {
    window.QNCScrollLock.unlock();
    body.innerHTML = EMPTY;
    busy = false;
    if (opener && document.contains(opener)) opener.focus();
    opener = null;
  });
})();
