/* GitHub Pages preview only: scripts/build_pages.py puts this in the Home interior pages
   and Contact, after the enquiry form. There is no server, so a form that passes the checks in
   static/js/interiors.js is replaced by the "this enquiry was not sent" state. Nothing is sent. */
(function () {
  "use strict";

  var form = document.querySelector("[data-enquiry-form]");
  var template = document.querySelector("[data-sent-template]");
  if (!form || !template) return;

  function setBar(hidden) {
    var bar = document.querySelector("[data-enquiry-bar]");
    if (bar) bar.hidden = hidden;
  }

  // On the document, so it runs after interiors.js, which stops a form with errors.
  document.addEventListener("submit", function (event) {
    if (event.target !== form || event.defaultPrevented) return;
    event.preventDefault();
    var sent = document.importNode(template.content, true).firstElementChild;
    sent.querySelector("[data-again]").addEventListener("click", function () {
      form.reset();
      form.elements.message.dispatchEvent(new Event("input")); // the character count
      sent.remove();
      form.style.display = "";
      setBar(false);
      // The link itself then goes to #enquiry.
    });
    form.style.display = "none";
    form.after(sent);
    setBar(true);
    document.getElementById("enquiry").scrollIntoView();
    sent.focus({ preventScroll: true });
  });
})();
