(function () {
  const order = ["system", "light", "dark"];
  function saved() {
    try { return localStorage.getItem("snip-theme") || "system"; }
    catch (e) { return "system"; }
  }
  function paint(choice) {
    const root = document.documentElement;
    if (root.hasAttribute("data-locked")) return;
    if (choice === "light" || choice === "dark") root.setAttribute("data-theme", choice);
    else root.removeAttribute("data-theme");
    document.querySelectorAll("[data-theme-choice]").forEach((btn) => {
      btn.setAttribute("aria-pressed", String(btn.dataset.themeChoice === choice));
    });
    document.querySelectorAll("[data-theme-cycle] [data-for]").forEach((icon) => {
      icon.hidden = icon.dataset.for !== choice;
    });
  }
  function store(choice) {
    try { localStorage.setItem("snip-theme", choice); } catch (e) {}
    paint(choice);
  }
  paint(saved());
  document.addEventListener("click", (event) => {
    const choice = event.target.closest("[data-theme-choice]");
    if (choice) { store(choice.dataset.themeChoice); return; }
    const cycle = event.target.closest("[data-theme-cycle]");
    if (!cycle) return;
    const next = order[(order.indexOf(saved()) + 1) % order.length];
    store(next);
  });
})();
