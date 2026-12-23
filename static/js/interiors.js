/* The Home interior pages (docs/DESIGN.md section 8.12). Everything works without it.
   - Motion: the shared picture door on the room cards, photos and showroom (motion.js).
   - Photos: while the row scrolls sideways, it can be focused and scrolled with the arrow keys.
   - Video: the YouTube or Vimeo player loads only when "Play video" is pressed (PRD CON-03).
     Without JavaScript the link opens the video's own page. */
(function () {
  "use strict";

  var motion = window.QNCMotion;
  if (motion && motion.ok) {
    try {
      motion.mark(".in-card:not(.in-card--plain)", "motion-door", 0.12, 2);
      motion.mark(".in-photo", "motion-door", 0.12, 2);
      document
        .querySelectorAll(".in-cards > li:nth-child(even) .in-card, .in-photo:nth-child(even)")
        .forEach(function (item) {
          item.classList.add("motion-door--right");
        });
      motion.mark(".showroom__media", "motion-door", 0, 1);
      motion.mark(".showroom", "", 0, 1);
      motion.start();
    } catch (error) {
      motion.fail(error);
    }
  }

  document.querySelectorAll("[data-photo-row]").forEach(function (row) {
    function update() {
      if (row.scrollWidth > row.clientWidth + 1) row.tabIndex = 0;
      else row.removeAttribute("tabindex");
    }
    update();
    window.addEventListener("resize", update);
  });

  document.querySelectorAll("[data-video]").forEach(function (box) {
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
