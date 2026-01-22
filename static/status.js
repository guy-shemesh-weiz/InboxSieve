(() => {
  const bar = document.getElementById("global-status");
  const labelEl = document.getElementById("global-status-label");
  const stateEl = document.getElementById("global-status-state");
  const detailEl = document.getElementById("global-status-detail");
  const abortBtn = document.getElementById("global-status-abort");

  if (!bar || !labelEl || !stateEl || !detailEl) {
    return;
  }

  let latestRefresh = null;
  let latestRun = null;

  const pickActivity = () => {
    const refresh = latestRefresh || {};
    const run = latestRun || {};
    const runUpdated = Number(run.updated_at || 0);
    const refreshUpdated = Number(refresh.updated_at || 0);

    if (run.running) return { type: "run", state: run };
    if (refresh.running) return { type: "refresh", state: refresh };

    if (runUpdated > refreshUpdated) return { type: "run", state: run };
    return { type: "refresh", state: refresh };
  };

  const formatDetail = (type, state) => {
    if (!state) return "";
    if (type === "run") {
      if (state.status === "running") {
        const processed = state.processed || 0;
        const total = state.total || 0;
        const ok = state.success || 0;
        const fail = state.failed || 0;
        const action = state.current_action ? ` ${state.current_action}` : "";
        return `Processed ${processed} of ${total} (${ok} ok, ${fail} fail).${action}`;
      }
      if (state.status === "completed") {
        return `Completed: ${state.success || 0} success, ${state.failed || 0} failed.`;
      }
      if (state.status === "failed") {
        return `Error: ${state.error || "Failed."}`;
      }
      if (state.status === "cancelled") {
        return "Cancelled.";
      }
      return "";
    }

    // Refresh branch
    if (state.status === "running") {
      const fetched = state.fetched || 0;
      const total = state.total_expected || 0;
      const cached = state.total_cached || 0;
      if (total) {
        return `Fetched ${fetched} of ${total} (cached ${cached}).`;
      }
      return `Fetched ${fetched} (cached ${cached}).`;
    }
    if (state.status === "completed") {
      return `Cached ${state.total_cached || 0} emails.`;
    }
    if (state.status === "failed") {
      return state.error || "Failed.";
    }
    if (state.status === "cancelled") {
      return "Cancelled.";
    }
    return "";
  };

  const render = () => {
    const activity = pickActivity();
    const state = activity.state || { status: "idle", running: false };
    const type = activity.type || "refresh";

    bar.style.display = "flex";
    labelEl.textContent = type === "run" ? "Applying rules" : "Fetching emails";
    stateEl.textContent = state.status || "idle";
    detailEl.textContent = formatDetail(type, state);

    if (abortBtn) {
      if (state.running) {
        abortBtn.style.display = "inline-block";
        abortBtn.disabled = false;
      } else {
        abortBtn.style.display = "none";
        abortBtn.disabled = false;
      }
    }
  };

  const applyStatusPayload = (payload) => {
    if (!payload) return;
    if (payload.refresh) latestRefresh = payload.refresh;
    if (payload.run) latestRun = payload.run;

    // Legacy fallback if endpoint returns flat state
    if (!payload.refresh && !payload.run) {
      if ("total_cached" in payload || "fetched" in payload || "total_expected" in payload) {
        latestRefresh = payload;
      } else {
        latestRun = payload;
      }
    }
    render();
  };

  const poll = () => {
    fetch("/emails/status")
      .then((res) => res.json())
      .then((data) => applyStatusPayload(data))
      .catch(() => {});
  };

  if (abortBtn) {
    abortBtn.addEventListener("click", () => {
      const activity = pickActivity();
      const state = activity.state || {};
      if (!state.running) return;

      const message =
        activity.type === "run"
          ? "Abort applying rules? Progress so far will be kept."
          : "Abort fetching emails? Progress so far will be kept.";
      if (!window.confirm(message)) {
        return;
      }

      abortBtn.disabled = true;
      const endpoint = activity.type === "run" ? "/emails/run/stop" : "/emails/stop";
      fetch(endpoint, { method: "POST" })
        .then(() => {
          setTimeout(poll, 250);
        })
        .catch(() => {
          abortBtn.disabled = false;
        });
    });
  }

  poll();
  setInterval(poll, 2000);
})();
