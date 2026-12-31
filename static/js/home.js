/* Home page motion (docs/DESIGN.md section 8.2). Loaded only by
   templates/core/home.html, after static/js/motion.js, which does the watching
   (window.QNCMotion).

   It does nothing when the visitor has asked for reduced motion or the browser has no
   IntersectionObserver. Otherwise it marks what fades in and which pictures zoom slowly;
   home-night.css hides and moves only what is marked, and only while .motion is on <html>. If
   anything here fails, .motion is removed again, so every part of the page shows. The 3D scene
   has its own script, plan-scene.js, after this one.

   Each fade plays once. The opening's words and pictures are never hidden. */
(function () {
  "use strict";

  var motion = window.QNCMotion;
  if (!motion || !motion.ok) return;

  try {
    motion.mark(".paths__media, .night-tile__media, .band__media", "night-zoom", 0, 1);
    motion.mark(".night-heading, .night-offer, .night-main-action", "night-fade", 0, 1);
    motion.mark(".night-tiles--4 > li", "night-fade", 0.12, 4);
    motion.mark(".night-tiles--5 > li", "night-fade", 0.1, 5);
    motion.mark(".night .card-grid > li", "night-fade", 0.1, 4);
    motion.mark(".plan3d__text", "plan3d-fade", 0, 1);
    motion.mark(".band__text, .night-help", "night-fade", 0, 1);
    motion.mark(".night .reviews", "night-fade", 0, 1);
    motion.start();
  } catch (error) {
    motion.fail(error);
  }
})();
