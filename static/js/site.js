/* Site-wide behaviour: the fixed header, the menu drawer and the search row. No libraries.
   The page's own header (data-header-fixed) shrinks to one row after scrolling down.
   A drawer link to a part of the current page closes the drawer before the page moves.
   Every header on a page has its own ids, so each button controls only the element named by
   its aria-controls. From 1100 px the top links open mega menu panels; up to 1099 px the
   drawer has the menu as an accordion. The account icon opens its menu at every width, and only
   one header menu is open at a time. See docs/DESIGN.md, "Header", "Mega menu", "Account
   menu" and "Drawer". */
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
      // The page behind does not scroll while the drawer is open.
      document.documentElement.classList.add("has-drawer");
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
      document.documentElement.classList.remove("has-drawer");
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

  /* ---------- Drawer accordion: one category open at a time ---------- */

  function setAccordion(button, open) {
    button.setAttribute("aria-expanded", open ? "true" : "false");
    var panel = document.getElementById(button.getAttribute("aria-controls"));
    if (panel) panel.hidden = !open;
  }

  function setUpAccordion(group) {
    var buttons = group.querySelectorAll("[data-accordion]");
    buttons.forEach(function (button) {
      button.addEventListener("click", function () {
        var open = button.getAttribute("aria-expanded") !== "true";
        buttons.forEach(function (other) {
          if (other !== button) setAccordion(other, false);
        });
        setAccordion(button, open);
      });
    });
  }

  /* ---------- Mega menu (1100 px and wider) ----------
     Hover a top link for 120 ms, or press its chevron button, and its panel opens under the
     header. It closes 250 ms after the pointer leaves the link and panel, so a diagonal move
     into the panel keeps it open. Moving to another top link switches panels at once. On a
     touch screen the first tap opens the panel and the second follows the link. Escape closes
     it and puts focus back on the chevron; so does a click on the shade, or focus leaving.
     Only one panel is open at a time, across every header on the page. */

  var wide = window.matchMedia("(min-width: 68.75em)");
  var desktop = window.matchMedia("(min-width: 56.3125em)");
  var OPEN_DELAY = 120;
  var CLOSE_DELAY = 250;
  var openMenu = null;
  var shade = null;
  var openTimer = 0;
  var closeTimer = 0;

  function getShade() {
    if (!shade) {
      shade = document.createElement("div");
      shade.className = "mega-shade";
      shade.hidden = true;
      shade.addEventListener("click", function () {
        closeMenu();
      });
      document.body.appendChild(shade);
    }
    return shade;
  }

  function cancelTimers() {
    window.clearTimeout(openTimer);
    window.clearTimeout(closeTimer);
  }

  function openPanel(menu) {
    cancelTimers();
    if (openMenu === menu) return;
    // Switching from another panel: no fade, the new one is simply there.
    var switching = openMenu !== null;
    if (openMenu) hidePanel(openMenu);
    menu.item.classList.add("is-open");
    menu.toggle.setAttribute("aria-expanded", "true");
    menu.panel.classList.toggle("is-opening", !switching);
    menu.panel.hidden = false;
    var cover = getShade();
    cover.classList.toggle("is-opening", !switching);
    cover.hidden = false;
    openMenu = menu;
    if (menu.opened) menu.opened();
  }

  function hidePanel(menu, leaving) {
    menu.item.classList.remove("is-open");
    menu.toggle.setAttribute("aria-expanded", "false");
    menu.panel.hidden = true;
    menu.panel.classList.remove("is-opening");
    if (menu.closed) menu.closed(leaving);
  }

  // leaving: the page is about to change, so the phone's history entry is left alone.
  function closeMenu(returnFocus, leaving) {
    cancelTimers();
    if (!openMenu) return;
    var menu = openMenu;
    openMenu = null;
    hidePanel(menu, leaving);
    if (shade) shade.hidden = true;
    if (returnFocus) menu.toggle.focus();
  }

  function setUpMegaItem(item) {
    var toggle = item.querySelector("[data-mega-toggle]");
    var link = item.querySelector(".site-nav__link");
    var panel = toggle && document.getElementById(toggle.getAttribute("aria-controls"));
    if (!toggle || !link || !panel) return;
    var menu = { item: item, toggle: toggle, panel: panel };
    var lastPointer = "mouse";

    item.addEventListener("pointerenter", function (event) {
      if (event.pointerType === "touch" || !wide.matches) return;
      window.clearTimeout(closeTimer);
      if (openMenu === menu) return;
      window.clearTimeout(openTimer);
      if (openMenu) {
        openPanel(menu);
      } else {
        openTimer = window.setTimeout(function () {
          openPanel(menu);
        }, OPEN_DELAY);
      }
    });

    item.addEventListener("pointerleave", function (event) {
      if (event.pointerType === "touch") return;
      window.clearTimeout(openTimer);
      if (openMenu !== menu) return;
      closeTimer = window.setTimeout(function () {
        if (openMenu === menu) closeMenu();
      }, CLOSE_DELAY);
    });

    // Touch: the first tap on the top link opens its panel, the second follows the link.
    link.addEventListener("pointerdown", function (event) {
      lastPointer = event.pointerType;
    });
    link.addEventListener("click", function (event) {
      if (lastPointer !== "touch" || !wide.matches || openMenu === menu) return;
      event.preventDefault();
      openPanel(menu);
    });

    toggle.addEventListener("click", function () {
      if (openMenu === menu) {
        closeMenu();
      } else {
        openPanel(menu);
      }
    });

    // Tabbing out of the link, chevron and panel closes the panel.
    item.addEventListener("focusout", function (event) {
      if (openMenu === menu && event.relatedTarget && !item.contains(event.relatedTarget)) {
        closeMenu();
      }
    });
  }

  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape" || !openMenu) return;
    var focusInside = openMenu.item.contains(document.activeElement);
    closeMenu(focusInside);
  });

  // A click anywhere outside the open item closes it.
  document.addEventListener("click", function (event) {
    if (!openMenu || openMenu.item.contains(event.target)) return;
    closeMenu(false, !event.defaultPrevented && !!event.target.closest("a[href]"));
  });

  // Below 1100 px the panels are not used: the drawer has the menu.
  wide.addEventListener("change", function () {
    if (!wide.matches) closeMenu();
  });

  /* ---------- Account menu (every width) ----------
     One of the header's menus: openPanel and closeMenu above open and close it, with the same
     shade, fade and timing as the mega menu, so opening either closes the other. From 901 px it
     also opens on hover (not touch); a click while it is open from hovering keeps it open.
     Enter, Space or Down opens it on the first item, Up on the last; the arrow keys, Home and
     End move; Escape closes it and puts focus back on the icon; Tab closes it and moves on.
     On phones opening it adds a history entry, so the Back button closes it. */

  var phoneMenuOpen = false; // the history entry is there and its menu is open

  function atMenuEntry() {
    return !!(window.history.state && window.history.state.qncAccountMenu);
  }

  function setUpAccountMenu(item) {
    var toggle = item.querySelector("[data-account-toggle]");
    var panel = item.querySelector("[data-account-panel]");
    if (!toggle || !panel) return;
    var links = Array.prototype.slice.call(panel.querySelectorAll("[role=menuitem]"));
    var fromHover = false;
    var menu = {
      item: item,
      toggle: toggle,
      panel: panel,
      opened: function () {
        if (desktop.matches) return;
        try {
          // Going back must not scroll the page: it may have been scrolled meanwhile.
          window.history.scrollRestoration = "manual";
          window.history.pushState({ qncAccountMenu: true }, "");
          window.history.scrollRestoration = "auto";
          phoneMenuOpen = true;
        } catch (error) {
          phoneMenuOpen = false;
        }
      },
      closed: function (leaving) {
        fromHover = false;
        // Not closed by Back: take the entry away again.
        if (phoneMenuOpen && !leaving) window.history.back();
        phoneMenuOpen = false;
      },
    };

    // The arrow keys move between the items, and Tab leaves the menu.
    links.forEach(function (link) {
      link.tabIndex = -1;
    });

    function openAt(index) {
      openPanel(menu);
      fromHover = false;
      links[(index + links.length) % links.length].focus();
    }

    item.addEventListener("pointerenter", function (event) {
      if (event.pointerType === "touch" || !desktop.matches) return;
      window.clearTimeout(closeTimer);
      if (openMenu === menu) return;
      window.clearTimeout(openTimer);
      var open = function () {
        openPanel(menu);
        fromHover = true;
      };
      if (openMenu) open();
      else openTimer = window.setTimeout(open, OPEN_DELAY);
    });

    item.addEventListener("pointerleave", function (event) {
      if (event.pointerType === "touch" || !desktop.matches) return;
      window.clearTimeout(openTimer);
      if (openMenu !== menu) return;
      closeTimer = window.setTimeout(function () {
        if (openMenu === menu) closeMenu(panel.contains(document.activeElement));
      }, CLOSE_DELAY);
    });

    toggle.addEventListener("click", function (event) {
      if (openMenu === menu && !fromHover) {
        closeMenu();
      } else if (event.detail === 0) {
        openAt(0); // Enter or Space
      } else {
        openPanel(menu);
        fromHover = false;
      }
    });

    item.addEventListener("keydown", function (event) {
      var at = links.indexOf(document.activeElement);
      if (event.key === "Tab") {
        // From the icon, Tab goes on to the cart and Shift+Tab to what is before it.
        if (at >= 0) toggle.focus();
        if (openMenu === menu) closeMenu();
        return;
      }
      if (event.key === "ArrowDown") openAt(at + 1);
      else if (event.key === "ArrowUp") openAt(at < 0 ? -1 : at - 1);
      else if (event.key === "Home" && at >= 0) openAt(0);
      else if (event.key === "End" && at >= 0) openAt(-1);
      else if (event.key === " " && at >= 0 && links[at].tagName === "A") links[at].click();
      else return;
      event.preventDefault();
    });

    item.addEventListener("focusout", function (event) {
      if (openMenu === menu && event.relatedTarget && !item.contains(event.relatedTarget)) {
        closeMenu();
      }
    });

    // "Sign in" and "Create an account" open the log in pop-up (account.js): close the menu
    // first. Every other item leaves the page.
    panel.addEventListener("click", function (event) {
      if (event.defaultPrevented && event.target.closest("a")) closeMenu();
    });
  }

  // The phone's Back button, and an entry left behind by a link: step over it.
  window.addEventListener("popstate", function () {
    if (phoneMenuOpen) {
      phoneMenuOpen = false;
      closeMenu(true);
    }
    if (atMenuEntry()) window.history.back();
    else if (window.history.scrollRestoration === "manual") {
      window.history.scrollRestoration = "auto";
    }
  });
  window.addEventListener("pagehide", function () {
    closeMenu(false, true);
  });
  window.addEventListener("pageshow", function () {
    if (atMenuEntry() && !phoneMenuOpen) window.history.back();
  });

  /* ---------- Search row (phones, and the one-row header on desktop) ---------- */

  function setSearchOpen(form, button, open) {
    form.classList.toggle("is-open", open);
    button.setAttribute("aria-expanded", open ? "true" : "false");
  }

  function setUpSearch(button) {
    var form = document.getElementById(button.getAttribute("aria-controls"));
    if (!form) return;
    var input = form.querySelector("input");

    button.addEventListener("click", function () {
      var open = !form.classList.contains("is-open");
      setSearchOpen(form, button, open);
      if (open && input) input.focus();
    });

    form.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && form.classList.contains("is-open")) {
        setSearchOpen(form, button, false);
        button.focus();
      }
    });
  }

  /* ---------- Fixed header: full size near the top, one 64 px row further down ---------- */

  desktop.addEventListener("change", function () {
    closeMenu();
  });

  function setUpFixedHeader(header) {
    var form = header.querySelector(".site-search");
    var searchButton = header.querySelector("[data-search-toggle]");
    var small = false;
    var waiting = false;

    function update() {
      waiting = false;
      var y = window.scrollY;
      // Two different points, so the header never flickers between sizes.
      var next = small ? y > 50 : y > 150;
      if (next === small) return;
      small = next;
      var searching = form && form.contains(document.activeElement);
      header.classList.toggle("is-small", small);
      if (!form || !searchButton || !desktop.matches) return;
      if (small && searching) {
        // Someone is typing in the search box: keep it on screen, as the row under the bar.
        setSearchOpen(form, searchButton, true);
      } else if (!small) {
        // Full size shows the box in its own place, so the row is closed.
        setSearchOpen(form, searchButton, false);
      }
    }

    function onScroll() {
      if (waiting) return;
      waiting = true;
      window.requestAnimationFrame(update);
    }

    setUpHeaderSpace(header, form);
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  /* The space before the fixed header (.site-header-space) is always as high as the full
     header, measured, so the page starts right under it at every width, whatever the menu
     row and fonts make of it. --header-space in tokens.css is the fallback until the first
     measurement (and without ResizeObserver). Measured when the header changes size
     (ResizeObserver: width changes, fonts, growing back from the one-row size) and again
     once the web fonts are ready. Never while it is the one-row size or the phone search
     row is open: the space keeps the full height, so the page does not move. A width change
     while it is small drops the old figure until it grows back. */
  function setUpHeaderSpace(header, form) {
    var root = document.documentElement;
    var lastWidth = 0;

    function measure() {
      var box = header.getBoundingClientRect();
      var widthChanged = Math.abs(box.width - lastWidth) > 0.5;
      lastWidth = box.width;
      if (header.classList.contains("is-small") || (form && form.classList.contains("is-open"))) {
        if (widthChanged) root.style.removeProperty("--header-space");
        return;
      }
      if (box.height > 0) root.style.setProperty("--header-space", box.height + "px");
    }

    measure();
    if ("ResizeObserver" in window) new window.ResizeObserver(measure).observe(header);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(measure);
  }

  /* ---------- Cart count ----------
     Every page's header shows the count from the server's session cart (cart.session_cart),
     rendered with the page. After a change the product page (product.js) and the cart page
     (cart.js) call window.QNCCart.set(n), so every header on the page shows the new count
     without a reload. Nothing is kept in the browser. */

  function showCartCount(count) {
    var items = count + " item" + (count === 1 ? "" : "s");
    document.querySelectorAll(".site-header__cart").forEach(function (link) {
      var badge = link.querySelector(".count-badge");
      if (count < 1) {
        if (badge) badge.remove();
      } else {
        if (!badge) {
          badge = document.createElement("span");
          badge.className = "count-badge";
          link.insertBefore(badge, link.querySelector(".visually-hidden"));
        }
        badge.textContent = String(count);
      }
      var hidden = link.querySelectorAll(".visually-hidden");
      if (hidden.length) hidden[hidden.length - 1].textContent = ", " + items;
    });
    document.querySelectorAll("[data-cart-text]").forEach(function (text) {
      text.textContent = "Cart (" + items + ")";
    });
  }

  window.QNCCart = { set: showCartCount };

  // The page behind a full-screen layer (the product viewer, the log in pop-up) never
  // scrolls: position: fixed on <body>, which iPhone Safari needs, then back at exactly the
  // same place. html.has-scroll-lock in base.css.
  var savedScroll = 0;
  var lockCount = 0;
  window.QNCScrollLock = {
    lock: function () {
      lockCount += 1;
      if (lockCount > 1) return;
      savedScroll = window.scrollY || window.pageYOffset || 0;
      document.body.style.top = -savedScroll + "px";
      document.documentElement.classList.add("has-scroll-lock");
    },
    unlock: function () {
      if (lockCount === 0) return;
      lockCount -= 1;
      if (lockCount > 0) return;
      var root = document.documentElement;
      root.classList.remove("has-scroll-lock");
      document.body.style.top = "";
      var smooth = root.style.scrollBehavior;
      root.style.scrollBehavior = "auto";
      window.scrollTo(0, savedScroll);
      root.style.scrollBehavior = smooth;
    },
  };

  document.querySelectorAll("[data-drawer-open]").forEach(setUpDrawer);
  document.querySelectorAll("[data-accordion-group]").forEach(setUpAccordion);
  document.querySelectorAll("[data-mega]").forEach(setUpMegaItem);
  document.querySelectorAll("[data-account-menu]").forEach(setUpAccountMenu);
  document.querySelectorAll("[data-search-toggle]").forEach(setUpSearch);
  document.querySelectorAll("[data-header-fixed]").forEach(setUpFixedHeader);
})();
