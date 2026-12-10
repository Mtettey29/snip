(function () {
  function toast(text) {
    const node = document.querySelector("#toast");
    if (!node) return;
    node.textContent = text;
    node.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { node.hidden = true; }, 2000);
  }
  window.snipToast = toast;

  let opener = null;
  function show(dialog, source) {
    if (!dialog || !dialog.showModal) return;
    opener = source || opener;
    if (dialog.id === "create-menu" && source && window.innerWidth > 800) {
      const rect = source.getBoundingClientRect();
      dialog.style.margin = "0";
      dialog.style.position = "fixed";
      dialog.style.top = `${rect.bottom + 4}px`;
      dialog.style.left = `${rect.left}px`;
    }
    dialog.showModal();
    const field = dialog.querySelector("#confirm-delete, h2[tabindex]")
      || dialog.querySelector("input:not([type=hidden]), button, a, select");
    if (field) field.focus();
  }

  document.querySelectorAll("dialog[data-show]").forEach((dialog) => show(dialog));
  document.querySelectorAll("dialog").forEach((dialog) => {
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog) dialog.close();
    });
    dialog.addEventListener("close", () => {
      if (opener && typeof opener.focus === "function") opener.focus();
      opener = null;
    });
  });

  document.addEventListener("click", (event) => {
    const open = event.target.closest("[data-open]");
    if (open) {
      const dialog = document.querySelector(open.getAttribute("data-open"));
      if (!dialog) return;
      event.preventDefault();
      const parent = open.closest("dialog");
      if (parent && parent.open && parent !== dialog) parent.close();
      if (dialog.id === "actions") fillActions(dialog, open);
      if (open.dataset.action) {
        const form = dialog.querySelector("form");
        if (form) form.action = open.dataset.action;
        const slot = dialog.querySelector("[data-delete-url]");
        if (slot) slot.textContent = open.dataset.url || "";
      }
      const menu = document.querySelector(".hamburger");
      if (menu && open === menu) menu.setAttribute("aria-expanded", "true");
      show(dialog, open);
      return;
    }
    const close = event.target.closest("[data-close]");
    if (close) close.closest("dialog")?.close();
  });

  function fillActions(dialog, source) {
    dialog.querySelector("#actions-title").textContent = source.dataset.title || "";
    dialog.querySelector("#actions-detail").textContent = source.dataset.detail || "";
    dialog.classList.toggle("for-qr", Boolean(source.dataset.png));
    const map = {
      copy: source.dataset.copy,
      stats: source.dataset.stats,
      qr: source.dataset.qr,
      edit: source.dataset.edit,
      png: source.dataset.png,
      svg: source.dataset.svg,
      details: source.dataset.details,
      delete: source.dataset.delete,
    };
    dialog.querySelectorAll("[data-act]").forEach((node) => {
      const value = map[node.dataset.act];
      node.hidden = !value;
      if (!value) return;
      if (node.dataset.act === "copy") node.dataset.copy = value;
      else node.setAttribute("href", value);
    });
  }

  document.addEventListener("keydown", (event) => {
    if (event.metaKey || event.ctrlKey || event.altKey) return;
    const tag = document.activeElement && document.activeElement.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (document.querySelector("dialog[open]")) return;
    const key = event.key.toLowerCase();
    if (key !== "l" && key !== "q") return;
    event.preventDefault();
    const id = key === "l" ? "#create-link" : "#create-qr";
    const dialog = document.querySelector(id);
    if (dialog) show(dialog, document.activeElement);
    else location.assign(key === "l" ? "/home" : "/qr");
  });

  document.querySelectorAll(".name-toggle").forEach((btn) => {
    btn.addEventListener("click", () => {
      const open = btn.getAttribute("aria-expanded") !== "true";
      btn.setAttribute("aria-expanded", open ? "true" : "false");
    });
  });

  document.querySelectorAll("[data-tab]").forEach((tab) => {
    tab.addEventListener("click", () => {
      const form = document.querySelector("#hero-form");
      if (form) form.action = tab.dataset.tab === "qr" ? "/qr" : "/home";
      tab.parentElement.querySelectorAll("[data-tab]").forEach((btn) => {
        btn.setAttribute("aria-selected", String(btn === tab));
      });
    });
  });

  const qrField = document.querySelector("[data-qr-preview]");
  const well = document.querySelector("[data-qr-well]");
  if (qrField && well) {
    let timer;
    qrField.addEventListener("input", () => {
      clearTimeout(timer);
      const url = qrField.value.trim();
      if (!url) { well.replaceChildren(); return; }
      timer = setTimeout(async () => {
        const res = await fetch(`/qr/preview.svg?bare=1&url=${encodeURIComponent(url)}`);
        well.innerHTML = res.ok ? await res.text() : "";
        const q = encodeURIComponent(url);
        document.querySelectorAll("[data-preview-png]").forEach((link) => {
          link.hidden = !res.ok;
          link.href = `/qr/preview.png?url=${q}`;
        });
        document.querySelectorAll("[data-preview-svg]").forEach((link) => {
          link.hidden = !res.ok;
          link.href = `/qr/preview.svg?url=${q}`;
        });
      }, 300);
    });
    if (qrField.value.trim()) qrField.dispatchEvent(new Event("input"));
  }

  const box = document.querySelector("#confirm-delete");
  const go = document.querySelector("#confirm-delete-btn");
  if (box && go) {
    const sync = () => { go.disabled = box.value !== "DELETE"; };
    box.addEventListener("input", sync);
    sync();
  }

  document.querySelectorAll("[data-share]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (navigator.share) navigator.share({ url: btn.dataset.share });
      else if (navigator.clipboard) navigator.clipboard.writeText(btn.dataset.share).then(() => toast("Copied"));
    });
  });

  // A tap on a chart point pins its tooltip; tapping anywhere else closes it.
  document.addEventListener("click", (event) => {
    const hit = event.target.closest(".chart-hit");
    document.querySelectorAll(".chart-hit.on").forEach((node) => { if (node !== hit) node.classList.remove("on"); });
    if (hit) hit.classList.toggle("on");
  });
})();
