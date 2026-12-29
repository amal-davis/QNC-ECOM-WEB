/* The policy pages' contents list (docs/DESIGN.md section 8.15): always open from 1181 px, where
   it stays beside the text, and closed at first on smaller screens. Without JavaScript it is
   simply open. */
(function () {
  "use strict";

  var list = document.querySelector("[data-policy-contents]");
  if (!list || !window.matchMedia) return;
  var wide = window.matchMedia("(min-width: 73.8125em)");

  function fit() {
    list.open = wide.matches;
  }

  fit();
  if (wide.addEventListener) wide.addEventListener("change", fit);
  list.addEventListener("click", function (event) {
    if (!wide.matches && event.target.closest("a")) list.open = false;
  });
})();
