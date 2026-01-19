(() => {
  const bar = document.getElementById("global-refresh");
  const statusEl = document.getElementById("global-refresh-state");
  const detailEl = document.getElementById("global-refresh-detail");
  const stopButton = document.getElementById("global-refresh-stop");

  if (!bar) {
    return;
  }

  const updateBar = (state) => {
    if (!statusEl || !detailEl) {
      return;
    }
    statusEl.textContent = state.status || "idle";
    if (state.status === "running") {
      const fetched = state.fetched || 0;
      const total = state.total_expected || 0;
      const cached = state.total_cached || 0;
      const remaining = total ? Math.max(total - fetched, 0) : 0;
      detailEl.textContent = total ? `Remaining ${remaining} (cached ${cached}).` : `Fetched ${fetched} (cached ${cached}).`;
      if (stopButton) {
        stopButton.style.display = "inline-block";
        stopButton.disabled = false;
      }
    } else if (state.status === "completed") {
      detailEl.textContent = `Cached ${state.total_cached || 0} emails.`;
      if (stopButton) stopButton.style.display = "none";
    } else if (state.status === "failed") {
      detailEl.textContent = state.error || "Failed.";
      if (stopButton) stopButton.style.display = "none";
    } else if (state.status === "cancelled") {
      detailEl.textContent = "Cancelled.";
      if (stopButton) stopButton.style.display = "none";
    } else {
      detailEl.textContent = "";
      if (stopButton) stopButton.style.display = "none";
    }
  };

  const poll = () => {
    fetch("/emails/status")
      .then((res) => res.json())
      .then((state) => updateBar(state))
      .catch(() => {});
  };

  if (stopButton) {
    stopButton.addEventListener("click", () => {
      fetch("/emails/stop", { method: "POST" })
        .then((res) => res.json())
        .then((state) => updateBar(state))
        .catch(() => {});
    });
  }

  poll();
  setInterval(poll, 4000);
})();
