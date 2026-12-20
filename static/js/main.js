document.addEventListener("DOMContentLoaded", () => {
  const canvas = document.getElementById("salesChart");
  if (canvas && typeof chartLabels !== "undefined") {
    new Chart(canvas, {
      type: "line",
      data: { labels: chartLabels, datasets: [{ label: "Sales (₹)", data: chartValues, borderColor: "#C7F536", backgroundColor: "rgba(199,245,54,.10)", fill: true, tension: .35, pointRadius: 3, pointBackgroundColor: "#C7F536" }] },
      options: { responsive: true, plugins: { legend: { display: false } }, scales: { x: { grid: { display: false }, ticks: { color: "#A6ADB8" } }, y: { beginAtZero: true, grid: { color: "rgba(255,255,255,.07)" }, ticks: { color: "#A6ADB8" } } } }
    });
  }
});
