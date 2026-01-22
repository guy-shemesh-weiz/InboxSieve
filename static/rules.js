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

  // Dynamic color generation for distinct categories
  const getColor = (i) => `hsl(${(i * 137.508) % 360}, 60%, 45%)`;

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
      const sliceColor = getColor(index);
      
      ctx.beginPath();
      ctx.fillStyle = sliceColor;
      ctx.moveTo(centerX, centerY);
      ctx.arc(centerX, centerY, radius, startAngle - Math.PI / 2, endAngle - Math.PI / 2);
      ctx.closePath();
      ctx.fill();
      slices.push({
        startAngle,
        endAngle,
        bucket,
        color: sliceColor,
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
    
    // Determine currently selected values for highlighting
    let selectedValues = [];
    if (criteriaSelect) {
        const criterion = criteriaSelect.value;
        const fieldMap = {
          from: "cond_from",
          sender: "cond_from",
          to: "cond_to",
          recipient: "cond_to",
          subject: "cond_subject",
          has_label: "cond_label",
          size_bucket: null,
        };
        const fieldName = fieldMap[criterion];
        if (fieldName) {
            const input = form.querySelector(`[name="${fieldName}"]`);
            if (input) {
                const val = input.value.trim();
                if (val.startsWith("regex:(") && val.endsWith(")")) {
                    selectedValues = val.substring(7, val.length - 1).split("|");
                } else if (val) {
                    selectedValues = [val];
                }
            }
        }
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
        if (selectedValues.includes(bucket.value)) {
            li.classList.add("is-selected");
        }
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
      subject: "cond_subject",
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
    
    // Multi-select logic (OR)
    const currentValue = input.value.trim();
    let values = [];
    
    if (currentValue.startsWith("regex:(") && currentValue.endsWith(")")) {
        // Parse existing regex group: regex:(a|b|c)
        const inner = currentValue.substring(7, currentValue.length - 1);
        values = inner.split("|");
    } else if (currentValue) {
        // Single value or manual regex
        if (currentValue.startsWith("regex:")) {
             // User typed complex regex manually, assume overwrite
             input.value = bucket.value; 
             schedulePreview();
             return;
        } else {
            values = [currentValue];
        }
    }
    
    // Toggle value
    const valIndex = values.indexOf(bucket.value);
    if (valIndex >= 0) {
        values.splice(valIndex, 1);
    } else {
        values.push(bucket.value);
    }
    
    // Reconstruct input value
    if (values.length === 0) {
        input.value = "";
    } else if (values.length === 1) {
        input.value = values[0];
    } else {
        input.value = `regex:(${values.join("|")})`;
    }
    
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
    
    const fieldMap = {
      from: "cond_from",
      sender: "cond_from",
      to: "cond_to",
      recipient: "cond_to",
      subject: "cond_subject",
      has_label: "cond_label",
      size_bucket: null,
    };
    
    const fieldName = fieldMap[criterion];
    let filteredConditions = conditions;
    
    if (fieldName) {
        const entry = conditionMap.find(e => e.name === fieldName);
        if (entry) {
            filteredConditions = conditions.filter(c => c.type !== entry.type);
        }
    }

    fetch("/api/pie_breakdown", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ conditions: filteredConditions, criterion }),
    })
      .then((res) => res.json())
      .then((data) => {
        const buckets = (data.buckets || []).map((bucket, index) => ({
          ...bucket,
          color: getColor(index),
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

  // AI Creator Logic
  const aiPrompt = document.getElementById("ai-prompt");
  const aiApiKeyInput = document.getElementById("ai-api-key");
  const aiGenerateBtn = document.getElementById("ai-generate-btn");
  const aiResults = document.getElementById("ai-results");
  const aiSuggestionsBody = document.getElementById("ai-suggestions-body");
  const aiAddSelectedBtn = document.getElementById("ai-add-selected-btn");
  const aiLoading = document.getElementById("ai-loading");
  const aiError = document.getElementById("ai-error");
  const aiMetricSelect = document.getElementById("ai-metric-select");

  let currentSuggestions = [];

  if (aiGenerateBtn) {
    aiGenerateBtn.addEventListener("click", () => {
      const prompt = aiPrompt.value.trim();
      const apiKey = aiApiKeyInput ? aiApiKeyInput.value.trim() : null;
      
      if (!prompt) return;

      aiLoading.style.display = "block";
      aiResults.style.display = "none";
      aiError.style.display = "none";
      aiGenerateBtn.disabled = true;

      fetch("/api/ai_suggest", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ 
            criteria: prompt,
            api_key: apiKey
        }),
      })
        .then((res) => res.json())
        .then((data) => {
          aiLoading.style.display = "none";
          aiGenerateBtn.disabled = false;
          if (data.error) {
            aiError.textContent = data.error;
            aiError.style.display = "block";
            return;
          }
          currentSuggestions = data.suggestions || [];
          renderAiSuggestions();
          aiResults.style.display = "block";
        })
        .catch((err) => {
          aiLoading.style.display = "none";
          aiGenerateBtn.disabled = false;
          aiError.textContent = "Failed to reach server.";
          aiError.style.display = "block";
        });
    });

    if (aiMetricSelect) {
        aiMetricSelect.addEventListener("change", renderAiSuggestions);
    }

    aiAddSelectedBtn.addEventListener("click", () => {
       const selectedIndices = Array.from(document.querySelectorAll(".ai-rule-checkbox:checked"))
            .map(cb => parseInt(cb.dataset.index));
       
       if (selectedIndices.length === 0) return;

       const rulesToAdd = selectedIndices.map(idx => {
           // We only need rule definition, not the stats
           return currentSuggestions[idx].rule; 
       });

       // We need to add rules one by one or in batch. 
       // Existing backend /rules endpoint adds one rule via FORM.
       // It's better to add a bulk endpoint or just loop fetch calls.
       // Let's loop fetch calls to existing /rules form endpoint? No, that expects form data.
       // We should probably add a JSON endpoint for adding rules or just populate the form?
       // Populating the form only works for 1 rule. The user wants to add "selected rules" (plural).
       // So I should modify the backend to accept JSON for adding a rule, or add a new endpoint.
       // For now, let's just create a new endpoint /api/rules/add_batch or modify POST /rules to accept JSON.
       // Actually, I can't modify backend in this specific file change. 
       // I'll assume I can add a loop of requests to a new JSON endpoint I'll add next.
       
       fetch("/api/rules/batch_add", {
           method: "POST",
           headers: { "Content-Type": "application/json" },
           body: JSON.stringify({ rules: rulesToAdd })
       }).then(res => {
           if (res.ok) {
               window.location.reload();
           } else {
               alert("Failed to add rules");
           }
       });
    });
  }

  function renderAiSuggestions() {
      aiSuggestionsBody.innerHTML = "";
      const metric = aiMetricSelect ? aiMetricSelect.value : "count";
      
      currentSuggestions.forEach((item, index) => {
          const rule = item.rule;
          const stats = item.stats;
          
          const tr = document.createElement("tr");
          
          let impactText = "";
          if (metric === "bytes") {
              impactText = formatSize(stats.bytes);
          } else if (metric === "percent") {
              impactText = stats.percent.toFixed(1) + "%";
          } else {
              impactText = stats.count + " emails";
          }

          // Format conditions/actions for display
          const conditionsStr = Object.entries(rule.conditions)
            .map(([k, v]) => `${k}: ${v}`).join(", ");
          const actionsStr = rule.actions
            .map(a => a.value ? `${a.type}: ${a.value}` : a.type).join(", ");

          tr.innerHTML = `
            <td><input type="checkbox" class="ai-rule-checkbox" data-index="${index}"></td>
            <td><strong>${rule.name}</strong></td>
            <td>
                <div style="font-size: 0.85em; color: #555;">When: ${conditionsStr}</div>
                <div style="font-size: 0.85em; color: #1f6f5c;">Do: ${actionsStr}</div>
            </td>
            <td>${impactText}</td>
          `;
          aiSuggestionsBody.appendChild(tr);
      });
  }

  // Edit Rule Logic
  const editButtons = document.querySelectorAll(".rule-edit-btn");
  const editIndexInput = document.getElementById("edit-rule-index");
  const formSubmitBtn = form.querySelector("button[type=submit]");

  editButtons.forEach(btn => {
      btn.addEventListener("click", () => {
          const ruleData = JSON.parse(btn.dataset.rule);
          const index = btn.dataset.index;
          
          // Reset form first
          form.reset();
          
          // Set Edit Mode
          if (editIndexInput) editIndexInput.value = index;
          if (formSubmitBtn) formSubmitBtn.textContent = "Update Rule";
          
          // Populate Name
          const nameInput = form.querySelector('input[name="rule_name"]');
          if (nameInput) nameInput.value = ruleData.name;
          
          // Populate Conditions
          const condMap = {
              "from": "cond_from",
              "subject": "cond_subject",
              "to": "cond_to",
              "body_contains": "cond_body",
              "has_label": "cond_label",
              "exclude_label": "cond_exclude",
              "mailbox": "cond_mailbox",
              "size_min": "cond_size_min",
              "size_max": "cond_size_max"
          };
          
          Object.entries(ruleData.conditions).forEach(([key, val]) => {
              const fieldName = condMap[key];
              if (fieldName) {
                  const input = form.querySelector(`[name="${fieldName}"]`);
                  if (input) {
                      if (key === "size_min" || key === "size_max") {
                          input.value = Math.round(val / 1024); // Convert bytes to KB
                      } else {
                          input.value = val;
                      }
                  }
              }
          });
          
          // Populate Actions
          // Clear checkboxes
          form.querySelectorAll('input[type="checkbox"]').forEach(cb => cb.checked = false);
          
          // Handle labels special case
          let labels = [];
          ruleData.actions.forEach(action => {
              if (action.type === "label") {
                  labels.push(action.value);
              } else {
                  const cbName = `action_${action.type === "mark_read" ? "read" : (action.type === "delete" ? "delete" : action.type)}`;
                  const cb = form.querySelector(`[name="${cbName}"]`);
                  if (cb) cb.checked = true;
              }
          });
          
          if (labelsInput) {
              labelsInput.value = labels.join(", ");
              renderLabelChips();
          }
          
          // Refresh UI
          schedulePreview();
          form.scrollIntoView({ behavior: "smooth" });
      });
  });
  
  if (clearButton) {
      // Enhance clear button to reset edit mode
      const originalClear = clearButton.onclick;
      clearButton.addEventListener("click", () => {
          if (editIndexInput) editIndexInput.value = "-1";
          if (formSubmitBtn) formSubmitBtn.textContent = "Save rule";
      });
  }

})();

