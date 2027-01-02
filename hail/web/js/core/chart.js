// Charting on TradingView Lightweight Charts (vendored, Apache-2.0): dark institutional theme, zoom, pan, crosshair.
const THEME = {
  layout: { background: { type: "solid", color: "#15181d" }, textColor: "#a7b0bb", fontSize: 11,
            fontFamily: "Menlo, Consolas, 'Liberation Mono', monospace" },
  grid: { vertLines: { color: "#1d2127" }, horzLines: { color: "#1d2127" } },
  rightPriceScale: { borderColor: "#262b33", scaleMargins: { top: 0.1, bottom: 0.22 } },
  timeScale: { borderColor: "#262b33", timeVisible: true, secondsVisible: false, rightOffset: 4, barSpacing: 7 },
  crosshair: { mode: 0, vertLine: { color: "#e2a63d", width: 1, style: 3, labelBackgroundColor: "#8a6a2a" },
               horzLine: { color: "#e2a63d", width: 1, style: 3, labelBackgroundColor: "#8a6a2a" } },
};
const UP = "#43b387", DOWN = "#d96060", AMBER = "#e2a63d", BLUE = "#7fa7cc", GREY = "#8b95a1";

function mount(container, extra = {}) {
  if (typeof LightweightCharts === "undefined") throw new Error("chart library not loaded");
  container.style.position = "relative";
  container.style.minHeight = Math.max(180, container.style.minHeight ? parseInt(container.style.minHeight, 10) || 0 : 180) + "px";
  const host = document.createElement("div");
  host.className = "chart";
  host.style.position = "absolute"; host.style.inset = "0"; host.style.height = "auto";
  container.replaceChildren(host);
  const chart = LightweightCharts.createChart(host, { ...THEME, ...extra, width: host.clientWidth, height: host.clientHeight });
  const ro = new ResizeObserver(() => chart.applyOptions({ width: Math.max(40, host.clientWidth), height: Math.max(40, host.clientHeight) }));
  ro.observe(host);
  const legend = document.createElement("div");
  legend.className = "chart-legend";
  legend.style.cssText = "position:absolute;left:6px;top:4px;z-index:3;pointer-events:none";
  container.append(legend);
  return { chart, host, legend, destroy() { ro.disconnect(); chart.remove(); host.remove(); legend.remove(); } };
}

const tstr = (t) => {
  if (typeof t === "object" && t) return `${t.year}-${String(t.month).padStart(2, "0")}-${String(t.day).padStart(2, "0")}`;
  const d = new Date((t ?? 0) * 1000);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }) + "Z";
};

/** Candlestick chart with volume, crosshair legend and optional click/crosshair callbacks. */
export function priceChart(container, { onCrosshair = null, onClick = null } = {}) {
  const m = mount(container);
  const candles = m.chart.addCandlestickSeries({ upColor: UP, downColor: DOWN, borderVisible: false, wickUpColor: UP, wickDownColor: DOWN });
  const volume = m.chart.addHistogramSeries({ priceFormat: { type: "volume" }, priceScaleId: "vol" });
  m.chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 }, visible: false });
  let title = "";
  const drawLegend = (row) => {
    const f = (v, d) => (v == null ? "—" : Number(v).toFixed(d));
    m.legend.innerHTML = `<b>${title}</b>` + (row ? ` &nbsp; O <b>${f(row.open, 4)}</b> H <b>${f(row.high, 4)}</b> L <b>${f(row.low, 4)}</b> C <b style="color:${row.close >= row.open ? UP : DOWN}">${f(row.close, 4)}</b> &nbsp; <span style="color:var(--text-3)">${tstr(row.time)}</span>` : "");
  };
  m.chart.subscribeCrosshairMove((param) => {
    const row = param.seriesData.get(candles);
    drawLegend(row || null);
    if (onCrosshair) onCrosshair(row || null, param);
  });
  if (onClick) m.chart.subscribeClick(onClick);
  return {
    chart: m.chart, series: candles,
    setData(rows, { decimals = 4, name = "", volume: showVolume = true } = {}) {
      title = name;
      const pf = { type: "price", precision: decimals, minMove: Math.pow(10, -decimals) };
      candles.applyOptions({ priceFormat: pf });
      candles.setData(rows.map((r) => ({ time: r.t, open: r.o, high: r.h, low: r.l, close: r.c })));
      volume.setData(showVolume ? rows.map((r) => ({ time: r.t, value: r.v || 0, color: r.c >= r.o ? "rgba(67,179,135,.35)" : "rgba(217,96,96,.35)" })) : []);
      m.chart.timeScale().fitContent();
      const last = rows[rows.length - 1];
      drawLegend(last || null);
    },
    destroy: m.destroy,
  };
}

