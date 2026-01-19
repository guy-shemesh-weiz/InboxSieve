(() => {
  const searchInput = document.getElementById("email-search");
  const table = document.getElementById("emails-table");
  const countEl = document.getElementById("email-count");
  if (!searchInput || !table) {
    return;
  }

  const rows = Array.from(table.querySelectorAll("tbody tr"));

  const applyFilter = () => {
    const query = searchInput.value.trim().toLowerCase();
    let visible = 0;
    rows.forEach((row) => {
      const text = row.textContent.toLowerCase();
      const matches = !query || text.includes(query);
      row.style.display = matches ? "" : "none";
      if (matches) {
        visible += 1;
      }
    });
    if (countEl) {
      countEl.textContent = visible;
    }
  };

  searchInput.addEventListener("input", applyFilter);
  applyFilter();

  applyFilter();
})();
