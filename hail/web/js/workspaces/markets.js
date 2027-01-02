// Markets — searchable, sortable instrument tables by asset class with watchlists and a linked price chart.
import { api, poll, describe } from "../core/api.js";
import { h, fmt, badge, notice, empty, dataTable } from "../core/dom.js";
import { icon } from "../core/icons.js";
import { prefs, stores } from "../core/store.js";
import { panel, split } from "../core/panel.js";
import { priceChart } from "../core/chart.js";
import { loadQuotes } from "./common.js";

const INTERVALS = [["1m", "1m"], ["5m", "5m"], ["15m", "15m"], ["1h", "1H"], ["1d", "1D"], ["1wk", "1W"]];
const RANGES = [["5d", "5D"], ["1mo", "1M"], ["3mo", "3M"], ["6mo", "6M"], ["1y", "1Y"], ["5y", "5Y"]];

export default {
  id: "markets", title: "Markets", icon: "markets",
  mount(root, ctx) {
    const stops = [];
    const cat = stores.instruments.get();
    const state = { category: "all", q: "", watchOnly: false, selected: ctx.arg?.instrument || "XAUUSD", interval: "1d", range: "1y" };
    const watch = () => new Set(prefs.get("watchlist") || []);
    const rows = () => cat.list.filter((i) => (state.category === "all" || i.category === state.category)
      && (!state.q || i.name.toLowerCase().includes(state.q) || i.id.toLowerCase().includes(state.q) || (i.ticker || "").toLowerCase().includes(state.q))
      && (!state.watchOnly || watch().has(i.id)))
      .map((i) => ({ ...i, ...(stores.quotes.get().items[i.id] || { status: "unavailable", price: null, change: null, change_pct: null }),
                     watched: watch().has(i.id) }));

    // ---- table
    const tableHost = h("div", {});
    const star = (r) => h("button", { class: "pbtn", title: r.watched ? "Remove from watchlist" : "Add to watchlist", onclick: (ev) => {
      ev.stopPropagation();
      const w = new Set(prefs.get("watchlist") || []);
      w.has(r.id) ? w.delete(r.id) : w.add(r.id);
      prefs.set("watchlist", [...w]);
      refresh();
    } }, icon("star", 13));
    const tbl = dataTable({
      columns: [
        { key: "watched", label: "", width: "30px", sortable: false, format: (v, r) => star(r) },
        { key: "ticker", label: "Instrument", format: (v, r) => h("span", {}, h("b", {}, v || r.id), h("span", { class: "muted small", style: { marginLeft: "8px" } }, r.name)), sortValue: (v, r) => r.id },
        { key: "category", label: "Class", format: (v) => h("span", { class: "tag" }, cat.categories[v] || v) },
        { key: "price", label: "Last", align: "right", num: true, format: (v, r) => fmt.num(v, r.decimals) },
        { key: "change_pct", label: "Chg %", align: "right", num: true, format: (v, r) => h("span", { class: fmt.cls(v) }, r.status === "unavailable" ? "—" : fmt.pct(v)) },
        { key: "change", label: "Chg", align: "right", num: true, format: (v, r) => h("span", { class: fmt.cls(v) }, r.status === "unavailable" ? "—" : fmt.signed(v, r.decimals)) },
        { key: "unit", label: "Unit", format: (v, r) => v || r.currency || "" },
        { key: "source", label: "Source", format: (v) => v || "—" },
        { key: "status", label: "Data", format: (v, r) => badge(v || "unavailable", v === "cached" ? `Cached · ${fmt.age(r.age_seconds)}` : undefined) },
      ],
      rows: rows(), sortKey: "id", onRowClick: (r) => { state.selected = r.id; paintSel(); loadChart(); }, selected: (r) => r.id === state.selected, compact: true,
    });
    tableHost.append(tbl.el);
    stops.push(stores.quotes.subscribe(() => tbl.setRows(rows())));
    const refresh = () => { tbl.setRows(rows()); paintSel(); };
    const paintSel = () => { sel.value = state.selected; };
    const count = h("span", { class: "small muted" });
    const syncCount = () => { count.textContent = `${rows().length} instruments`; };
    syncCount();
    const search = h("input", { class: "input", placeholder: "Search instruments…", style: { width: "220px" }, oninput: () => { state.q = search.value.trim().toLowerCase(); refresh(); syncCount(); } });
    const chips = h("div", { class: "chips" }, ...[["all", "All classes"], ...Object.entries(cat.categories)].map(([id, label]) => h("button", { class: `chip ${id === "all" ? "on" : ""}`, type: "button", onclick: (ev) => {
      state.category = id; [...chips.children].forEach((c) => c.classList.remove("on")); ev.currentTarget.classList.add("on"); refresh(); syncCount();
    } }, label)));
    const watchBtn = h("button", { class: "btn subtle sm", type: "button", onclick: () => { state.watchOnly = !state.watchOnly; watchBtn.classList.toggle("primary", state.watchOnly); refresh(); syncCount(); } }, icon("star", 12), "Watchlist");
    const tablePanel = panel({ title: "Instruments", status: "unavailable", body: tableHost, id: "mk-table",
      actions: [count, search, watchBtn] });

    // ---- chart + details
    const chartStatus = h("span", { class: "badge unavailable" }, "Loading");
    const chartHost = h("div", { style: { flex: "1", minHeight: "260px" } });
    let chart = null, req = 0;
    const sel = h("select", { class: "select", onchange: () => { state.selected = sel.value; loadChart(); } });
    for (const i of cat.list) sel.append(h("option", { value: i.id }, `${i.ticker || i.id} — ${i.name}`));
    sel.value = state.selected;
    const seg = (items, value, onChange) => { const r = h("div", { class: "seg" }); const paint = () => [...r.children].forEach((b) => b.classList.toggle("on", b.dataset.v === value));
      for (const [v, l] of items) r.append(h("button", { type: "button", dataset: { v }, onclick: () => { value = v; paint(); onChange(v); } }, l)); paint(); return r; };
    const chartPanel = panel({ title: "Chart", status: null, id: "mk-chart", body: h("div", { class: "panel-body flush", style: { display: "flex", flexDirection: "column" } },
      h("div", { class: "toolbar", style: { padding: "6px 8px", borderBottom: "1px solid var(--line)", flex: "none" } }, sel,
        seg(INTERVALS, state.interval, (v) => { state.interval = v; loadChart(); }), seg(RANGES, state.range, (v) => { state.range = v; loadChart(); }),
        h("span", { class: "spacer" }), chartStatus), chartHost) });
    async function loadChart() {
      const r = ++req;
      chartStatus.className = "badge unavailable"; chartStatus.textContent = "Loading";
      chartHost.replaceChildren(h("div", { class: "skeleton", style: { margin: "40px", height: "60%" } }));
      try {
        const d = await api("GET", `/api/terminal/chart?id=${state.selected}&interval=${state.interval}&range=${state.range}`);
        if (r !== req) return;
        chartStatus.className = `badge ${d.status}`; chartStatus.textContent = d.status === "cached" ? `Cached · ${fmt.age(d.age_seconds)}` : "Live";
        if (!chart) chart = priceChart(chartHost);
        chart.setData(d.rows, { decimals: d.decimals, name: `${cat.byId[state.selected]?.ticker || state.id} · ${d.interval}` });
        renderDetails(d);
      } catch (err) { if (r !== req) return; chartStatus.textContent = "Unavailable"; chartHost.replaceChildren(empty("Price history unavailable", describe(err))); }
    }
    const details = h("div", {});
    const detailsPanel = panel({ title: "Instrument details", status: "unavailable", body: details, id: "mk-details" });
    detailsPanel.el.style.flex = "0 0 30%";
    function renderDetails(d) {
      const i = cat.byId[state.selected] || {}, q = stores.quotes.get().items[state.selected];
      detailsPanel.setStatus(d.status, d.status === "cached" ? `Cached · ${fmt.age(d.age_seconds)}` : "Live");
      details.replaceChildren(h("dl", { class: "kv" },
        h("dt", {}, "Name"), h("dd", {}, i.name || state.selected),
        h("dt", {}, "Class"), h("dd", {}, cat.categories[i.category] || i.category || "—"),
        h("dt", {}, "Provider symbol"), h("dd", { class: "mono" }, i.yahoo || "—"),
        h("dt", {}, "Spot symbol"), h("dd", { class: "mono" }, i.twelvedata || "—"),
        h("dt", {}, "Market"), h("dd", {}, q?.market ? `${q.market.state.toUpperCase()} · ${q.market.session}` : "—"),
        h("dt", {}, "Period high"), h("dd", { class: "num up" }, fmt.num(d.summary.period_high, d.decimals)),
        h("dt", {}, "Period low"), h("dd", { class: "num down" }, fmt.num(d.summary.period_low, d.decimals)),
        h("dt", {}, "Period change"), h("dd", { class: `num ${fmt.cls(d.summary.change_pct)}` }, fmt.pct(d.summary.change_pct)),
        h("dt", {}, "Bars"), h("dd", { class: "num" }, fmt.int(d.summary.bars)),
        h("dt", {}, "Note"), h("dd", { class: "small muted" }, i.note || "Prices from the configured quote provider; scheduled market state is computed from the clock.")));
    }
    const load = async () => {
      try {
        await loadQuotes(cat.list.map((i) => i.id));
        tablePanel.setStatus("live", `Quotes · ${fmt.time(stores.quotes.get().asOf)} UTC`);
      } catch (err) { tablePanel.setStatus("error", "Quote error"); }
      refresh();
    };
    load();
    stops.push(poll(load, 60000, { immediate: false }));

    const right = h("div", { class: "col" }, chartPanel.el, detailsPanel.el);
    chartPanel.el.style.flex = "1 1 0";
    tablePanel.el.style.flex = "1 1 0";
    const layout = split(h("div", { class: "col" }, tablePanel.el), right, { dir: "h", ratio: 0.58, id: "mk-main", min: 0.3 });
    layout.style.flex = "1";
    root.append(h("div", { class: "ws" },
      h("div", { class: "ws-head" }, h("h1", {}, "Markets"), h("span", { class: "desc" }, "Forex · commodities · indices · equities · crypto · bonds & yields"), h("span", { class: "spacer" }), chips),
      layout));
    loadChart();
    return () => { stops.forEach((s) => s()); req++; chart?.destroy(); };
  },
};