/** Multi-series line chart (equity curves, yearly returns, distributions as bars via `type`). */
export function lineChart(container, { type = "line", series = [], yPercent = false, onCrosshair = null } = {}) {
  const m = mount(container);
  const made = series.map((s) => {
    const common = { color: s.color || BLUE, lineWidth: s.width || 1.5, priceScaleId: s.axis || "right",
                     priceFormat: yPercent || s.percent ? { type: "custom", formatter: (v) => `${v.toFixed(1)}%` } : { type: "price", precision: s.precision ?? 2, minMove: 0.01 } };
    const api = type === "bars" ? m.chart.addHistogramSeries({ ...common, base: 0 })
              : type === "area" ? m.chart.addAreaSeries({ ...common, lineColor: s.color || BLUE, topColor: "rgba(127,167,204,.18)", bottomColor: "rgba(127,167,204,0)" })
              : m.chart.addLineSeries(common);
    return { api, name: s.name, color: s.color || BLUE };
  });
  const drawLegend = (param) => {
    m.legend.innerHTML = made.map((s) => {
      const p = param && param.seriesData.get(s.api);
      return `<span><i style="display:inline-block;width:10px;height:2px;background:${s.color};vertical-align:middle;margin-right:6px"></i>${s.name} <b>${p ? Number(p.value).toFixed(s.precision ?? 2) : "—"}</b></span>`;
    }).join("");
  };
  m.chart.subscribeCrosshairMove((param) => { drawLegend(param); if (onCrosshair) onCrosshair(param); });
  drawLegend(null);
  return {
    chart: m.chart,
    setData(data) {                               // data: [{ name, points: [{time, value}] }]
      for (const d of data) { const s = made.find((x) => x.name === d.name); if (s) s.api.setData(d.points); }
      m.chart.timeScale().fitContent();
    },
    destroy: m.destroy,
  };
}

/** Lightweight inline SVG sparkline for tables and metric tiles (no chart instance). */
export function sparkline(values, { width = 120, height = 26, color = BLUE, fill = true } = {}) {
  const pts = (values || []).filter((v) => v != null && !Number.isNaN(v));
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("class", "spark");
  svg.style.width = width + "px";
  if (pts.length < 2) return svg;
  const min = Math.min(...pts), max = Math.max(...pts), span = max - min || 1;
  const step = width / (pts.length - 1);
  const coords = pts.map((v, i) => [i * step, height - 2 - ((v - min) / span) * (height - 4)]);
  const line = coords.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join("");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", line); path.setAttribute("fill", "none"); path.setAttribute("stroke", color); path.setAttribute("stroke-width", "1.2");
  svg.append(path);
  if (fill) {
    const area = document.createElementNS("http://www.w3.org/2000/svg", "path");
    area.setAttribute("d", `${line}L${width},${height}L0,${height}Z`); area.setAttribute("fill", color); area.setAttribute("opacity", "0.12");
    svg.append(area);
  }
  return svg;
}

export const COLORS = { UP, DOWN, AMBER, BLUE, GREY };
