// A 7-day window's projection as an SVG chart: where usage is headed by the clock (gray), by the
// typical week (yellow), and the range of the past whole weeks (the band), from the window's start
// to its reset. `chart` is one of `usage.view`'s charts; points are [at, clock, week, low, high].

const CHART_COLORS = {week: "#f2d94e", clock: "#9aa4b2", band: "rgba(242,217,78,0.18)", limit: "#ff3228", now: "#4a5262", axis: "#7c8696"};

function usageChartSvg(chart, width, height) {
  const pad = {left: 38, right: 8, top: 8, bottom: 18};
  const last = chart.points[chart.points.length - 1];
  const top = Math.min(200, Math.ceil(Math.max(100, last[1], last[2], last[4]) / 25) * 25);
  const x = t => pad.left + (t - chart.start) / (chart.end - chart.start) * (width - pad.left - pad.right);
  const y = v => pad.top + (1 - Math.min(v, top) / top) * (height - pad.top - pad.bottom);
  const line = i => chart.points.map(p => `${x(p[0]).toFixed(1)},${y(p[i]).toFixed(1)}`).join(" ");
  const ahead = chart.points.filter(p => p[0] >= chart.now);
  const band = [...ahead.map(p => [p[0], p[4]]), ...[...ahead].reverse().map(p => [p[0], p[3]])]
    .map(([t, v]) => `${x(t).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const days = [];
  for (let d = new Date(chart.start * 1000); ; ) {
    d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1);
    if (d.getTime() / 1000 >= chart.end) break;
    const at = x(d.getTime() / 1000);
    days.push(`<line x1="${at}" x2="${at}" y1="${pad.top}" y2="${height - pad.bottom}" stroke="${CHART_COLORS.now}" stroke-dasharray="2 3"/>` +
      `<text x="${at + 3}" y="${height - 5}" fill="${CHART_COLORS.axis}" font-size="10">${d.toLocaleDateString(undefined, {weekday: "short"})}</text>`);
  }
  const label = (v, text) => `<text x="${pad.left - 4}" y="${y(v) + 3}" fill="${CHART_COLORS.axis}" font-size="10" text-anchor="end">${text}</text>`;

  return `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" xmlns="http://www.w3.org/2000/svg">` +
    days.join("") +
    `<polygon points="${band}" fill="${CHART_COLORS.band}"/>` +
    `<line x1="${pad.left}" x2="${width - pad.right}" y1="${y(100)}" y2="${y(100)}" stroke="${CHART_COLORS.limit}" stroke-dasharray="4 3"/>` +
    `<line x1="${x(chart.now)}" x2="${x(chart.now)}" y1="${pad.top}" y2="${height - pad.bottom}" stroke="${CHART_COLORS.axis}"/>` +
    `<polyline points="${line(1)}" fill="none" stroke="${CHART_COLORS.clock}" stroke-width="1.5" stroke-dasharray="5 3"/>` +
    `<polyline points="${line(2)}" fill="none" stroke="${CHART_COLORS.week}" stroke-width="2"/>` +
    `<circle cx="${x(chart.now)}" cy="${y(chart.used)}" r="4" fill="#fff"/>` +
    label(0, "0%") + label(100, "100%") + (top > 100 ? label(top, `${top}%`) : "") +
    `</svg>`;
}

function usageChartLegend(chart) {
  const last = chart.points[chart.points.length - 1], pct = v => `${Math.round(v)}%`;
  return `<span style="color:${CHART_COLORS.week}">━ typical week ${pct(last[2])} (${pct(last[3])}-${pct(last[4])})</span> &nbsp; ` +
    `<span style="color:${CHART_COLORS.clock}">┅ clock ${pct(last[1])}</span> &nbsp; ● now ${chart.used}%`;
}
