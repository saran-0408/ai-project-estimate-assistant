/* AI Project Estimation Assistant — front-end behaviour */
(function () {
  "use strict";

  const PURPLE = "#7c3aed", PURPLE_LIGHT = "#c4b5fd", PURPLE_MID = "#a78bfa",
        GREEN = "#16a34a", AMBER = "#f59e0b", RED = "#dc2626";

  if (window.Chart) {
    Chart.defaults.font.family = '"Plus Jakarta Sans", system-ui, sans-serif';
    Chart.defaults.color = "#6b6585";
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
  }

  const readJSON = (id) => {
    const el = document.getElementById(id);
    try { return el ? JSON.parse(el.textContent) : null; } catch (e) { return null; }
  };
  const fmt = (n, d = 1) => Number(n).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });

  /* ---------------- Layout ---------------- */
  function initSidebar() {
    const sb = document.getElementById("sidebar"), bd = document.getElementById("sidebarBackdrop"),
          btn = document.getElementById("sidebarToggle");
    if (!sb || !btn) return;
    const toggle = (open) => { sb.classList.toggle("open", open); bd.classList.toggle("show", open); };
    btn.addEventListener("click", () => toggle(!sb.classList.contains("open")));
    bd.addEventListener("click", () => toggle(false));
  }

  function initAlerts() {
    document.querySelectorAll(".flash-stack .alert-success, .flash-stack .alert-info").forEach((el) => {
      setTimeout(() => { if (window.bootstrap) bootstrap.Alert.getOrCreateInstance(el).close(); }, 5000);
    });
  }

  /* ---------------- Forms ---------------- */
  function initValidation() {
    document.querySelectorAll("form.needs-validation").forEach((form) => {
      form.addEventListener("submit", (e) => {
        if (!form.checkValidity()) {
          e.preventDefault(); e.stopPropagation();
          const first = form.querySelector(":invalid");
          if (first) first.focus();
        } else {
          const btn = form.querySelector("#submitBtn");
          if (btn) { btn.disabled = true; btn.querySelector(".spinner-border")?.classList.remove("d-none"); }
        }
        form.classList.add("was-validated");
      });
      // Clear server-side error state when the user edits a field.
      form.querySelectorAll(".is-invalid").forEach((el) => el.addEventListener("input", () => {
        el.classList.remove("is-invalid");
        const fb = el.closest("div")?.parentElement?.querySelector(".invalid-feedback.d-block");
        if (fb) fb.remove();
      }, { once: true }));
    });
  }

  function initDeleteButtons() {
    const modalEl = document.getElementById("confirmDeleteModal");
    if (!modalEl || !window.bootstrap) return;
    const modal = new bootstrap.Modal(modalEl);
    document.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-delete-url]");
      if (!btn) return;
      e.preventDefault();
      document.getElementById("confirmDeleteForm").action = btn.dataset.deleteUrl;
      document.getElementById("confirmDeleteNext").value = btn.dataset.deleteNext || "";
      document.getElementById("confirmDeleteText").textContent =
        `"${btn.dataset.deleteName}" and all of its estimation results will be permanently removed.`;
      modal.show();
    });
  }

  /* ---------------- Live preview on the input form ---------------- */
  function initPreview() {
    const form = document.getElementById("projectForm");
    if (!form) return;
    const url = form.dataset.previewUrl, csrf = form.dataset.csrf;
    const status = document.getElementById("previewStatus");
    const empty = document.getElementById("previewBody"), box = document.getElementById("previewResult");
    let timer = null, seq = 0;

    const required = ["kloc", "complexity", "project_type", "team_experience", "developer_count", "hourly_rate", "tech_stack", "cocomo_mode", "estimation_basis"];
    const ready = () => required.every((n) => form.elements[n] && form.elements[n].value !== "" && form.elements[n].checkValidity());

    async function run() {
      if (!ready()) { empty.classList.remove("d-none"); box.classList.add("d-none"); status.textContent = "Waiting"; return; }
      const payload = Object.fromEntries(new FormData(form).entries());
      payload._csrf = csrf;
      const my = ++seq;
      status.textContent = "Calculating…";
      try {
        const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
        const data = await res.json();
        if (my !== seq) return;
        if (!data.ok) { status.textContent = "Check inputs"; return; }
        document.getElementById("pvFinal").textContent = fmt(data.final_effort);
        document.getElementById("pvMode").textContent = data.mode;
        document.getElementById("pvCocomo").textContent = fmt(data.cocomo_effort) + " PM";
        document.getElementById("pvMl").textContent = fmt(data.ml_effort) + " PM";
        document.getElementById("pvMonths").textContent = fmt(data.months) + " months";
        document.getElementById("pvTeam").textContent = data.team + " developers";
        document.getElementById("pvCost").textContent = data.total_cost;
        document.getElementById("pvRisk").innerHTML = `<span class="badge risk-${data.risk.toLowerCase()}">${data.risk}</span>`;
        empty.classList.add("d-none"); box.classList.remove("d-none");
        status.textContent = "Up to date";
      } catch (e) {
        status.textContent = "Offline";
      }
    }
    form.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, 350); });
    form.addEventListener("change", () => { clearTimeout(timer); timer = setTimeout(run, 150); });
    form.addEventListener("reset", () => setTimeout(run, 0));
    run();

    const sampleBtn = document.getElementById("fillSample");
    if (sampleBtn) sampleBtn.addEventListener("click", () => {
      const sample = {
        name: "Customer Support Portal", kloc: 28, project_type: "Web Application", complexity: "Medium",
        description: "Ticketing, live chat and knowledge base for customers.",
        team_experience: "Medium", developer_count: 5, tech_stack: "Python (Django / Flask)",
        hourly_rate: 850, hours_per_month: 160, additional_expenses: 150000, contingency_percent: 12,
        cocomo_mode: "auto", estimation_basis: "combined"
      };
      Object.entries(sample).forEach(([k, v]) => { if (form.elements[k]) form.elements[k].value = v; });
      form.classList.remove("was-validated");
      run();
    });
  }

  /* ---------------- Charts ---------------- */
  function baseOpts(extra = {}) {
    return Object.assign({ responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom" } } }, extra);
  }

  function renderDashboardCharts(id) {
    const d = readJSON(id);
    if (!d || !window.Chart) return;
    const ec = document.getElementById("effortChart");
    if (ec) new Chart(ec, {
      type: "bar",
      data: { labels: d.labels.map((l) => (l.length > 18 ? l.slice(0, 17) + "…" : l)), datasets: [
        { label: "COCOMO", data: d.cocomo, backgroundColor: PURPLE, borderRadius: 8, maxBarThickness: 28 },
        { label: "ML prediction", data: d.ml, backgroundColor: PURPLE_LIGHT, borderRadius: 8, maxBarThickness: 28 }] },
      options: baseOpts({ scales: { y: { beginAtZero: true, grid: { color: "#f0ecfa" }, title: { display: true, text: "Person-months" } }, x: { grid: { display: false } } } })
    });
    const rc = document.getElementById("riskChart");
    if (rc) new Chart(rc, {
      type: "doughnut",
      data: { labels: Object.keys(d.risk), datasets: [{ data: Object.values(d.risk), backgroundColor: [GREEN, AMBER, RED], borderWidth: 0 }] },
      options: baseOpts({ cutout: "68%", plugins: { legend: { display: false } } })
    });
  }

  function renderResultCharts(id) {
    const d = readJSON(id);
    if (!d || !window.Chart) return;

    const ec = document.getElementById("effortCompareChart");
    if (ec) new Chart(ec, {
      type: "bar",
      data: { labels: d.effort.labels, datasets: [{ label: "Effort (PM)", data: d.effort.values,
        backgroundColor: [PURPLE_LIGHT, PURPLE_MID, "#8b5cf6", PURPLE], borderRadius: 10, maxBarThickness: 46 }] },
      options: baseOpts({
        plugins: { legend: { display: false }, tooltip: { callbacks: { afterLabel: (ctx) =>
          ctx.dataIndex === 2 && d.effort.ml_low != null ? `90% interval: ${fmt(d.effort.ml_low)} – ${fmt(d.effort.ml_high)} PM` : "" } } },
        scales: { y: { beginAtZero: true, grid: { color: "#f0ecfa" } }, x: { grid: { display: false }, ticks: { font: { size: 10 } } } }
      })
    });

    const cc = document.getElementById("costChart");
    if (cc) new Chart(cc, {
      type: "doughnut",
      data: { labels: d.cost.labels, datasets: [{ data: d.cost.values, backgroundColor: [PURPLE, PURPLE_LIGHT, GREEN], borderWidth: 0 }] },
      options: baseOpts({ cutout: "62%", plugins: { legend: { position: "bottom" }, tooltip: { callbacks: {
        label: (ctx) => `${ctx.label}: ${d.cost.symbol}${Math.round(ctx.raw).toLocaleString()}` } } } })
    });

    const gc = document.getElementById("ganttChart");
    if (gc) {
      const t0 = new Date(d.start).getTime(), day = 86400000;
      const ranges = d.milestones.map((m) => [(new Date(m.start) - t0) / day / 30.44, (new Date(m.end) - t0) / day / 30.44]);
      new Chart(gc, {
        type: "bar",
        data: { labels: d.milestones.map((m) => m.phase), datasets: [{ label: "Phase", data: ranges,
          backgroundColor: ["#ddd6fe", "#c4b5fd", "#a78bfa", "#8b5cf6", "#7c3aed"], borderRadius: 8, borderSkipped: false, barThickness: 22 }] },
        options: baseOpts({ indexAxis: "y",
          plugins: { legend: { display: false }, tooltip: { callbacks: { label: (ctx) => {
            const m = d.milestones[ctx.dataIndex]; return `${m.start} → ${m.end} (${fmt(m.months)} months)`; } } } },
          scales: { x: { beginAtZero: true, title: { display: true, text: "Months from start" }, grid: { color: "#f0ecfa" } }, y: { grid: { display: false } } } })
      });
    }
  }

  function renderModelChart(id) {
    const pts = readJSON(id);
    const el = document.getElementById("scatterChart");
    if (!pts || !el || !window.Chart) return;
    const max = Math.max(...pts.map((p) => Math.max(p.actual, p.ml, p.cocomo)));
    const min = Math.min(...pts.map((p) => Math.min(p.actual, p.ml, p.cocomo)));
    new Chart(el, {
      type: "scatter",
      data: { datasets: [
        { label: "ML prediction", data: pts.map((p) => ({ x: p.actual, y: p.ml })), backgroundColor: PURPLE, pointRadius: 4 },
        { label: "COCOMO", data: pts.map((p) => ({ x: p.actual, y: p.cocomo })), backgroundColor: "rgba(22,163,74,.55)", pointRadius: 3.5 },
        { label: "Perfect prediction", type: "line", data: [{ x: min, y: min }, { x: max, y: max }], borderColor: "#9ca3af", borderDash: [6, 6], pointRadius: 0, borderWidth: 1.5 }] },
      options: baseOpts({ scales: {
        x: { type: "logarithmic", title: { display: true, text: "Actual effort (PM)" }, grid: { color: "#f0ecfa" } },
        y: { type: "logarithmic", title: { display: true, text: "Predicted effort (PM)" }, grid: { color: "#f0ecfa" } } } })
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initSidebar(); initAlerts(); initValidation(); initDeleteButtons(); initPreview();
  });

  window.App = { renderDashboardCharts, renderResultCharts, renderModelChart };
})();
