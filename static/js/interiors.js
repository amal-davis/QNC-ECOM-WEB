/* The Home interior pages (docs/DESIGN.md section 8.12) the Contact page (section 8.13) and the About page (section 8.16). Everything works without it.
   - Motion: the shared picture door (motion.js) on the room pictures, photos and showroom;
     panels rise; the 3D room fills in stage by stage, then its estimate (interiors.css).
   - Photos: the lines under the row follow the swipe. product.js opens the picture viewer.
   - Form: tapping the chosen room again clears it, a character count, and each error beside
     its field before anything is sent, with focus on the first. The server checks it all again.
   - The phone's bar, after the banner and not while the form is on screen.
   - Video: the player loads only when "Play video" is pressed (PRD CON-03). */
(function () {
  "use strict";

  var root = document.documentElement;
  var motion = window.QNCMotion;
  var observes = "IntersectionObserver" in window;

  function each(selector, handler, within) {
    Array.prototype.forEach.call((within || document).querySelectorAll(selector), handler);
  }

  if (motion && motion.ok) {
    try {
      motion.mark(".in-spread__media, .in-gallery > li, .in-more__room", "motion-door", 0.1, 3);
      each(
        ".in-spread--flip .in-spread__media, .in-gallery > li:nth-child(even), " +
          ".in-more__grid > li:nth-child(even) .in-more__room",
        function (item) {
          item.classList.add("motion-door--right");
        }
      );
      motion.mark(".section-heading", "", 0, 1); // draws the line under its link (home.css)
      motion.mark(".in-spread", "in-reveal", 0, 1);
      motion.mark(".in-enquiry__side, .in-enquiry__card", "in-rise", 0.12, 2);
      motion.mark("[data-rise]", "in-rise", 0.12, 2);
      motion.mark(".category-panels .tile, .about-interior", "motion-door", 0.1, 3);
      motion.mark("[data-stage]", "in-stage--fill", 0, 1);
      motion.mark(".showroom__media", "motion-door", 0, 1);
      motion.mark(".showroom", "", 0, 1);
      motion.start();
    } catch (error) {
      motion.fail(error);
    }
  }

  /* ---------- Photos ---------- */

  var row = document.querySelector("[data-photo-row]");
  if (row) {
    var photos = row.children;
    var lines = document.querySelectorAll("[data-photo-lines] i");
    row.addEventListener(
      "scroll",
      function () {
        if (photos.length < 2) return;
        var step = photos[1].offsetLeft - photos[0].offsetLeft;
        if (!step) return;
        var end = row.scrollLeft + row.clientWidth >= row.scrollWidth - 2;
        var index = end ? photos.length - 1 : Math.round(row.scrollLeft / step);
        Array.prototype.forEach.call(lines, function (line, i) {
          line.classList.toggle("is-on", i === index);
        });
      },
      { passive: true }
    );
    // The viewer (product.js) gives focus back to the picture last seen: show it in the row.
    var viewer = document.querySelector("[data-viewer]");
    if (viewer) {
      viewer.addEventListener("close", function () {
        var photo = document.activeElement && document.activeElement.closest(".in-gallery > li");
        if (photo && row.scrollWidth > row.clientWidth) {
          row.scrollLeft = photo.offsetLeft - photos[0].offsetLeft;
        }
      });
    }
  }

  /* ---------- Enquiry form ---------- */

  var form = document.querySelector("[data-enquiry-form]");
  if (form) {
    // The room is optional: tapping the chosen one again (or Space) clears it.
    each(
      ".in-tile",
      function (tile) {
        var input = tile.querySelector("input");
        var wasChosen = false;
        tile.addEventListener("pointerdown", function () {
          wasChosen = input.checked;
        });
        tile.addEventListener("pointercancel", function () {
          wasChosen = false;
        });
        input.addEventListener("keydown", function (event) {
          if (event.key !== " " || !input.checked) return;
          event.preventDefault();
          wasChosen = true;
          input.checked = false;
        });
        input.addEventListener("click", function () {
          if (wasChosen) input.checked = false;
          wasChosen = false;
        });
        input.addEventListener("keyup", function (event) {
          if (event.key !== " ") return;
          if (wasChosen) event.preventDefault();
          wasChosen = false;
        });
      },
      form
    );

    var message = form.elements.message;
    var count = form.querySelector("[data-count]");
    var showCount = function () {
      count.textContent =
        message.value.length.toLocaleString("en-IN") +
        " / " +
        message.maxLength.toLocaleString("en-IN");
    };
    count.hidden = false;
    showCount();
    message.addEventListener("input", showCount);

    // The same rules as content/forms.py; the wording comes from there too (data-required and
    // data-invalid).
    var phoneDigits = function (value) {
      var digits = value.replace(/\D/g, "");
      if (digits.length === 12 && digits.indexOf("91") === 0) return digits.slice(2);
      if (digits.length === 11 && digits.charAt(0) === "0") return digits.slice(1);
      return digits;
    };
    var valid = {
      phone: function (value) {
        return /^[6-9]\d{9}$/.test(phoneDigits(value));
      },
      email: function (value) {
        return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
      },
    };
    var problem = function (box, input) {
      var value = input.type === "checkbox" ? (input.checked ? "on" : "") : input.value.trim();
      if (!value) return box.getAttribute("data-required") || "";
      var check = valid[input.name];
      return check && !check(value) ? box.getAttribute("data-invalid") : "";
    };
    var show = function (box, input, text) {
      var line = box.querySelector(".in-error");
      box.classList.toggle("is-invalid", Boolean(text));
      line.textContent = text;
      var help = input.type === "checkbox" ? input.id + "_helptext" : "";
      var described = [help, text ? line.id : ""].filter(Boolean).join(" ");
      if (described) input.setAttribute("aria-describedby", described);
      else input.removeAttribute("aria-describedby");
      if (text) input.setAttribute("aria-invalid", "true");
      else input.removeAttribute("aria-invalid");
    };
    var fields = Array.prototype.map.call(form.querySelectorAll("[data-field]"), function (box) {
      return { box: box, input: form.elements[box.getAttribute("data-field")] };
    });
    fields.forEach(function (field) {
      // Once a field has shown an error, it clears as soon as it is right.
      var event = field.input.type === "checkbox" ? "change" : "input";
      field.input.addEventListener(event, function () {
        if (field.box.classList.contains("is-invalid")) {
          show(field.box, field.input, problem(field.box, field.input));
        }
      });
    });
    form.addEventListener("submit", function (event) {
      var first = null;
      fields.forEach(function (field) {
        var text = problem(field.box, field.input);
        show(field.box, field.input, text);
        if (text && !first) first = field.input;
      });
      if (!first) return;
      event.preventDefault();
      first.focus();
    });

    // Sent back by the server: go to the first field that needs a change.
    var wrong = form.querySelector("[aria-invalid='true']");
    if (wrong) wrong.focus();
  }

  var sent = document.querySelector("[data-sent]");
  if (sent) sent.focus();

  /* ---------- The phone's bar ---------- */

  var bar = document.querySelector("[data-enquiry-bar]");
  var hero = document.querySelector("[data-hero]");
  if (bar && form && hero && observes) {
    var pastHero = false;
    var atForm = false;
    var setBar = function () {
      var shown = pastHero && !atForm;
      bar.classList.toggle("is-shown", shown);
      // Out of sight, it can't be focused either.
      bar.inert = !shown;
      root.classList.toggle("in-bar-shown", shown);
    };
    bar.hidden = false;
    root.classList.add("has-in-bar");
    setBar();
    new IntersectionObserver(function (entries) {
      pastHero = !entries[entries.length - 1].isIntersecting;
      setBar();
    }).observe(hero);
    new IntersectionObserver(
      function (entries) {
        atForm = entries[entries.length - 1].isIntersecting;
        setBar();
      },
      { rootMargin: "0px 0px -30% 0px" }
    ).observe(document.getElementById("enquiry"));
  }

  /* ---------- Video ---------- */

  each("[data-video]", function (box) {
    var link = box.querySelector("a");
    if (!link) return;
    link.addEventListener("click", function (event) {
      event.preventDefault();
      var player = document.createElement("iframe");
      player.src = box.getAttribute("data-video");
      player.title = box.getAttribute("data-video-title");
      player.allow = "autoplay; fullscreen; picture-in-picture";
      player.allowFullscreen = true;
      box.textContent = "";
      box.appendChild(player);
      player.focus();
    });
  });
})();
