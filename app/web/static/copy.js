document.querySelectorAll("[data-copy]").forEach((button) => {
  button.addEventListener("click", async () => {
    const original = button.innerHTML;
    try {
      await navigator.clipboard.writeText(button.dataset.copy);
      button.textContent = "Copied";
      if (window.snipToast) window.snipToast(button.dataset.toast || "Copied");
      setTimeout(() => { button.innerHTML = original; }, 1200);
    } catch (_err) {
      button.textContent = "Copy failed";
    }
  });
});

const search = document.querySelector("#link-search");
if (search) {
  search.addEventListener("input", () => {
    const query = search.value.trim().toLowerCase();
    document.querySelectorAll(".link-card").forEach((card) => {
      const text = (card.dataset.link || "").toLowerCase();
      card.hidden = query !== "" && !text.includes(query);
    });
  });
}
