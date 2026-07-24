(() => {
  const $ = (id) => document.getElementById(id);
  const select = $("dossier-select");
  const jsonBox = $("dossier-json");
  const fileInput = $("dossier-file");
  const runBtn = $("run-btn");
  const zipBtn = $("zip-btn");
  const status = $("status");
  const results = $("results");
  const draftView = $("draft-view");
  const gtCompare = $("gt-compare");
  const iterPreset = $("iter-preset");

  let lastPayload = null;
  let activeTab = "memo";
  let selectedDossierId = null;

  function setStatus(msg, isError = false) {
    status.textContent = msg;
    status.classList.toggle("error", isError);
  }

  function money(n) {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: 0,
    }).format(n);
  }

  function buildBody() {
    const dossier = JSON.parse(jsonBox.value);
    return {
      dossier,
      dossier_id: selectedDossierId || undefined,
      seed: Number($("seed").value) || 42,
      n_iterations: Number(iterPreset.value) || 10000,
    };
  }

  async function loadCatalog() {
    const res = await fetch("/api/dossiers");
    if (!res.ok) throw new Error("Could not load dossier catalog");
    const data = await res.json();
    for (const d of data.dossiers) {
      const opt = document.createElement("option");
      opt.value = d.id;
      const gt = d.ground_truth ? ` · GT ${d.ground_truth}` : "";
      opt.textContent = `${d.label}${gt}`;
      select.appendChild(opt);
    }
  }

  select.addEventListener("change", async () => {
    const id = select.value;
    selectedDossierId = id || null;
    if (!id) return;
    setStatus(`Loading ${id}…`);
    try {
      const res = await fetch(`/api/dossiers/${encodeURIComponent(id)}`);
      if (!res.ok) throw new Error(await res.text());
      const dossier = await res.json();
      jsonBox.value = JSON.stringify(dossier, null, 2);
      fileInput.value = "";
      setStatus(`Loaded ${id}`);
    } catch (err) {
      setStatus(String(err.message || err), true);
    }
  });

  fileInput.addEventListener("change", async () => {
    const file = fileInput.files && fileInput.files[0];
    if (!file) return;
    try {
      const text = await file.text();
      JSON.parse(text); // validate
      jsonBox.value = text;
      selectedDossierId = null;
      select.value = "";
      setStatus(`Loaded file ${file.name}`);
    } catch (err) {
      setStatus(`Upload failed: ${err.message || err}`, true);
    }
  });

  jsonBox.addEventListener("input", () => {
    // Manual edits detach from the sample id unless select still matches intent;
    // keep selectedDossierId so GT compare still works when user only tweaks facts.
  });

  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => {
        t.classList.toggle("active", t === tab);
        t.setAttribute("aria-selected", t === tab ? "true" : "false");
      });
      activeTab = tab.dataset.tab;
      if (lastPayload) showDraft(lastPayload);
    });
  });

  function showDraft(payload) {
    const map = {
      memo: payload.memo_md,
      item105: payload.item_105_md,
      item801: payload.item_801_md,
    };
    draftView.textContent = map[activeTab] || "";
  }

  function renderGt(payload) {
    if (!payload.ground_truth) {
      gtCompare.hidden = true;
      gtCompare.textContent = "";
      return;
    }
    gtCompare.hidden = false;
    const match = payload.matches_ground_truth;
    gtCompare.className = `gt-compare ${match ? "match" : "miss"}`;
    gtCompare.innerHTML = match
      ? `<strong>Corpus match.</strong> Engine and ground truth both <span>${payload.ground_truth_label}</span>.`
      : `<strong>Corpus miss.</strong> Engine <span>${payload.verdict_label}</span> · ground truth <span>${payload.ground_truth_label}</span>.`;
  }

  function renderResults(payload) {
    lastPayload = payload;
    results.hidden = false;
    zipBtn.disabled = false;
    $("entity-line").textContent = `${payload.entity_name} · ${payload.ticker} · ${payload.incident_id}`;
    $("results-heading").textContent = "Determination";
    const badge = $("verdict-badge");
    badge.textContent = payload.verdict_label;
    badge.className = `verdict-badge ${payload.verdict}`;
    $("verdict-phrase").textContent = payload.verdict_phrase;
    renderGt(payload);

    const metrics = [
      ["Composite", payload.composite.toFixed(3)],
      ["Quant / Qual", `${payload.quant_subscore.toFixed(3)} / ${payload.qual_subscore.toFixed(3)}`],
      ["P(material)", payload.p_material_pct],
      ["MC band", `[${payload.composite_mc_band[0].toFixed(3)}, ${payload.composite_mc_band[1].toFixed(3)}]`],
      ["ALE", money(payload.ale)],
      ["P50", money(payload.p50)],
      ["VaR95", money(payload.var95)],
      ["Seed / iters", `${payload.fair_seed} / ${payload.n_iterations.toLocaleString()}`],
    ];
    $("metric-grid").innerHTML = metrics
      .map(
        ([k, v]) =>
          `<div class="metric"><dl><dt>${k}</dt><dd>${v}</dd></dl></div>`
      )
      .join("");

    if (payload.ops_support_floor_applied) {
      setStatus("Operational independent-support floor is binding on this matter.");
    } else if (payload.qual_support_floor_applied) {
      setStatus("Qualitative independent-support floor is binding on this matter.");
    } else {
      setStatus(`Rendered under ${payload.rubric_name}.`);
    }
    showDraft(payload);
    results.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  runBtn.addEventListener("click", async () => {
    let body;
    try {
      body = buildBody();
    } catch {
      setStatus("Dossier JSON is not valid JSON.", true);
      return;
    }

    runBtn.disabled = true;
    setStatus("Running FAIR Monte Carlo and rubric…");
    try {
      const res = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) {
        const detail = data.detail;
        throw new Error(
          typeof detail === "string" ? detail : JSON.stringify(detail) || res.statusText
        );
      }
      renderResults(data);
    } catch (err) {
      setStatus(String(err.message || err), true);
    } finally {
      runBtn.disabled = false;
    }
  });

  zipBtn.addEventListener("click", async () => {
    let body;
    try {
      body = buildBody();
    } catch {
      setStatus("Dossier JSON is not valid JSON.", true);
      return;
    }
    zipBtn.disabled = true;
    setStatus("Building drafts ZIP…");
    try {
      const res = await fetch("/api/run/zip", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || res.statusText);
      }
      const blob = await res.blob();
      const cd = res.headers.get("Content-Disposition") || "";
      const match = /filename="([^"]+)"/.exec(cd);
      const name = match ? match[1] : "materiality-drafts.zip";
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      a.click();
      URL.revokeObjectURL(url);
      setStatus(`Downloaded ${name}`);
    } catch (err) {
      setStatus(String(err.message || err), true);
    } finally {
      zipBtn.disabled = false;
    }
  });

  loadCatalog().catch((err) => setStatus(String(err.message || err), true));
})();
