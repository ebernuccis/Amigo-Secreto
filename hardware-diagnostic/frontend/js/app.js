/**
 * Hardware Diagnostic — main application logic.
 */

(function () {
  "use strict";

  // ── State ───────────────────────────────────────────────────────────────
  let snapshot   = null;
  let analysis   = null;
  let thermalInterval = null;

  // ── DOM refs ────────────────────────────────────────────────────────────
  const btnScan     = document.getElementById("btn-scan");
  const btnExport   = document.getElementById("btn-export");
  const btnAnalyze  = document.getElementById("btn-analyze");
  const spinner     = document.getElementById("scan-spinner");
  const alertBanner = document.getElementById("alert-banner");
  const footerStatus= document.getElementById("footer-status");
  const footerSync  = document.getElementById("footer-sync");

  // ── Tab navigation ───────────────────────────────────────────────────────
  document.querySelectorAll(".tab-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
      document.querySelectorAll(".tab-content").forEach(s => s.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("tab-" + target).classList.add("active");
    });
  });

  // ── Scan ─────────────────────────────────────────────────────────────────
  btnScan.addEventListener("click", runScan);

  async function runScan() {
    setLoading(true);
    setStatus("Escaneando hardware…");
    hideAlert();

    try {
      snapshot = await Api.snapshot();
      renderDashboard(snapshot);
      startThermalPolling();
      setStatus(`Escaneo completado — ${new Date().toLocaleTimeString()}`);
    } catch (err) {
      showAlert("Error al escanear: " + err.message);
      setStatus("Error durante el escaneo.");
    } finally {
      setLoading(false);
    }
  }

  // ── Analyze ──────────────────────────────────────────────────────────────
  btnAnalyze.addEventListener("click", runAnalysis);

  async function runAnalysis() {
    if (!snapshot) {
      showAlert("Primero ejecuta el escaneo (botón 'Escanear').");
      return;
    }
    setStatus("Analizando cuellos de botella…");
    try {
      const budget   = parseFloat(document.getElementById("inp-budget").value) || 500;
      const useCase  = document.getElementById("sel-usecase").value;
      analysis = await Api.analyze({ budget_usd: budget, use_case: useCase });
      renderAnalysis(analysis);
      renderRecommendations(analysis.recommendations);
      setStatus("Análisis completado.");
    } catch (err) {
      showAlert("Error en el análisis: " + err.message);
    }
  }

  // ── Export ───────────────────────────────────────────────────────────────
  btnExport.addEventListener("click", () => {
    window.open(Api.exportUrl("html"), "_blank");
  });

  // ── Render: Dashboard ────────────────────────────────────────────────────
  function renderDashboard(snap) {
    const cpu = snap.cpu || {};
    const gpu = (snap.gpu || [{}])[0] || {};
    const ram = snap.ram || {};
    const storage = (snap.storage || [{}])[0] || {};
    const thermals = snap.thermals || {};
    const mobo = snap.motherboard || {};

    // CPU card
    setText("cpu-model", shortModel(cpu.model));
    setText("cpu-usage", fmt1(cpu.usage_percent) + "%");
    setTemp("cpu-temp", thermals.cpu_temp_c);

    // GPU card
    setText("gpu-model", shortModel(gpu.model));
    setText("gpu-usage", fmt1(gpu.gpu_usage_pct) + "%");
    setTemp("gpu-temp", (thermals.gpu_temps_c || [])[0]);

    // RAM card
    const ramLabel = `${ram.total_gb}GB ${ram.ddr_type || ""} ${ram.speed_mhz ? ram.speed_mhz + "MHz" : ""}`.trim();
    setText("ram-info", ramLabel);
    setText("ram-usage", fmt1(ram.usage_percent) + "%");

    // Storage card
    const stype = (storage.storage_type || "").replace("_", " ").replace("NVMe", "NVMe ");
    setText("storage-type", stype || storage.model || "—");
    const healthEl = document.getElementById("storage-health");
    const health = storage.health_status || "Unknown";
    healthEl.textContent = health;
    healthEl.className = health === "OK" ? "temp-ok" : health === "Warning" ? "temp-warn" : "temp-crit";

    // Thermal alerts
    if (thermals.status === "Critical") {
      showAlert("⚠️ TEMPERATURA CRÍTICA: " + thermals.warnings.join(" | "));
    } else if (thermals.status === "Warning") {
      showAlert("⚠️ Temperatura alta: " + thermals.warnings.join(" | "), "warn");
    } else {
      hideAlert();
    }

    // Usage chart (no PI yet — will update after analysis)
    renderUsageChart(
      cpu.usage_percent || 0,
      ram.usage_percent || 0,
      gpu.gpu_usage_pct || 0,
    );

    // Component detail tab
    renderComponentDetails(snap);
  }

  // ── Render: Analysis ─────────────────────────────────────────────────────
  function renderAnalysis(data) {
    const bn = data.bottleneck || {};
    const pi = bn.performance_index || {};
    const bkScores = bn.all_bottleneck_scores || {};
    const pairs = bn.pairs_analyzed || [];

    // Update PI badge on cards
    updatePIBadge("cpu", pi.CPU);
    updatePIBadge("gpu", pi.GPU);
    updatePIBadge("ram", pi.RAM);
    updatePIBadge("storage", pi.Storage);

    // PI chart
    renderPIChart(pi);

    // Bottleneck banner
    const bnBanner = document.getElementById("bottleneck-banner");
    const bnSummary = document.getElementById("bn-summary");
    bnSummary.textContent = bn.summary || "—";
    const bkVal = bn.bottleneck_score || 0;
    bnBanner.className = "bottleneck-banner " + (bkVal >= 60 ? "bn-crit" : bkVal >= 30 ? "bn-warn" : "");

    // Pair cards
    const pairGrid = document.getElementById("pair-analysis");
    pairGrid.innerHTML = "";
    pairs.forEach(pair => {
      pairGrid.appendChild(buildPairCard(pair));
    });

    // BN chart
    renderBottleneckChart(bkScores);
    document.getElementById("bn-chart-container").style.display = "block";
  }

  // ── Render: Recommendations ───────────────────────────────────────────────
  function renderRecommendations(data) {
    const recs = (data || {}).recommendations || [];
    const list = document.getElementById("rec-list");
    list.innerHTML = "";

    if (!recs.length) {
      list.innerHTML = '<p class="comp-placeholder">No hay recomendaciones disponibles.</p>';
      return;
    }

    recs.forEach(rec => list.appendChild(buildRecCard(rec)));

    // Compare chart
    const withScores = recs.filter(r => r.before_score || r.after_score);
    if (withScores.length) {
      renderCompareChart(withScores);
      document.getElementById("compare-chart-container").style.display = "block";
    }
  }

  // ── Render: Component Detail Tab ──────────────────────────────────────────
  function renderComponentDetails(snap) {
    const grid = document.getElementById("component-detail-grid");
    grid.innerHTML = "";

    const cpu  = snap.cpu || {};
    const mobo = snap.motherboard || {};
    const ram  = snap.ram || {};
    const gpu  = (snap.gpu || [{}])[0] || {};
    const storage = (snap.storage || [{}])[0] || {};
    const thermals = snap.thermals || {};

    grid.appendChild(buildDetailCard("🧠 Procesador (CPU)", [
      ["Modelo",      cpu.model],
      ["Socket",      cpu.socket],
      ["Generación",  cpu.generation],
      ["Núcleos",     `${cpu.cores_physical} físicos / ${cpu.cores_logical} lógicos`],
      ["Frecuencia",  `${cpu.base_clock_ghz}–${cpu.boost_clock_ghz} GHz`],
      ["Actual",      `${cpu.current_freq_ghz} GHz`],
      ["TDP",         cpu.tdp_watts ? `${cpu.tdp_watts}W` : "—"],
      ["Caché L3",    cpu.l3_cache_mb ? `${cpu.l3_cache_mb} MB` : "—"],
    ]));

    grid.appendChild(buildDetailCard("🎮 Tarjeta Gráfica (GPU)", [
      ["Modelo",      gpu.model],
      ["Marca",       gpu.brand],
      ["VRAM",        gpu.vram_gb ? `${gpu.vram_gb}GB ${gpu.vram_type || ""}` : "—"],
      ["Driver",      gpu.driver_version || "—"],
      ["Temperatura", thermals.gpu_temps_c?.length ? `${thermals.gpu_temps_c[0]}°C` : "—"],
      ["Uso GPU",     `${fmt1(gpu.gpu_usage_pct)}%`],
    ]));

    grid.appendChild(buildDetailCard("💾 Memoria RAM", [
      ["Total",       `${ram.total_gb} GB`],
      ["Tipo",        ram.ddr_type || "—"],
      ["Velocidad",   ram.speed_mhz ? `${ram.speed_mhz} MHz` : "—"],
      ["Módulos",     ram.total_modules || "—"],
      ["Dual Channel",ram.dual_channel ? "Sí" : "No"],
      ["En uso",      `${ram.used_gb} GB (${fmt1(ram.usage_percent)}%)`],
    ]));

    const mods = (ram.modules || []).map((m, i) =>
      [`Slot ${i+1}`, m.capacity_gb ? `${m.capacity_gb}GB ${m.ddr_type} ${m.speed_mhz}MHz` : "Vacío"]
    );
    if (mods.length) {
      grid.appendChild(buildDetailCard("💾 Módulos RAM", mods));
    }

    grid.appendChild(buildDetailCard("💿 Almacenamiento", [
      ["Modelo",      storage.model || "—"],
      ["Tipo",        (storage.storage_type || "").replace("_", " ")],
      ["Capacidad",   storage.capacity_gb ? `${storage.capacity_gb} GB` : "—"],
      ["Usado",       storage.used_gb ? `${storage.used_gb} GB (${storage.usage_percent}%)` : "—"],
      ["Salud SMART", storage.health_status || "Desconocido"],
      ["Temperatura", storage.temperature_c ? `${storage.temperature_c}°C` : "—"],
      ["Horas de uso",storage.power_on_hours ? `${storage.power_on_hours}h` : "—"],
    ]));

    grid.appendChild(buildDetailCard("🔲 Placa Base", [
      ["Marca",       mobo.brand || "—"],
      ["Modelo",      mobo.model || "—"],
      ["Chipset",     mobo.chipset || "—"],
      ["Socket",      mobo.socket || "—"],
      ["BIOS",        mobo.bios_version || "—"],
      ["Max RAM",     mobo.max_ram_gb ? `${mobo.max_ram_gb} GB` : "—"],
    ]));

    grid.appendChild(buildDetailCard("🌡️ Temperaturas y Ventiladores", [
      ["CPU (máx)",   thermals.cpu_temp_c ? `${thermals.cpu_temp_c}°C` : "—"],
      ["CPU (prom)",  thermals.cpu_avg_temp_c ? `${thermals.cpu_avg_temp_c}°C` : "—"],
      ["GPU",         (thermals.gpu_temps_c || []).map(t => `${t}°C`).join(", ") || "—"],
      ...(thermals.fans || []).map(f => [f.label, `${f.speed_rpm} RPM`]),
      ["Estado",      thermals.status || "—"],
    ]));
  }

  // ── Builders ──────────────────────────────────────────────────────────────

  function buildDetailCard(title, rows) {
    const card = el("div", "comp-detail-card");
    card.appendChild(el("h4", null, title));
    rows.forEach(([key, val]) => {
      const row = el("div", "comp-row");
      row.appendChild(el("span", "key", key));
      row.appendChild(el("span", "val", val != null && val !== "" ? String(val) : "—"));
      card.appendChild(row);
    });
    return card;
  }

  function buildPairCard(pair) {
    const card = el("div", "pair-card");
    card.appendChild(el("div", "pair-title", `${pair.component_a} ↔ ${pair.component_b}`));

    [["component_a", "pi_a"], ["component_b", "pi_b"]].forEach(([comp, piKey]) => {
      const pi = pair[piKey] || 0;
      const wrap = el("div", "pair-bar-wrap");
      wrap.appendChild(el("span", "pair-label", pair[comp]));
      const barWrap = el("div", "pair-bar");
      const fill = el("div", "pair-fill " + fillClass(pi));
      fill.style.width = pi + "%";
      barWrap.appendChild(fill);
      wrap.appendChild(barWrap);
      wrap.appendChild(el("span", "pair-score", Math.round(pi)));
      card.appendChild(wrap);
    });

    const delta = el("div", "pair-delta");
    delta.textContent = `Δ ${pair.delta?.toFixed(1) || 0} pts — cuello: ${pair.bottleneck_side}`;
    card.appendChild(delta);
    return card;
  }

  function buildRecCard(rec) {
    const card = el("div", "rec-card" + (rec.is_critical ? " rec-critical" : ""));

    const priority = el("div", "rec-priority" + (rec.is_critical ? " crit-badge" : ""));
    priority.textContent = rec.priority;
    card.appendChild(priority);

    const body = el("div", "rec-body");
    body.appendChild(el("div", "rec-category", (rec.category || "").replace(/_/g, " ")));
    body.appendChild(el("div", "rec-title", rec.suggested_component || "—"));
    body.appendChild(el("div", "rec-justification", rec.justification || ""));
    if (rec.alternatives?.length) {
      body.appendChild(el("div", "rec-alts", "Alternativas: " +
        rec.alternatives.map(a => `${a.model} ($${a.cost_usd})`).join(" / ")));
    }
    card.appendChild(body);

    const metrics = el("div", "rec-metrics");
    metrics.appendChild(el("div", "rec-gain", `+${Math.round(rec.performance_gain_pct || 0)}%`));
    metrics.appendChild(el("div", "rec-cost", `$${(rec.estimated_cost_usd || 0).toFixed(0)} USD`));
    metrics.appendChild(el("div", "rec-cb", `CB: ${(rec.cost_benefit_ratio || 0).toFixed(1)}`));
    card.appendChild(metrics);

    return card;
  }

  // ── Thermal polling ───────────────────────────────────────────────────────
  function startThermalPolling() {
    if (thermalInterval) clearInterval(thermalInterval);
    thermalInterval = setInterval(async () => {
      try {
        const t = await Api.thermals();
        setTemp("cpu-temp", t.cpu_temp_c);
        if ((t.gpu_temps_c || []).length) setTemp("gpu-temp", t.gpu_temps_c[0]);
      } catch (_) { /* silent */ }
    }, 5000);
  }

  // ── Helpers ───────────────────────────────────────────────────────────────

  function el(tag, className, text) {
    const e = document.createElement(tag);
    if (className) e.className = className;
    if (text !== undefined && text !== null) e.textContent = String(text);
    return e;
  }

  function setText(id, text) {
    const e = document.getElementById(id);
    if (e) e.textContent = text != null ? String(text) : "—";
  }

  function updatePIBadge(comp, val) {
    const e = document.getElementById(`pi-${comp}`);
    if (e) e.textContent = val != null ? Math.round(val) : "—";
  }

  function setTemp(id, temp) {
    const e = document.getElementById(id);
    if (!e) return;
    if (temp == null) { e.textContent = "—"; return; }
    e.textContent = `${temp}°C`;
    e.className = "temp-val " + (temp >= 90 ? "temp-crit" : temp >= 75 ? "temp-warn" : "temp-ok");
  }

  function showAlert(msg, type = "crit") {
    alertBanner.textContent = msg;
    alertBanner.className   = "alert-banner";
    alertBanner.style.background = type === "warn" ? "var(--warn)" : "var(--crit)";
    alertBanner.classList.remove("hidden");
  }

  function hideAlert() {
    alertBanner.classList.add("hidden");
  }

  function setLoading(on) {
    btnScan.disabled = on;
    spinner.classList.toggle("hidden", !on);
  }

  function setStatus(msg) {
    footerStatus.textContent = msg;
  }

  function shortModel(model) {
    if (!model) return "—";
    return model.length > 36 ? model.slice(0, 34) + "…" : model;
  }

  function fmt1(n) {
    return n != null ? Number(n).toFixed(1) : "0.0";
  }

  function fillClass(pi) {
    if (pi >= 70) return "fill-ok";
    if (pi >= 40) return "fill-mid";
    if (pi >= 20) return "fill-warn";
    return "fill-crit";
  }

  // ── Init ──────────────────────────────────────────────────────────────────
  Api.syncStatus().then(s => {
    if (s.last_price_sync) {
      footerSync.textContent = `Precios sync: ${new Date(s.last_price_sync).toLocaleDateString()}`;
    }
  }).catch(() => {});

})();
