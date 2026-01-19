(() => {
  const clearButton = document.getElementById("clear-cache-button");
  if (!clearButton) return;
  clearButton.addEventListener("click", (event) => {
    event.preventDefault();
    const ok = window.confirm("Clear cached metadata? This will force a full pull on next refresh.");
    if (!ok) return;
    fetch("/emails/clear", { method: "POST" })
      .then(() => window.location.reload())
      .catch(() => window.location.reload());
  });
})();
