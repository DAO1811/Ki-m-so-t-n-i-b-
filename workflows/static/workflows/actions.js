// Quy trình pages: confirm the actions that cannot be undone and send each
// action once (a second click while the page is sending does nothing).
(function () {
  "use strict";

  document.addEventListener(
    "click",
    function (event) {
      var button = event.target.closest && event.target.closest("button[data-confirm]");
      if (!button || button.disabled) return;
      var form = button.form;
      // Let the browser point at an empty required field first.
      if (form && !button.hasAttribute("formnovalidate") && !form.checkValidity()) return;
      if (!window.confirm(button.getAttribute("data-confirm"))) {
        event.preventDefault();
        event.stopPropagation();
      }
    },
    true
  );

  document.addEventListener("submit", function (event) {
    var form = event.target;
    // Only the forms of the Quy trình pages: not the menu, nor the app lock.
    if (event.defaultPrevented || !form || !form.closest || !form.closest(".content")) return;
    var post = (form.getAttribute("method") || "get").toLowerCase() === "post";
    if (post && form.getAttribute("data-sending") === "1") {
      event.preventDefault(); // already sending: one action per click
      return;
    }
    if (post) form.setAttribute("data-sending", "1");
    // Remember now which buttons were usable (a button the page disabled
    // stays disabled), and disable them once the browser has read the
    // clicked button's name and value.
    var held = Array.prototype.filter.call(
      form.querySelectorAll('button[type="submit"]'),
      function (b) {
        return !b.disabled;
      }
    );
    held.forEach(function (b) {
      b.setAttribute("data-pt-held", "1");
    });
    window.setTimeout(function () {
      held.forEach(function (b) {
        b.disabled = true;
      });
    }, 0);
  });

  // Back to this page from the browser history: the buttons work again.
  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) return;
    Array.prototype.forEach.call(document.querySelectorAll("form[data-sending]"), function (form) {
      form.removeAttribute("data-sending");
    });
    Array.prototype.forEach.call(document.querySelectorAll("button[data-pt-held]"), function (b) {
      b.removeAttribute("data-pt-held");
      b.disabled = false;
    });
  });
})();
