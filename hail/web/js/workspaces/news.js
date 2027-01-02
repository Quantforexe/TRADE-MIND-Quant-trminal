// News & Sentiment — no news provider is connected, so live news is reported unavailable and the workspace
// demonstrates its filters on placeholder headlines (DEMO). Sentiment shown here is demonstration-only.
import { api, describe } from "../core/api.js";
import { h, fmt, badge, notice, empty } from "../core/dom.js";
import { panel } from "../core/panel.js";
import { prefs } from "../core/store.js";
import { DEMO_HEADLINES } from "../data/demo.js";

const SENTIMENT = { positive: ["up", "Positive"], neutral: ["flat", "Neutral"], negative: ["down", "Negative"] };

export default {
  id: "news", title: "News & Sentiment", icon: "news",
  mount(root) {
    const demo = () => prefs.get("demo");
    const state = { asset: "all", region: "all", category: "all", source: "all", q: "" };
    const assets = [...new Set(DEMO_HEADLINES.map((n) => n.asset))], regions = [...new Set(DEMO_HEADLINES.map((n) => n.region))], cats = [...new Set(DEMO_HEADLINES.map((n) => n.category))], sources = [...new Set(DEMO_HEADLINES.map((n) => n.source))];
    const list = h("div", {});
    const count = h("span", { class: "small muted" });
    const render = () => {
      const rows = DEMO_HEADLINES.filter((n) => (state.asset === "all" || n.asset === state.asset) && (state.region === "all" || n.region === state.region)
        && (state.category === "all" || n.category === state.category) && (state.source === "all" || n.source === state.source)
        && (!state.q || n.headline.toLowerCase().includes(state.q)));
      count.textContent = `${rows.length} article(s)`;
      if (!demo()) { list.replaceChildren(empty("No news available", "No news provider is configured and demonstration data is hidden.")); return; }
      list.replaceChildren(...rows.map((n) => { const [cls, label] = SENTIMENT[n.sentiment];
        return h("article", { class: "li", style: { alignItems: "flex-start", padding: "9px 2px" } },
          h("div", { style: { flex: "1", minWidth: 0 } },
            h("div", { style: { fontSize: "12.5px" } }, n.headline.replace("Sample headline: ", "")),
            h("div", { class: "small muted", style: { marginTop: "3px" } }, `${n.source} · ${n.time} UTC (demo) · ${n.category} · ${n.asset} · ${n.region}`),
            h("div", { class: "small dim", style: { marginTop: "4px" } }, n.summary)),
          h("div", { style: { display: "flex", flexDirection: "column", alignItems: "flex-end", gap: "4px", flex: "none" } }, badge("demo"), h("span", { class: `tag ${cls}`, style: { color: `var(--${cls === "flat" ? "flat" : cls})` } }, `Sentiment: ${label}`), h("span", { class: "tiny muted" }, "method: demonstration-only"))); }));
    };
    const sel = (label, options, key) => { const s = h("select", { class: "select", onchange: () => { state[key] = s.value; render(); } }, h("option", { value: "all" }, label), ...options.map((o) => h("option", { value: o }, o))); return s; };
    const search = h("input", { class: "input", placeholder: "Search headlines…", style: { width: "200px" }, oninput: () => { state.q = search.value.trim().toLowerCase(); render(); } });
    const dateNote = h("span", { class: "small muted" }, "Date filter available once a provider is connected");
    const feedStatus = h("span", { class: "badge unavailable" }, "Loading");
    api("GET", "/api/terminal/news").then((r) => { feedStatus.className = `badge ${r.status}`; feedStatus.textContent = "Live feed: unavailable"; }).catch((e) => { feedStatus.textContent = "Live feed: error"; });
    const summary = h("div", { class: "metrics", style: { marginBottom: "10px" } },
      h("div", { class: "metric demo" }, h("div", { class: "l" }, "Headlines (demo)"), h("div", { class: "v num" }, String(DEMO_HEADLINES.length)), h("div", { class: "s" }, "placeholder articles")),
      h("div", { class: "metric demo" }, h("div", { class: "l" }, "Positive / neutral / negative"), h("div", { class: "v num" }, `${DEMO_HEADLINES.filter((n) => n.sentiment === "positive").length} / ${DEMO_HEADLINES.filter((n) => n.sentiment === "neutral").length} / ${DEMO_HEADLINES.filter((n) => n.sentiment === "negative").length}`), h("div", { class: "s" }, "demonstration-only classification")),
      h("div", { class: "metric" }, h("div", { class: "l" }, "Live sentiment"), h("div", { class: "v" }, "—"), h("div", { class: "s" }, "requires a news provider and a verified model")));
    const p = panel({ title: "Financial news", status: demo() ? "demo" : "unavailable", statusText: demo() ? "Demo headlines" : "Unavailable", className: "demo-tint",
      body: h("div", {}, summary, notice("No news provider is configured. Headlines below are demonstration placeholders (DEMO); their sentiment labels are demonstration-only and are not an AI assessment of real news.", demo() ? "demo" : ""), list),
      actions: [count] });
    p.el.style.flex = "1 1 0";
    root.append(h("div", { class: "ws" },
      h("div", { class: "ws-head" }, h("h1", {}, "News & Sentiment"), h("span", { class: "desc" }, "Global financial news with explicit provenance"),
        h("span", { class: "spacer" }), feedStatus),
      h("div", { class: "toolbar" }, sel("All assets", assets, "asset"), sel("All regions", regions, "region"), sel("All categories", cats, "category"), sel("All sources", sources, "source"), search, dateNote),
      p.el));
    render();
    return () => {};
  },
};
