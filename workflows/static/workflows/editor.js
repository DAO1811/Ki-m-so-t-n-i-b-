// Quy trình editor: table rows, pickers (chosen, not typed), signer titles,
// department checkboxes, form codes, a warning about unsaved work, and a copy
// of the unsaved page kept in this tab (sessionStorage) so that a save that did
// not go through (network, session lock) can be restored.
(function () {
  "use strict";
  var form = document.getElementById("pt-editor");
  if (!form) return;
  var dirty = false;
  var flag = document.getElementById("pt-dirty");
  var sources = {};
  try {
    var data = document.getElementById("pt-sources");
    sources = data ? JSON.parse(data.textContent || "{}") : {};
  } catch (err) {
    sources = {};
  }
  var NA = "N/A";
  var OTHER = "__other__";

  function markDirty() {
    keepCopy();
    if (dirty) return;
    dirty = true;
    if (flag) flag.hidden = false;
  }

  function each(root, selector, fn) {
    Array.prototype.forEach.call(root.querySelectorAll(selector), fn);
  }

  function pad(n) {
    return (n < 10 ? "0" : "") + n;
  }

  // ------------------------------------------------ section 7: form codes
  var formsBody = form.querySelector('[data-rows="forms"]');

  function formRows() {
    if (!formsBody) return [];
    var rows = Array.prototype.slice.call(formsBody.querySelectorAll(":scope > [data-row]"));
    var max = parseInt(formsBody.getAttribute("data-issued-max") || "0", 10) || 0;
    rows.forEach(function (row) {
      var n = parseInt(row.querySelector("[data-form-no]").value, 10);
      if (n > max && n < 100) max = n;
    });
    var next = max + 1;
    var seen = {};
    return rows.map(function (row) {
      var input = row.querySelector("[data-form-no]");
      var n = parseInt(input.value, 10);
      if (!(n > 0 && n < 100) || seen[n]) {
        n = next++;
        input.value = String(n); // fixed from now on, so steps keep pointing at it
      }
      seen[n] = true;
      var name = row.querySelector("[data-form-name]");
      return {
        row: row,
        no: n,
        saved: row.hasAttribute("data-saved"),
        name: name ? name.value.trim() : ""
      };
    });
  }

  function refreshForms() {
    if (!formsBody) return;
    var prefix = formsBody.getAttribute("data-code-prefix") || "[Mã]";
    formRows().forEach(function (f) {
      var el = f.row.querySelector("[data-code]");
      if (el) el.textContent = prefix + "-BM" + pad(f.no) + (f.saved ? "" : " (mới)");
    });
    each(form, '[data-pick="forms"]', function (pick) {
      fillSelect(pick);
      renderPick(pick);
    });
  }

  // ------------------------------------------------------------- pickers
  function groups(kind) {
    if (kind === "forms") {
      var list = formRows().map(function (f) {
        var code = "BM" + pad(f.no);
        return { value: code, label: code + " – " + (f.name || "(chưa đặt tên)") };
      });
      return [
        { label: list.length ? "Biểu mẫu ở mục 7" : "Chưa có biểu mẫu ở mục 7", items: list },
        { label: "", items: [{ value: NA, label: "N/A – không dùng biểu mẫu" }] }
      ];
    }
    if (kind === "documents") {
      return [{ label: "", items: sources.documents || [] }];
    }
    var out = (sources.roles || []).map(function (g) {
      return {
        label: g.label,
        items: (g.items || []).map(function (x) {
          return { value: x, label: x };
        })
      };
    });
    out.push({ label: "", items: [{ value: NA, label: NA }] });
    return out;
  }

  function labelOf(kind, value) {
    if (kind === "forms") {
      var m = /^BM\s*0*(\d{1,2})$/i.exec(value);
      if (m) {
        var no = parseInt(m[1], 10);
        var found = formRows().filter(function (f) {
          return f.no === no;
        })[0];
        return found
          ? "BM" + pad(no) + (found.name ? " – " + found.name : "")
          : value + " (không còn ở mục 7)";
      }
    }
    if (kind === "documents") {
      var doc = (sources.documents || []).filter(function (d) {
        return d.value === value;
      })[0];
      return doc ? doc.label : value;
    }
    return value;
  }

  function valuesOf(pick) {
    var raw = pick.querySelector("[data-pick-value]").value || "";
    return raw
      .split(/\r?\n/)
      .map(function (v) {
        return v.trim();
      })
      .filter(Boolean);
  }

  function setValues(pick, list) {
    pick.querySelector("[data-pick-value]").value = list.join("\n");
    renderPick(pick);
    fillSelect(pick);
    markDirty();
  }

  function renderPick(pick) {
    var kind = pick.getAttribute("data-pick");
    var box = pick.querySelector("[data-pick-chips]");
    box.textContent = "";
    var list = valuesOf(pick);
    list.forEach(function (value, index) {
      var chip = document.createElement("span");
      chip.className = "pt-chip";
      chip.appendChild(document.createTextNode(labelOf(kind, value)));
      var remove = document.createElement("button");
      remove.type = "button";
      remove.className = "pt-chip-x";
      remove.setAttribute("data-chip-remove", String(index));
      remove.setAttribute("aria-label", "Bỏ " + value);
      remove.textContent = "×";
      chip.appendChild(remove);
      box.appendChild(chip);
    });
    if (!list.length) {
      var empty = document.createElement("span");
      empty.className = "pt-chip-empty";
      empty.textContent = "Chưa chọn";
      box.appendChild(empty);
    }
  }

  function fillSelect(pick) {
    var kind = pick.getAttribute("data-pick");
    var select = pick.querySelector("[data-pick-add]");
    var chosen = valuesOf(pick);
    var free = pick.hasAttribute("data-free");
    select.textContent = "";
    select.appendChild(new Option(free ? "+ Chọn hoặc thêm…" : "+ Chọn…", ""));
    groups(kind).forEach(function (group) {
      if (!group.items.length && !group.label) return;
      var parent = select;
      if (group.label) {
        parent = document.createElement("optgroup");
        parent.label = group.label;
        select.appendChild(parent);
      }
      group.items.forEach(function (item) {
        var option = new Option(item.label, item.value);
        if (chosen.indexOf(item.value) >= 0) option.disabled = true;
        parent.appendChild(option);
      });
    });
    if (free) select.appendChild(new Option("Khác… (ghi vị trí khác)", OTHER));
    select.value = "";
  }

  function addValue(pick, value) {
    value = String(value || "").replace(/\s+/g, " ").trim().slice(0, 300);
    if (!value) return;
    var list = valuesOf(pick);
    if (list.indexOf(value) >= 0) return;
    if (value === NA) list = [];
    else list = list.filter(function (v) {
      return v !== NA;
    });
    list.push(value);
    setValues(pick, list.slice(0, 20));
  }

  function initPicks(root) {
    each(root, "[data-pick]", function (pick) {
      fillSelect(pick);
      renderPick(pick);
    });
  }

  form.addEventListener("change", function (event) {
    var select = event.target.closest("[data-pick-add]");
    if (select) {
      var pick = select.closest("[data-pick]");
      var value = select.value;
      select.value = "";
      if (value === OTHER) {
        var other = pick.querySelector("[data-pick-other]");
        if (other) {
          other.hidden = false;
          other.focus();
        }
      } else if (value) {
        addValue(pick, value);
      }
      return;
    }
    var signer = event.target.closest("[data-signer]");
    if (signer) syncSigner(signer, true);
    var all = event.target.closest("[data-all]");
    if (all) syncAll(all);
  });

  form.addEventListener("keydown", function (event) {
    var other = event.target.closest("[data-pick-other]");
    if (!other || event.key !== "Enter") return;
    event.preventDefault();
    addValue(other.closest("[data-pick]"), other.value);
    other.value = "";
    other.hidden = true;
  });

  form.addEventListener(
    "blur",
    function (event) {
      var other = event.target.closest && event.target.closest("[data-pick-other]");
      if (!other) return;
      if (other.value.trim()) addValue(other.closest("[data-pick]"), other.value);
      other.value = "";
      other.hidden = true;
    },
    true
  );

  // ------------------------------------------------------ signer titles
  function syncSigner(select, changed) {
    var row = select.closest("[data-row]");
    if (!row) return;
    var title = row.querySelector("[data-signer-title]");
    var option = select.options[select.selectedIndex];
    var job = option ? option.getAttribute("data-title") || "" : "";
    if (title) {
      if (job) {
        title.value = job;
        title.readOnly = true;
        title.title = "Chức vụ theo hồ sơ nhân viên";
      } else {
        if (title.readOnly || (changed && !select.value)) title.value = "";
        title.readOnly = false;
        title.title = "";
      }
    }
    var hint = row.querySelector("[data-legacy]");
    if (hint) hint.hidden = !!select.value;
  }

  // --------------------------------------------- "Tất cả phòng ban" boxes
  function syncAll(box) {
    var key = box.getAttribute("data-all");
    each(form, '[data-of="' + key + '"]', function (input) {
      input.disabled = box.checked;
      if (input.parentElement) input.parentElement.classList.toggle("pt-off", box.checked);
    });
  }

  // ---------------------------------------------------------------- rows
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
    each(row, "input, textarea, select", function (el) {
      if (el.tagName === "SELECT") el.selectedIndex = 0;
      else if (el.type === "checkbox" || el.type === "radio") el.checked = false;
      else el.value = "";
      if (el.hasAttribute("data-signer-title")) el.readOnly = false;
    });
    each(row, "[data-legacy]", function (el) {
      el.remove();
    });
    each(row, "[data-pick-other]", function (el) {
      el.hidden = true;
    });
    initPicks(row);
  }

  form.addEventListener("click", function (event) {
    var chipX = event.target.closest("[data-chip-remove]");
    if (chipX) {
      event.preventDefault();
      var pick = chipX.closest("[data-pick]");
      var list = valuesOf(pick);
      list.splice(parseInt(chipX.getAttribute("data-chip-remove"), 10), 1);
      setValues(pick, list);
      return;
    }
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
      if (container === formsBody) refreshForms();
      initPicks(fresh);
      var first = fresh.querySelector("select:not([data-pick-add]), input:not([type=hidden]), textarea");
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
    if (parent === formsBody) refreshForms();
    markDirty();
  });

  form.addEventListener("input", function (event) {
    markDirty();
    if (formsBody && formsBody.contains(event.target) && event.target.hasAttribute("data-form-name")) {
      refreshForms();
    }
  });
  form.addEventListener("submit", function () {
    // Sending once per click is handled by actions.js for every page of the
    // module; here: no "unsaved" warning, and the copy holds what is sent.
    dirty = false;
    writeCopy();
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

  // ------------------------------------ copy of unsaved work in this tab
  var KEY = form.getAttribute("data-draft-key") || "";
  var revisionInput = form.querySelector('input[name="revision"]');
  var copyTimer = null;
  // The token from the cookie first: signing in again (also in another tab)
  // renews it, and the copy written into this page is then refused (v132).
  function csrfToken() {
    var cookie = document.cookie.split(";").map(function (c) {
      return c.trim();
    }).filter(function (c) {
      return c.indexOf("csrftoken=") === 0;
    })[0];
    var value = "";
    try {
      value = cookie ? decodeURIComponent(cookie.slice(10)) : "";
    } catch (err) {
      value = "";
    }
    var input = form.querySelector('input[name="csrfmiddlewaretoken"]');
    return value || (input ? input.value : "");
  }

  var tab = {
    get: function () {
      try {
        return JSON.parse(window.sessionStorage.getItem(KEY) || "null");
      } catch (err) {
        return null;
      }
    },
    set: function (value) {
      try {
        window.sessionStorage.setItem(KEY, JSON.stringify(value));
      } catch (err) {
        /* storage full or blocked: the page still works */
      }
    },
    drop: function () {
      try {
        window.sessionStorage.removeItem(KEY);
      } catch (err) {
        /* blocked */
      }
    }
  };

  function snapshot() {
    var out = [];
    new FormData(form).forEach(function (value, name) {
      if (typeof value !== "string") return;
      if (name === "csrfmiddlewaretoken" || name === "revision" || name === "after") return;
      out.push([name, value]);
    });
    return out;
  }

  function writeCopy() {
    if (!KEY || !revisionInput) return;
    window.clearTimeout(copyTimer);
    tab.set({ rev: revisionInput.value, at: Date.now(), data: snapshot() });
  }

  function keepCopy() {
    if (!KEY || !revisionInput) return;
    window.clearTimeout(copyTimer);
    copyTimer = window.setTimeout(writeCopy, 700);
  }

  function restore(saved) {
    var post = document.createElement("form");
    post.method = "post";
    post.action = window.location.pathname;
    function add(name, value) {
      var input = document.createElement("input");
      input.type = "hidden";
      input.name = name;
      input.value = value;
      post.appendChild(input);
    }
    add("csrfmiddlewaretoken", csrfToken());
    add("revision", saved.rev);
    add("after", "restore");
    saved.data.forEach(function (pair) {
      add(pair[0], pair[1]);
    });
    document.body.appendChild(post);
    dirty = false;
    post.submit();
  }

  function offerCopy() {
    if (!KEY || !revisionInput) return;
    if (form.hasAttribute("data-posted")) {
      // This page shows what was just sent (not saved yet): keep it at hand.
      writeCopy();
      if (form.hasAttribute("data-restored")) markDirty();
      return;
    }
    var saved = tab.get();
    var usable =
      saved &&
      saved.rev === revisionInput.value &&
      Object.prototype.toString.call(saved.data) === "[object Array]";
    // Another version was saved since (by this page or someone else), or the
    // copy holds what the page already shows: nothing to restore.
    if (!usable || JSON.stringify(saved.data) === JSON.stringify(snapshot())) {
      tab.drop();
      return;
    }
    var box = document.getElementById("pt-restore");
    if (!box) return;
    var when = new Date(saved.at || Date.now());
    var time = box.querySelector("[data-restore-time]");
    if (time) time.textContent = pad(when.getHours()) + ":" + pad(when.getMinutes()) + " " + pad(when.getDate()) + "/" + pad(when.getMonth() + 1);
    box.hidden = false;
    box.querySelector("[data-restore]").addEventListener("click", function () {
      restore(saved);
    });
    box.querySelector("[data-restore-drop]").addEventListener("click", function () {
      tab.drop();
      box.hidden = true;
    });
  }

  // ---------------------------------------------------------------- start
  each(form, "[data-rows]", renumber);
  if (formsBody) refreshForms();
  initPicks(form);
  each(form, "[data-signer]", function (select) {
    syncSigner(select, false);
  });
  each(form, "[data-all]", syncAll);
  offerCopy();
})();
