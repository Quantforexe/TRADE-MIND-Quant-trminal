// World Intelligence — interactive world map with category filters, an event list and a details panel.
// No intelligence feed is connected: the events shown are demonstration data and are labelled DEMO.
import { api, describe } from "../core/api.js";
import { h, fmt, badge, notice, empty, svgEl } from "../core/dom.js";
import { prefs } from "../core/store.js";
import { panel, split, observeSize } from "../core/panel.js";
import { DEMO_EVENTS, EVENT_CATEGORIES } from "../data/demo.js";

const CAT_COLORS = { "Geopolitical": "#d96060", "Economic": "#e2a63d", "Financial": "#7fa7cc", "Energy": "#b58ad1", "Central bank": "#43b387" };
const W = 1000, H = 520;
const project = (lon, lat) => [(lon + 180) / 360 * W, (85 - Math.max(-60, Math.min(85, lat))) / 145 * H];

function worldPaths(features) {
  const paths = [];
  for (const f of features) {
    if (f.id === "010") continue;                                   // Antarctica: no events, wastes space
    const polys = f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.type === "MultiPolygon" ? f.geometry.coordinates : [];
    let d = "";
    for (const poly of polys) for (const ring of poly) {
      const pts = ring.map(([lon, lat]) => project(lon, lat).map((v) => Math.round(v * 10) / 10));
      if (pts.length < 3) continue;
      d += `M${pts.map((p) => p.join(",")).join("L")}Z`;
    }
    if (d) paths.push({ d, name: f.properties?.name || "" });
  }
  return paths;
}

