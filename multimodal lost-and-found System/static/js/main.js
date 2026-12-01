document.addEventListener("DOMContentLoaded", () => {
  const toggle = document.querySelector("[data-sidebar-toggle]");
  const sidebar = document.querySelector("[data-sidebar]");
  if (toggle && sidebar) {
    toggle.addEventListener("click", () => sidebar.classList.toggle("open"));
  }

  const search = document.querySelector("[data-live-search]");
  if (search) {
    const cards = document.querySelectorAll("[data-item-card]");
    search.addEventListener("input", () => {
      const value = search.value.toLowerCase();
      cards.forEach((card) => {
        const haystack = card.dataset.search || "";
        card.style.display = haystack.includes(value) ? "" : "none";
      });
    });
  }
});
