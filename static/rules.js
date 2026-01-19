(() => {
  const form = document.getElementById("rule-form");
  const canvas = document.getElementById("rule-impact-chart");
  const totalEl = document.getElementById("count-total");
  const matchedEl = document.getElementById("count-matched");
  const remainingEl = document.getElementById("count-remaining");
  const stepsEl = document.getElementById("preview-steps");
  const legendEl = document.getElementById("preview-legend");
  const criteriaSelect = document.getElementById("criteria-select");
  const legendMetric = document.getElementById("legend-metric");
  const labelsInput = document.getElementById("action-labels");
  const labelsChips = document.getElementById("labels-chips");
  const spamCheckbox = document.getElementById("action-spam");
  const deleteCheckbox = document.getElementById("action-delete");

  if (!form || !canvas) {
    return;
  }

  const ctx = canvas.getContext("2d");
  const colors = {
    matched: "#1f6f5c",
    remaining: "#cfd7d1",
    empty: "#ecebe6",
  };

  const conditionMap = [
    { name: "cond_from", type: "from", label: "from" },
    { name: "cond_subject", type: "subject", label: "subject" },
    { name: "cond_to", type: "to", label: "to" },
    { name: "cond_body", type: "body_contains", label: "body" },
    { name: "cond_label", type: "has_label", label: "has label" },
    { name: "cond_exclude", type: "exclude_label", label: "exclude label" },
    { name: "cond_size_min", type: "size_min", label: "size min" },
    { name: "cond_size_max", type: "size_max", label: "size max" },
  ];

  let debounceTimer = null;

  let slices = [];
  let lastTotal = 0;
  let lastBuckets = [];

  const palette = ["#1f6f5c", "#438d70", "#64a384", "#8bb899", "#b2cdae", "#d9e3c5", "#cfd7d1"];

  const drawPie = (buckets, total) => {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const centerX = canvas.width / 2;
    const centerY = canvas.height / 2;
    const radius = Math.min(centerX, centerY) - 10;

    if (total === 0 || !buckets.length) {
      ctx.beginPath();
      ctx.fillStyle = colors.empty;
      ctx.arc(centerX, centerY, radius, 0, Math.PI * 2);
      ctx.fill();
      return;
    }

    slices = [];
    let startAngle = 0;

    buckets.forEach((bucket, index) => {
      const angle = (bucket.count / total) * Math.PI * 2;
      const endAngle = startAngle + angle;
      ctx.beginPath();
      ctx.fillStyle = palette[index % palette.length];
      ctx.moveTo(centerX, centerY);
      ctx.arc(centerX, centerY, radius, startAngle - Math.PI / 2, endAngle - Math.PI / 2);
      ctx.closePath();
      ctx.fill();
      slices.push({
        startAngle,
        endAngle,
        bucket,
        color: palette[index % palette.length],
      });
      startAngle = endAngle;
    });
  };

  const collectConditions = () => {
    const data = new FormData(form);
    const conditions = [];
    conditionMap.forEach((entry) => {
      const value = (data.get(entry.name) || "").toString().trim();
      if (value) {
        conditions.push({
          type: entry.type,
          value,
          label: entry.label,
        });
      }
    });
    return conditions;
  };

  const renderSteps = (breakdown, total) => {
    stepsEl.innerHTML = "";
    if (!breakdown.length) {
      const li = document.createElement("li");
      li.textContent = total ? "No conditions yet." : "No cached emails found.";
      stepsEl.appendChild(li);
      return;
    }
    breakdown.forEach((step, index) => {
      const li = document.createElement("li");
      li.textContent = `${index + 1}. ${step.type}: ${step.value} → ${step.count}`;
      stepsEl.appendChild(li);
    });
  };

  const renderLegend = (buckets) => {
    legendEl.innerHTML = "";
    if (!buckets.length) {
      return;
    }
    buckets.forEach((bucket) => {
      const li = document.createElement("li");
      const swatch = document.createElement("span");
      swatch.className = "legend-swatch";
      swatch.style.backgroundColor = bucket.color || colors.matched;
      li.appendChild(swatch);
      const text = document.createElement("span");
      const metric = legendMetric ? legendMetric.value : "count";
      let labelText = `${bucket.label}: `;
      if (metric === "percent") {
        const pctVal = lastTotal ? (bucket.count / lastTotal) * 100 : 0;
        labelText += `${pctVal.toFixed(1)}%`;
      } else if (metric === "size") {
        labelText += formatSize(bucket.size_bytes || 0);
      } else {
        labelText += `${bucket.count}`;
      }
      text.textContent = labelText;
      li.appendChild(text);
      if (bucket.selectable) {
        li.classList.add("is-selectable");
        li.addEventListener("click", () => selectBucket(bucket));
      }
      legendEl.appendChild(li);
    });
  };

  const selectBucket = (bucket) => {
    if (!bucket.selectable || !criteriaSelect) {
      return;
    }
    const criterion = criteriaSelect.value;
    const fieldMap = {
      from: "cond_from",
      sender: "cond_from",
      to: "cond_to",
      recipient: "cond_to",
      has_label: "cond_label",
      size_bucket: null,
    };
    if (criterion === "size_bucket") {
      const minInput = form.querySelector('[name="cond_size_min"]');
      const maxInput = form.querySelector('[name="cond_size_max"]');
      const setRange = (minKb, maxKb) => {
        if (minInput) minInput.value = minKb ? String(minKb) : "";
        if (maxInput) maxInput.value = maxKb ? String(maxKb) : "";
      };
      switch (bucket.label) {
        case "<100KB":
          setRange("", "100");
          break;
        case "100-500KB":
          setRange("100", "500");
          break;
        case "0.5-1MB":
          setRange("500", "1024");
          break;
        case "1-5MB":
          setRange("1024", "5120");
          break;
        case ">5MB":
          setRange("5120", "");
          break;
        default:
          setRange("", "");
      }
      schedulePreview();
      return;
    }
    const fieldName = fieldMap[criterion];
    if (!fieldName) return;
    const input = form.querySelector(`[name="${fieldName}"]`);
    if (!input) return;
    input.value = bucket.value;
    schedulePreview();
  };

  const updatePreview = () => {
    const conditions = collectConditions();
    fetch("/api/preview_counts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ conditions }),
    })
      .then((res) => res.json())
      .then((data) => {
        const total = data.total || 0;
        lastTotal = total;
        const matched = data.matched || 0;
        const remaining = data.remaining || 0;
        totalEl.textContent = total;
        matchedEl.textContent = matched;
        remainingEl.textContent = remaining;
        renderSteps(data.breakdown || [], total);
        updateBreakdown(conditions);
      })
      .catch(() => {
        totalEl.textContent = "0";
        matchedEl.textContent = "0";
        remainingEl.textContent = "0";
        stepsEl.innerHTML = "<li>Preview unavailable.</li>";
        drawPie([], 0);
      });
  };

  const updateBreakdown = (conditions) => {
    if (!criteriaSelect) {
      return;
    }
    const criterion = criteriaSelect.value;
    fetch("/api/pie_breakdown", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ conditions, criterion }),
    })
      .then((res) => res.json())
      .then((data) => {
        const buckets = (data.buckets || []).map((bucket, index) => ({
          ...bucket,
          color: palette[index % palette.length],
        }));
        lastBuckets = buckets;
        drawPie(buckets, data.total || 0);
        renderLegend(buckets);
      })
      .catch(() => {
        drawPie([], 0);
        legendEl.innerHTML = "";
      });
  };

  const schedulePreview = () => {
    if (debounceTimer) {
      clearTimeout(debounceTimer);
    }
    debounceTimer = setTimeout(updatePreview, 250);
  };

  form.addEventListener("input", schedulePreview);
  form.addEventListener("change", schedulePreview);
  if (criteriaSelect) {
    criteriaSelect.addEventListener("change", schedulePreview);
  }
  canvas.addEventListener("click", (event) => {
    if (!slices.length) {
      return;
    }
    const rect = canvas.getBoundingClientRect();
    const x = event.clientX - rect.left - canvas.width / 2;
    const y = event.clientY - rect.top - canvas.height / 2;
    const distance = Math.sqrt(x * x + y * y);
    const radius = Math.min(canvas.width, canvas.height) / 2 - 10;
    if (distance > radius) {
      return;
    }
    let angle = Math.atan2(y, x);
    if (angle < 0) {
      angle += Math.PI * 2;
    }
    const slice = slices.find((item) => angle >= item.startAngle && angle <= item.endAngle);
    if (slice) {
      selectBucket(slice.bucket);
    }
  });

  const formatSize = (bytes) => {
    if (!bytes || bytes <= 0) return "0 KB";
    const kb = bytes / 1024;
    if (kb < 1024) return `${kb.toFixed(1)} KB`;
    return `${(kb / 1024).toFixed(1)} MB`;
  };

  const renderLabelChips = () => {
    if (!labelsInput || !labelsChips) return;
    labelsChips.innerHTML = "";
    const labels = labelsInput.value
      .split(",")
      .map((l) => l.trim())
      .filter(Boolean);
    labels.forEach((label) => {
      const chip = document.createElement("span");
      chip.className = "chip";
      chip.textContent = label;
      chip.addEventListener("click", () => {
        const remaining = labels.filter((l) => l !== label);
        labelsInput.value = remaining.join(", ");
        renderLabelChips();
        schedulePreview();
      });
      labelsChips.appendChild(chip);
    });
  };

  const clearButton = document.getElementById("rule-clear");
  if (clearButton) {
    clearButton.addEventListener("click", () => {
      form.reset();
      Array.from(form.querySelectorAll("input[type=text], select, input[type=number]")).forEach((el) => {
        el.value = "";
      });
      Array.from(form.querySelectorAll("input[type=checkbox]")).forEach((el) => {
        el.checked = false;
      });
      renderLabelChips();
      schedulePreview();
    });
  }

  if (labelsInput) {
    labelsInput.addEventListener("input", () => {
      renderLabelChips();
      schedulePreview();
    });
    renderLabelChips();
  }
  if (legendMetric) {
    legendMetric.addEventListener("change", () => renderLegend(lastBuckets));
  }

  const enforceMutualExclusion = () => {
    if (spamCheckbox && deleteCheckbox) {
      spamCheckbox.addEventListener("change", () => {
        if (spamCheckbox.checked) {
          deleteCheckbox.checked = false;
        }
      });
      deleteCheckbox.addEventListener("change", () => {
        if (deleteCheckbox.checked) {
          spamCheckbox.checked = false;
        }
      });
    }
  };

  enforceMutualExclusion();
  setInterval(() => {
    if (document.visibilityState === "visible") {
      updatePreview();
    }
  }, 5000);
  updatePreview();
})();
