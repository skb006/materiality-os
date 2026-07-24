(() => {
  const $ = (id) => document.getElementById(id);
  const select = $("dossier-select");
  const jsonBox = $("dossier-json");
  const runBtn = $("run-btn");
  const status = $("status");
  const results = $("results");
  const draftView = $("draft-view");

  let lastPayload = null;
  let activeTab = "memo";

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
    if (!id) return;
    setStatus(`Loading ${id}…`);
    try {
      const res = await fetch(`/api/dossiers/${encodeURIComponent(id)}`);
      if (!res.ok) throw new Error(await res.text());
      const dossier = await res.json();
      jsonBox.value = JSON.stringify(dossier, null, 2);
      setStatus(`Loaded ${id}`);
    } catch (err) {
      setStatus(String(err.message || err), true);
    }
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

  function renderResults(payload) {
    lastPayload = payload;
    results.hidden = false;
    $("entity-line").textContent = `${payload.entity_name} · ${payload.ticker} · ${payload.incident_id}`;
    $("results-heading").textContent = "Determination";
    const badge = $("verdict-badge");
    badge.textContent = payload.verdict_label;
    badge.className = `verdict-badge ${payload.verdict}`;
    $("verdict-phrase").textContent = payload.verdict_phrase;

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

    if (payload.qual_support_floor_applied) {
      setStatus("Qualitative independent-support floor is binding on this matter.");
    } else {
      setStatus(`Rendered under ${payload.rubric_name}.`);
    }
    showDraft(payload);
    results.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  runBtn.addEventListener("click", async () => {
    let dossier;
    try {
      dossier = JSON.parse(jsonBox.value);
    } catch {
      setStatus("Dossier JSON is not valid JSON.", true);
      return;
    }

    const body = {
      dossier,
      seed: Number($("seed").value) || 42,
      n_iterations: Number($("iterations").value) || 10000,
    };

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
        throw new Error(data.detail || res.statusText);
      }
      renderResults(data);
    } catch (err) {
      setStatus(String(err.message || err), true);
    } finally {
      runBtn.disabled = false;
    }
  });

  loadCatalog().catch((err) => setStatus(String(err.message || err), true));
})();
