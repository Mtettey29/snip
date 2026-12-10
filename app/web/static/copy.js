document.querySelectorAll("[data-copy]").forEach((button) => {
  button.addEventListener("click", async () => {
    const original = button.innerHTML;
    const swaps = button.querySelector(".done");
    try {
      await navigator.clipboard.writeText(button.dataset.copy);
      if (swaps) button.classList.add("copied");
      else button.textContent = "Copied";
      if (window.snipToast && button.dataset.toast) window.snipToast(button.dataset.toast);
      setTimeout(() => {
        button.classList.remove("copied");
        button.innerHTML = original;
      }, 1200);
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
