/**
 * Chart.js wrappers for the Hardware Diagnostic dashboard.
 */

const COLORS = {
  cpu:     "#42a5f5",
  gpu:     "#ab47bc",
  ram:     "#26a69a",
  storage: "#ef5350",
  ok:      "#43a047",
  warn:    "#fb8c00",
  crit:    "#e53935",
};

const CHART_DEFAULTS = {
  plugins: { legend: { labels: { color: "#8b949e" } } },
  scales: {
    x: { ticks: { color: "#8b949e" }, grid: { color: "#30363d" } },
    y: { ticks: { color: "#8b949e" }, grid: { color: "#30363d" } },
  },
};

let _piChart      = null;
let _usageChart   = null;
let _bnChart      = null;
let _compareChart = null;

// ── Performance Index radar / bar ─────────────────────────────────────────

function renderPIChart(piData) {
  const ctx = document.getElementById("chart-pi");
  if (!ctx) return;
  if (_piChart) _piChart.destroy();

  const labels = Object.keys(piData);
  const values = Object.values(piData);

  _piChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [{
        label: "Performance Index (0-100)",
        data: values,
        backgroundColor: [COLORS.cpu, COLORS.gpu, COLORS.ram, COLORS.storage],
        borderRadius: 6,
      }],
    },
    options: {
      ...CHART_DEFAULTS,
      indexAxis: "y",
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: ctx => ` PI: ${ctx.parsed.x.toFixed(1)} / 100`,
          },
        },
      },
      scales: {
        x: {
          min: 0, max: 100,
          ticks: { color: "#8b949e" },
          grid: { color: "#30363d" },
        },
        y: { ticks: { color: "#e6edf3" }, grid: { display: false } },
      },
    },
  });
}

// ── Real-time resource usage doughnut ─────────────────────────────────────

function renderUsageChart(cpu_pct, ram_pct, gpu_pct) {
  const ctx = document.getElementById("chart-usage");
  if (!ctx) return;
  if (_usageChart) _usageChart.destroy();

  _usageChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: ["CPU", "RAM", "GPU"],
      datasets: [
        {
          label: "En uso (%)",
          data: [cpu_pct, ram_pct, gpu_pct],
          backgroundColor: [
            _usageColor(cpu_pct),
            _usageColor(ram_pct),
            _usageColor(gpu_pct),
          ],
          borderRadius: 6,
        },
        {
          label: "Libre (%)",
          data: [100 - cpu_pct, 100 - ram_pct, 100 - gpu_pct],
          backgroundColor: ["#21262d", "#21262d", "#21262d"],
          borderRadius: 6,
        },
      ],
    },
    options: {
      ...CHART_DEFAULTS,
      scales: {
        x: { stacked: true, ticks: { color: "#e6edf3" }, grid: { display: false } },
        y: { stacked: true, min: 0, max: 100,
             ticks: { color: "#8b949e", callback: v => v + "%" },
             grid: { color: "#30363d" } },
      },
      plugins: {
        legend: { labels: { color: "#8b949e" } },
        tooltip: {
          callbacks: { label: c => ` ${c.dataset.label}: ${c.parsed.y.toFixed(1)}%` },
        },
      },
    },
  });
}

function _usageColor(pct) {
  if (pct >= 90) return COLORS.crit;
  if (pct >= 70) return COLORS.warn;
  return COLORS.ok;
}

// ── Bottleneck scores horizontal bar ─────────────────────────────────────

function renderBottleneckChart(bnScores) {
  const ctx = document.getElementById("chart-bottleneck");
  if (!ctx) return;
  if (_bnChart) _bnChart.destroy();

  const labels = Object.keys(bnScores);
  const values = Object.values(bnScores);
  const colors = values.map(v => v >= 60 ? COLORS.crit : v >= 35 ? COLORS.warn : COLORS.ok);

  _bnChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [{
        label: "Bottleneck Score (0-100)",
        data: values,
        backgroundColor: colors,
        borderRadius: 6,
      }],
    },
    options: {
      ...CHART_DEFAULTS,
      indexAxis: "y",
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: c => ` BK Score: ${c.parsed.x.toFixed(1)} / 100`,
          },
        },
      },
      scales: {
        x: { min: 0, max: 100, ticks: { color: "#8b949e" }, grid: { color: "#30363d" } },
        y: { ticks: { color: "#e6edf3" }, grid: { display: false } },
      },
    },
  });
}

// ── Before / After comparison ─────────────────────────────────────────────

function renderCompareChart(recs) {
  const ctx = document.getElementById("chart-compare");
  if (!ctx) return;
  if (_compareChart) _compareChart.destroy();

  const labels = recs.map(r => r.category.replace("_UPGRADE", "").replace("_ADD", "+"));
  const before = recs.map(r => r.before_score || 0);
  const after  = recs.map(r => r.after_score  || 0);

  _compareChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        { label: "Actual", data: before, backgroundColor: "#42527e", borderRadius: 4 },
        { label: "Post-mejora", data: after, backgroundColor: COLORS.ok, borderRadius: 4 },
      ],
    },
    options: {
      ...CHART_DEFAULTS,
      plugins: {
        legend: { labels: { color: "#8b949e" } },
        tooltip: {
          callbacks: {
            label: c => ` PI: ${c.parsed.y.toFixed(1)} / 100`,
          },
        },
      },
      scales: {
        x: { ticks: { color: "#e6edf3" }, grid: { display: false } },
        y: { min: 0, max: 100, ticks: { color: "#8b949e" }, grid: { color: "#30363d" } },
      },
    },
  });
}
