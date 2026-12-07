// The usage limits for the settings page: one entry per limit window, as the inbox's usage view
// shows it (`view` in grove/window/usage.py), then each 7-day window's chart (usage_chart.js).
window.groveUsage = (() => {
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);
  const tint = (text, color) => `<span style="color:${esc(color) || "var(--muted)"}">${esc(text)}</span>`;
  const entry = r => `<div class="use"><div><b>${esc(r.window)}</b> <span class="sub">resets ${esc(r.resets)}</span></div>` +
    `<div>used ${tint(r.used, r.usedColor)} · pace ${tint(r.pace, r.paceColor)} · elapsed ${esc(r.elapsed)}</div>` +
    (r.week ? `<div class="sub">typical week: pace ${tint(r.week.pace.text, r.week.pace.color)} · elapsed ${esc(r.week.elapsed)} · projected ${tint(r.week.projected, r.week.projectedColor)}</div>` : "") +
    "</div>";
  const chart = (c, width) => `<div class="use"><div>${esc(c.window)}</div>${usageChartSvg(c, width, 150)}<div class="sub">${usageChartLegend(c)}</div></div>`;

  const html = (view, width) => view.rows.length
    ? [...view.rows.map(entry), ...view.charts.map(c => chart(c, width))].join("")
    : '<div class="use sub">No usage recorded yet.</div>';

  return {html};
})();
