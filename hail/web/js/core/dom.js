// DOM helpers, number formatting and small UI primitives shared by every workspace.
import { SVG_NS, icon } from "./icons.js";

export function h(tag, props = {}, ...children) {
  const el = tag.startsWith("svg:") ? document.createElementNS(SVG_NS, tag.slice(4)) : document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.setAttribute("class", v);
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k === "html") el.innerHTML = v;
    else if (el instanceof SVGElement) el.setAttribute(k, v === true ? "" : v);
    else if (k === "value" || k === "checked" || k === "disabled" || k === "selected" || k === "readOnly") el[k] = v;
    else if (k in el) el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export const fmt = {
  num(v, d = 2) {
    if (v == null || Number.isNaN(Number(v))) return "—";
    return Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  },
  int(v) { return v == null || Number.isNaN(Number(v)) ? "—" : Math.round(Number(v)).toLocaleString("en-US"); },
  compact(v, d = 1) {
    if (v == null || Number.isNaN(Number(v))) return "—";
    const a = Math.abs(Number(v));
    if (a >= 1e9) return (v / 1e9).toFixed(d) + "B";
    if (a >= 1e6) return (v / 1e6).toFixed(d) + "M";
    if (a >= 1e3) return (v / 1e3).toFixed(d) + "K";
    return Number(v).toFixed(d);
  },
  pct(v, d = 2) { return v == null || Number.isNaN(Number(v)) ? "—" : (Number(v) > 0 ? "+" : "") + Number(v).toFixed(d) + "%"; },
  signed(v, d = 2) { return v == null || Number.isNaN(Number(v)) ? "—" : (Number(v) > 0 ? "+" : "") + fmt.num(v, d); },
  cls(v) { return v == null || Number.isNaN(Number(v)) || Number(v) === 0 ? "flat" : Number(v) > 0 ? "up" : "down"; },
  time(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? String(iso) : d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  },
  date(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? String(iso) : d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
  },
  dateTime(iso) { return iso ? `${fmt.date(iso)} ${fmt.time(iso)}` : "—"; },
  age(sec) {
    if (sec == null) return "—";
    if (sec < 60) return `${sec}s`;
    if (sec < 3600) return `${Math.floor(sec / 60)}m`;
    if (sec < 86400) return `${Math.floor(sec / 3600)}h`;
    return `${Math.floor(sec / 86400)}d`;
  },
};

const STATUS_LABEL = { live: "Live", cached: "Cached", demo: "Demo", unavailable: "Unavailable", error: "Error",
                       ok: "OK", warn: "Warning", verified: "Verified study" };

export function badge(status, label) {
  return h("span", { class: `badge ${status || "unavailable"}` }, label || STATUS_LABEL[status] || status);
}

export function notice(text, kind = "", ...extra) {
  return h("div", { class: `notice ${kind}` }, h("span", { class: "small" }, text), ...extra);
}

export function empty(text, sub = "") {
  return h("div", { class: "empty" }, icon("alert", 22), h("div", {}, text), sub ? h("div", { class: "small" }, sub) : null);
}

export function skeleton(rows = 4) {
  return h("div", { style: { display: "grid", gap: "8px" } }, ...Array.from({ length: rows }, () => h("div", { class: "skeleton" })));
}

/** Tabs: returns [container, setTab]; onChange(id) renders the active pane. */
export function tabs(items, onChange, initial = items[0]?.id) {
  const btns = {};
  const bar = h("div", { class: "tabs" }, items.map((it) => {
    const b = h("button", { type: "button", onclick: () => set(it.id) }, it.label);
    btns[it.id] = b;
    return b;
  }));
  const pane = h("div", { class: "grow", style: { display: "flex", flexDirection: "column", minHeight: 0 } });
  const set = (id) => {
    for (const [k, b] of Object.entries(btns)) b.classList.toggle("on", k === id);
    pane.replaceChildren();
    onChange(id, pane);
  };
  const root = h("div", { class: "grow", style: { display: "flex", flexDirection: "column", minHeight: 0 } }, bar, pane);
  if (initial) set(initial);
  return [root, set];
}

export function metric(label, value, sub = "", cls = "") {
  return h("div", { class: `metric ${cls}` }, h("div", { class: "l" }, label), h("div", { class: "v num" }, value), sub ? h("div", { class: "s" }, sub) : null);
}

/**
 * Sortable data table.
 * columns: [{key, label, align, format(value,row), sortValue(value,row), width}]
 */
export function dataTable({ columns, rows = [], sortKey = null, sortDir = 1, onRowClick = null, selected = null,
                            compact = false, emptyText = "No rows", emptySub = "", selectable = true }) {
  const state = { key: sortKey, dir: sortDir };
  const table = h("table", { class: `tbl ${compact ? "compact" : ""}` });
  const thead = h("thead"), tbody = h("tbody");
  table.append(thead, tbody);
  const render = (data) => {
    let sorted = data;
    if (state.key) {
      const col = columns.find((c) => c.key === state.key) || columns.find((c) => c.sortable !== false);
      const key = col?.key;
      const sv = col?.sortValue || ((v) => v);
      sorted = key ? [...data].sort((a, b) => {
        const x = sv(a[key], a), y = sv(b[key], b);
        if (x == null && y == null) return 0;
        if (x == null) return 1;
        if (y == null) return -1;
        return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y))) * state.dir;
      }) : data;
    }
    thead.replaceChildren(h("tr", {}, columns.map((c) => {
      const sortable = c.sortable !== false;
      const th = h("th", { class: `${sortable ? "sortable" : ""} ${c.align === "right" ? "right" : ""}`,
                           style: c.width ? { width: c.width } : null, onclick: sortable ? () => {
                             if (state.key === c.key) state.dir *= -1; else { state.key = c.key; state.dir = 1; }
                             render(data);
                           } : null },
                   c.label, state.key === c.key ? h("span", { class: "arrow" }, state.dir > 0 ? "▲" : "▼") : null);
      return th;
    })));
    tbody.replaceChildren(...(sorted.length ? sorted.map((r, i) => row(r, i, data.indexOf(r))) : [h("tr", {}, h("td", { colspan: columns.length },
      h("div", { class: "empty", style: { padding: "14px" } }, emptyText, emptySub ? h("div", { class: "small" }, emptySub) : null)))]));
  };
  const row = (r, i, idx) => h("tr", { class: `${onRowClick ? "clickable" : ""} ${selected != null && selected(r) ? "sel" : ""}`,
                                       onclick: onRowClick ? () => onRowClick(r) : null },
    columns.map((c) => h("td", { class: `${c.align === "right" ? "right" : ""} ${c.num ? "num" : ""} ${c.cls ? c.cls(r[c.key], r) : ""}` },
      c.format ? c.format(r[c.key], r) : (r[c.key] ?? "—"))));
  render(rows);
  return { el: table, setRows: (data) => render(data), get selectedKey() { return state.key; } };
}

/** Deterministic pseudo-random generator so demonstration series are stable between renders. */
export function seeded(seed = 7) {
  let s = seed >>> 0;
  return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
}

export function svgEl(tag, attrs = {}) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}
