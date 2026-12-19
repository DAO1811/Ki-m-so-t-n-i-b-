// Quy trình editor: add / remove / move table rows and warn about unsaved work.
(function () {
  "use strict";
  var form = document.getElementById("pt-editor");
  if (!form) return;
  var dirty = false;
  var flag = document.getElementById("pt-dirty");

  function markDirty() {
    if (dirty) return;
    dirty = true;
    if (flag) flag.hidden = false;
  }

  function renumber(container) {
    var rows = container.querySelectorAll(":scope > [data-row]");
    rows.forEach(function (row, index) {
      row.querySelectorAll("[data-index]").forEach(function (el) {
        el.textContent = String(index + 1);
      });
    });
    var max = parseInt(container.getAttribute("data-max") || "0", 10);
    var add = form.querySelector('[data-add="' + container.getAttribute("data-rows") + '"]');
    if (add && max) add.disabled = rows.length >= max;
  }

  function clearRow(row) {
    row.querySelectorAll("input, textarea").forEach(function (el) {
      if (el.type === "hidden" && el.name.slice(-4) === "__no") el.value = "";
      else if (el.type !== "hidden") el.value = "";
    });
    row.querySelectorAll("[data-code]").forEach(function (el) {
      el.textContent = el.getAttribute("data-new") || "";
    });
  }

  form.addEventListener("click", function (event) {
    var button = event.target.closest("button[data-add], button[data-act]");
    if (!button) return;
    event.preventDefault();
    var name = button.getAttribute("data-add");
    if (name) {
      var container = form.querySelector('[data-rows="' + name + '"]');
      var template = document.getElementById("tpl-" + name);
      if (!container || !template) return;
      var fresh = template.content.firstElementChild.cloneNode(true);
      container.appendChild(fresh);
      renumber(container);
      var first = fresh.querySelector("input:not([type=hidden]), textarea");
      if (first) first.focus();
      markDirty();
      return;
    }
    var row = button.closest("[data-row]");
    var parent = row && row.parentElement;
    if (!row || !parent) return;
    var act = button.getAttribute("data-act");
    if (act === "remove") {
      var siblings = parent.querySelectorAll(":scope > [data-row]");
      if (siblings.length <= 1 && parent.hasAttribute("data-keep-one")) clearRow(row);
      else row.remove();
    } else if (act === "up" && row.previousElementSibling) {
      parent.insertBefore(row, row.previousElementSibling);
    } else if (act === "down" && row.nextElementSibling) {
      parent.insertBefore(row.nextElementSibling, row);
    }
    renumber(parent);
    markDirty();
  });

  form.addEventListener("input", markDirty);
  form.addEventListener("submit", function () {
    dirty = false;
  });
  window.addEventListener("beforeunload", function (event) {
    if (!dirty) return;
    event.preventDefault();
    event.returnValue = "";
  });
  document.addEventListener("keydown", function (event) {
    if ((event.ctrlKey || event.metaKey) && (event.key === "s" || event.key === "S")) {
      event.preventDefault();
      var save = form.querySelector('button[name="after"][value="stay"]');
      if (save) save.click();
    }
  });
  form.querySelectorAll("[data-rows]").forEach(renumber);
})();
