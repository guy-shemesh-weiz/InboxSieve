(() => {
  const refreshForm = document.getElementById("refresh-form");
  const statusEl = document.getElementById("refresh-state");
  const detailEl = document.getElementById("refresh-detail");
  const refreshButton = document.getElementById("refresh-button");
  let currentState = {};

  if (!refreshForm || !statusEl || !detailEl) {
    return;
  }

  const setButtonState = (running) => {
    if (!refreshButton) {
      return;
    }
    refreshButton.disabled = false;
    refreshButton.dataset.mode = running ? "stop" : "start";
    refreshButton.textContent = running ? "Stop refresh" : "Start background refresh";
  };

  const updateStatus = (state = {}) => {
    currentState = state || {};
    statusEl.textContent = state.status || "idle";
    if (state.status === "running") {
      const fetched = state.fetched || 0;
      const total = state.total_expected || 0;
      detailEl.textContent = total ? `Fetched ${fetched} of ${total}.` : `Fetched ${fetched}.`;
      setButtonState(true);
    } else if (state.status === "completed") {
      detailEl.textContent = `Cached ${state.total_cached || 0} emails.`;
      setButtonState(false);
    } else if (state.status === "failed") {
      detailEl.textContent = state.error || "Failed.";
      setButtonState(false);
    } else if (state.status === "cancelled") {
      detailEl.textContent = "Cancelled.";
      setButtonState(false);
    } else {
      detailEl.textContent = "";
      setButtonState(false);
    }
  };

  const pollStatus = () => {
    fetch("/emails/status")
      .then((res) => res.json())
      .then((payload) => updateStatus(payload.refresh || payload))
      .catch(() => {});
  };

  refreshForm.addEventListener("submit", (event) => {
    event.preventDefault();
    if (refreshButton && refreshButton.dataset.mode === "stop") {
      if (!window.confirm("Abort the current fetch? Progress so far will stay cached.")) {
        return;
      }
      fetch("/emails/stop", { method: "POST" })
        .then((res) => res.json())
        .then((state) => updateStatus(state.refresh || state))
        .catch(() => {});
      return;
    }
    const formData = new FormData(refreshForm);
    fetch("/emails/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.fromEntries(formData.entries())),
    })
      .then(async (res) => {
        const payload = await res.json();
        if (!res.ok || payload.ok === false) {
          alert(payload.message || "Unable to start refresh right now.");
          setButtonState(false);
          return;
        }
        updateStatus(payload.state || payload.refresh || payload);
      })
      .catch(() => {});
  });

  pollStatus();
  setInterval(pollStatus, 4000);
})();