export default {
  id: "world", title: "World Intelligence", icon: "world",
  mount(root, ctx) {
    const state = { cats: new Set(EVENT_CATEGORIES), selected: null };
    const demo = () => prefs.get("demo");

    // ---- map
    const tooltip = h("div", { class: "map-tooltip", style: { display: "none" } });
    const wrap = h("div", { class: "map-wrap" });
    const mapPanel = panel({ title: "Global developments", status: demo() ? "demo" : "unavailable", statusText: demo() ? "Demo · no intelligence feed" : "Unavailable · no feed", id: "wi-map", className: "demo-tint",
      body: h("div", { class: "panel-body flush", style: { display: "flex", flexDirection: "column" } },
        h("div", { class: "toolbar", style: { padding: "6px 8px", borderBottom: "1px solid var(--line)", flex: "none" } },
          h("span", { class: "small muted" }, "Categories"), ...EVENT_CATEGORIES.map((c) => h("button", { class: `chip ${CAT_COLORS[c] ? "" : ""}`, type: "button", dataset: { cat: c }, onclick: (ev) => {
            state.cats.has(c) ? state.cats.delete(c) : state.cats.add(c);
            ev.currentTarget.classList.toggle("on", state.cats.has(c)); paintMarkers(); renderList();
          }, style: { borderColor: state.cats.has(c) ? CAT_COLORS[c] : "var(--line-2)" } }, c)),
          h("span", { class: "spacer" }), h("span", { class: "small muted" }, "wheel zoom · drag pan · click a marker")),
        wrap, tooltip) });
    mapPanel.el.style.flex = "1 1 0";
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "xMidYMid meet" });
    const gLand = svgEl("g"), gMarkers = svgEl("g"), gGrat = svgEl("g");
    for (let lon = -180; lon <= 180; lon += 30) { const [x] = project(lon, 0); gGrat.append(svgEl("line", { x1: x, y1: 0, x2: x, y2: H, class: "grat" })); }
    for (let lat = -60; lat <= 80; lat += 20) { const [, y] = project(0, lat); gGrat.append(svgEl("line", { x1: 0, y1: y, x2: W, y2: y, class: "grat" })); }
    svg.append(gGrat, gLand, gMarkers);
    wrap.append(svg);
    let view = { x: 0, y: 0, w: W, h: H };
    const applyView = () => svg.setAttribute("viewBox", `${view.x} ${view.y} ${view.w} ${view.h}`);
    const toSvg = (ev) => { const p = svg.createSVGPoint(); p.x = ev.clientX; p.y = ev.clientY; return p.matrixTransform(svg.getScreenCTM().inverse()); };
    svg.addEventListener("wheel", (ev) => { ev.preventDefault(); const f = ev.deltaY > 0 ? 1.15 : 1 / 1.15; const p = toSvg(ev);
      const nw = Math.min(W, Math.max(W / 7, view.w * f)), nh = nw * H / W; if (nw === view.w) return;
      view = { x: p.x - (p.x - view.x) * nw / view.w, y: p.y - (p.y - view.y) * nh / view.h, w: nw, h: nh }; applyView(); }, { passive: false });
    svg.addEventListener("pointerdown", (ev) => { if (ev.target.closest(".marker")) return; svg.setPointerCapture(ev.pointerId); const start = toSvg(ev), v0 = view;
      const move = (e) => { const p = toSvg(e); view = { ...v0, x: v0.x - (p.x - start.x), y: v0.y - (p.y - start.y) }; applyView(); };
      const up = () => { svg.removeEventListener("pointermove", move); svg.removeEventListener("pointerup", up); };
      svg.addEventListener("pointermove", move); svg.addEventListener("pointerup", up); });

    api("GET", "/static/vendor/countries-110m.json").then((world) => {
      const features = topojson.feature(world, world.objects.countries).features;
      for (const p of worldPaths(features)) {
        const el = svgEl("path", { d: p.d, class: "country" });
        el.addEventListener("mouseenter", (ev) => showTip(ev, `<b>${p.name}</b><br><span class="muted">No live intelligence data</span>`));
        el.addEventListener("mouseleave", hideTip);
        gLand.append(el);
      }
    }).catch((err) => { wrap.replaceChildren(notice(`Map data unavailable: ${describe(err)}`, "error")); });

    const showTip = (ev, html) => { tooltip.innerHTML = html; tooltip.style.display = "block"; const r = wrap.getBoundingClientRect(); tooltip.style.left = `${Math.min(ev.clientX - r.left + 12, r.width - 220)}px`; tooltip.style.top = `${ev.clientY - r.top + 12}px`; };
    const hideTip = () => { tooltip.style.display = "none"; };
    const visibleEvents = () => (demo() ? DEMO_EVENTS.filter((e) => state.cats.has(e.category)) : []);
    function paintMarkers() {
      gMarkers.replaceChildren();
      for (const e of visibleEvents()) {
        const [x, y] = project(e.lon, e.lat), color = CAT_COLORS[e.category] || "#e2a63d";
        const g = svgEl("g", { class: "marker", transform: `translate(${x.toFixed(1)},${y.toFixed(1)})` });
        g.append(svgEl("circle", { class: "ring", r: "7", stroke: color }), svgEl("circle", { class: "core", r: "2.8", fill: color, stroke: "#0b0d10" }));
        const label = svgEl("text", { x: "9", y: "3" }, e.location.slice(0, 3).toUpperCase()); g.append(label);
        g.addEventListener("mouseenter", (ev) => showTip(ev, `<span class="badge demo">DEMO</span> <b>${e.title}</b><br><span class="muted">${e.category} · ${e.location} · ${e.time}</span>`));
        g.addEventListener("mouseleave", hideTip);
        g.addEventListener("click", (ev) => { ev.stopPropagation(); select(e.id); });
        if (state.selected === e.id) g.querySelector(".ring").setAttribute("stroke-width", "2.5");
        gMarkers.append(g);
      }
    }

    // ---- list & details
    const listBody = h("div", {});
    const listPanel = panel({ title: "Developments", status: demo() ? "demo" : "unavailable", statusText: demo() ? "Demo" : "Unavailable", id: "wi-list", className: "demo-tint", body: listBody });
    listPanel.el.style.flex = "1 1 0";
    const details = h("div", {});
    const detailsPanel = panel({ title: "Event details", status: demo() ? "demo" : "unavailable", statusText: demo() ? "Demo" : "Unavailable", id: "wi-details", className: "demo-tint", body: details });
    detailsPanel.el.style.flex = "0 0 42%";
    function renderList() {
      const evs = visibleEvents();
      if (!demo()) { listBody.replaceChildren(empty("No intelligence events", "No live intelligence feed is configured. Enable demonstration data or connect a provider in the API Dock.")); return; }
      listBody.replaceChildren(...evs.map((e) => h("div", { class: "li", style: { cursor: "pointer", background: state.selected === e.id ? "var(--amber-bg)" : "" }, onclick: () => select(e.id) },
        h("span", { style: { width: "8px", height: "8px", borderRadius: "50%", background: CAT_COLORS[e.category], flex: "none" } }),
        h("span", { class: "t" }, h("div", { class: "ellipsis" }, e.title), h("div", { class: "small muted ellipsis" }, `${e.category} · ${e.location} · ${e.time} UTC`)),
        badge("demo"))));
    }
    function select(id) {
      state.selected = id; paintMarkers(); renderList();
      const e = DEMO_EVENTS.find((x) => x.id === id);
      if (!e) { details.replaceChildren(empty("Select an event")); return; }
      details.replaceChildren(h("div", { style: { display: "flex", gap: "8px", alignItems: "center", marginBottom: "8px" } }, badge("demo"), h("span", { class: "tag", style: { borderColor: CAT_COLORS[e.category] } }, e.category)),
        h("div", { style: { fontWeight: 600, fontSize: "13px" } }, e.title),
        h("dl", { class: "kv", style: { marginTop: "8px" } },
          h("dt", {}, "Location"), h("dd", {}, `${e.location}, ${e.country}`),
          h("dt", {}, "Timestamp"), h("dd", { class: "num" }, `${e.time} UTC (demo)`),
          h("dt", {}, "Source"), h("dd", {}, e.source),
          h("dt", {}, "Relevance"), h("dd", {}, e.relevance)),
        h("p", { class: "small dim", style: { margin: "10px 0 0" } }, e.summary));
    }
    paintMarkers(); renderList();
    details.replaceChildren(empty("Select an event on the map or in the list"));

    const right = h("div", { class: "col" }, listPanel.el, detailsPanel.el);
    const layout = split(mapPanel.el, right, { dir: "h", ratio: 0.62, id: "wi-main", min: 0.35 });
    layout.style.flex = "1";
    root.append(h("div", { class: "ws" },
      h("div", { class: "ws-head" }, h("h1", {}, "World Intelligence"), h("span", { class: "desc" }, "Geopolitical · economic · financial · energy · central-bank developments"),
        h("span", { class: "spacer" }), badge("unavailable", "Live feed: not configured")),
      demo() ? notice("Demonstration data. No intelligence provider is connected, so the events on this screen are illustrative placeholders labelled DEMO — never real-world developments.", "demo") : notice("Live intelligence is unavailable: no provider is configured. Demonstration data is hidden.", ""),
      layout));
    return () => {};
  },
};
