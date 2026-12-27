/* Chart.js Analytics & Progress Charts */
window.Charts = {
  instances: {},

  destroy(id) {
    if (this.instances[id]) {
      this.instances[id].destroy();
      delete this.instances[id];
    }
  },

  _textColor() {
    return document.documentElement.getAttribute("data-theme") === "dark" ? "#DDD6FE" : "#3B3763";
  },
  _gridColor() {
    return document.documentElement.getAttribute("data-theme") === "dark"
      ? "rgba(165, 180, 252, 0.14)"
      : "rgba(109, 40, 217, 0.09)";
  },

  renderSubjectProgressBar(canvasId, subjectProgress) {
    this.destroy(canvasId);
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === "undefined") return;
    if (!subjectProgress || !subjectProgress.length) return;

    this.instances[canvasId] = new Chart(canvas, {
      type: "bar",
      data: {
        labels: subjectProgress.map((s) => s.name.length > 18 ? s.name.slice(0, 17) + "…" : s.name),
        datasets: [
          {
            label: "Topic Progress (%)",
            data: subjectProgress.map((s) => s.progress_percent),
            backgroundColor: subjectProgress.map((s) => s.color || "#6D28D9"),
            borderRadius: 10,
            maxBarThickness: 42,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: {
            beginAtZero: true,
            max: 100,
            ticks: { color: this._textColor(), callback: (v) => `${v}%` },
            grid: { color: this._gridColor() },
          },
          x: {
            ticks: { color: this._textColor() },
            grid: { display: false },
          },
        },
      },
    });
  },

  renderQuizTrendLine(canvasId, quizTrend) {
    this.destroy(canvasId);
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === "undefined") return;
    if (!quizTrend || !quizTrend.length) return;

    this.instances[canvasId] = new Chart(canvas, {
      type: "line",
      data: {
        labels: quizTrend.map((q, i) => q.date || `Attempt ${i + 1}`),
        datasets: [
          {
            label: "Quiz Score (%)",
            data: quizTrend.map((q) => q.score_percent),
            borderColor: "#7C3AED",
            backgroundColor: "rgba(124, 58, 237, 0.16)",
            fill: true,
            tension: 0.35,
            pointBackgroundColor: "#6D28D9",
            pointRadius: 5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: {
            beginAtZero: true,
            max: 100,
            ticks: { color: this._textColor(), callback: (v) => `${v}%` },
            grid: { color: this._gridColor() },
          },
          x: {
            ticks: { color: this._textColor() },
            grid: { display: false },
          },
        },
      },
    });
  },

  renderActivityDoughnut(canvasId, activityCounts) {
    this.destroy(canvasId);
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === "undefined") return;
    const entries = Object.entries(activityCounts || {});
    if (!entries.length) return;

    const labels = entries.map(([k]) => k.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()));
    const values = entries.map(([, v]) => v);
    const colors = ["#6D28D9", "#2563EB", "#0D9488", "#D97706", "#DB2777", "#4F46E5"];

    this.instances[canvasId] = new Chart(canvas, {
      type: "doughnut",
      data: {
        labels,
        datasets: [{ data: values, backgroundColor: colors.slice(0, labels.length), borderWidth: 2 }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "62%",
        plugins: {
          legend: { position: "bottom", labels: { color: this._textColor(), padding: 12, boxWidth: 12 } },
        },
      },
    });
  },
};
