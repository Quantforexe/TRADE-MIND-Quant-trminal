// Shared building blocks for workspaces.
import { api, poll } from "../core/api.js";
import { h, fmt, badge, notice, dataTable } from "../core/dom.js";
import { stores } from "../core/store.js";

export const BREADTH_IDS = ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "USDCAD", "NZDUSD", "EURJPY", "GBPJPY",
  "SPX", "NDQ", "DJI", "VIX", "N225", "FTSE", "GDAXI", "HSI", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA",
  "JPM", "XOM", "BRK", "BTCUSD", "ETHUSD", "SOLUSD", "XAUUSD", "XAGUSD", "CL", "BZ", "NG", "HG"];

export async function loadQuotes(ids) {
  const r = await api("GET", `/api/terminal/quotes?ids=${ids.join(",")}`);
  stores.quotes.set({ items: { ...stores.quotes.get().items, ...Object.fromEntries(r.quotes.map((q) => [q.id, q])) }, asOf: r.as_of, status: r.status });
  return r;
}

export function instrumentSelect(value, onChange, { categories = null, className = "select" } = {}) {
  const cat = stores.instruments.get();
  const sel = h("select", { class: className, onchange: () => onChange(sel.value) });
  for (const [cid, label] of Object.entries(cat.categories)) {
    const items = cat.list.filter((i) => i.category === cid && (!categories || categories.includes(cid)));
    if (!items.length) continue;
    const group = h("optgroup", { label });
    for (const i of items) group.append(h("option", { value: i.id, selected: i.id === value ? true : null }, `${i.ticker || i.id} — ${i.name}`));
    sel.append(group);
  }
  return sel;
}

export function quoteTable(ids, { onRowClick = null, compact = true } = {}) {
  const rows = () => ids.map((id) => stores.quotes.get().items[id] || { id, ticker: stores.instruments.get().byId[id]?.ticker || id, name: stores.instruments.get().byId[id]?.name || id, status: "unavailable", decimals: stores.instruments.get().byId[id]?.decimals ?? 2, price: null });
  const cols = [
    { key: "ticker", label: "Instrument", format: (v, r) => h("span", { title: r.name }, h("b", {}, v || r.id), h("span", { class: "muted small qn", style: { marginLeft: "8px" } }, r.name)),
      sortValue: (v, r) => r.id },
    { key: "price", label: "Last", align: "right", num: true, format: (v, r) => fmt.num(v, r.decimals ?? 2) },
    { key: "change_pct", label: "Chg %", align: "right", num: true, format: (v, r) => h("span", { class: fmt.cls(v) }, r.status === "unavailable" ? "—" : fmt.pct(v)) },
    { key: "change", label: "Chg", align: "right", num: true, format: (v, r) => h("span", { class: fmt.cls(v) }, r.status === "unavailable" ? "—" : fmt.signed(v, r.decimals ?? 2)) },
    { key: "status", label: "Data", format: (v, r) => badge(v, v === "cached" ? `Cached · ${fmt.age(r.age_seconds)}` : undefined) },
  ];
  const t = dataTable({ columns: cols, rows: rows(), sortKey: "change_pct", sortDir: -1, onRowClick, compact });
  const unsub = stores.quotes.subscribe(() => t.setRows(rows()));
  return { el: t.el, refresh: () => t.setRows(rows()), destroy: unsub };
}

export function statusFoot(info) {
  if (!info) return null;
  const parts = [badge(info.status, info.status === "cached" ? `Cached · ${fmt.age(info.age_seconds)} old` : undefined),
    h("span", {}, `source: ${info.source || "none"}`)];
  if (info.fetched_at) parts.push(h("span", {}, `fetched ${fmt.dateTime(info.fetched_at)}`));
  if (info.error) parts.push(h("span", { class: "down" }, info.error));
  return parts;
}

/** Wrap a provider call: renders a loading skeleton, the data, or an honest unavailable/error notice. */
export function asyncPane(container, loader, render) {
  container.replaceChildren(h("div", { class: "skeleton", style: { height: "48px" } }));
  let alive = true;
  loader().then((data) => { if (alive) render(container, data); })
    .catch((err) => { if (alive) container.replaceChildren(notice(`Unavailable: ${err.message}`, "error")); });
  return () => { alive = false; };
}

export function startPolling(container, fn, ms) {
  let stop = null;
  const run = async () => {
    if (!container.isConnected) { stop?.(); return; }
    await fn();
  };
  stop = poll(run, ms);
  return stop;
}
