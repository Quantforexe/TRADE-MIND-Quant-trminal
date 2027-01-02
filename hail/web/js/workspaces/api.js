// API Dock — every external integration with its real configuration and connection status. Credentials are never
// shown: only the environment-variable name that supplies them and whether a value is present.
import { api, describe } from "../core/api.js";
import { h, fmt, badge, notice, empty, metric, dataTable } from "../core/dom.js";
import { panel } from "../core/panel.js";

const PLANNED = [
  { name: "News feed", purpose: "Headlines for News & Sentiment", env: null },
  { name: "Economic calendar", purpose: "Release calendar for Macro & Economics", env: null },
  { name: "World intelligence feed", purpose: "Geopolitical / macro event wire", env: null },
  { name: "Brokerage / custody", purpose: "Positions and order routing", env: null },
];

export default {
  id: "api", title: "API Dock", icon: "api",
  mount(root, ctx) {
    const isAdmin = ctx.me.role === "admin";
    const marketBody = h("div", {}), aiBody = h("div", {}), testBody = h("div", {});
    const marketPanel = panel({ title: "Market data & macro providers", status: "unavailable", statusText: "Loading", body: marketBody });
    const aiPanel = panel({ title: "AI model providers", status: "unavailable", statusText: "Loading", body: aiBody });
    const plannedPanel = panel({ title: "Not yet integrated", status: "unavailable", statusText: "Planned · no provider", body: h("div", {}, h("div", { class: "metrics" },
      ...PLANNED.map((p) => metric(p.name, "Not configured", p.purpose))),
      notice("These integrations do not exist in this build. Workspaces that depend on them say so explicitly and never substitute fabricated content.", "")) });
    const testPanel = panel({ title: "Connection tests", status: null, body: testBody, maximizable: false });

    const load = async () => {
      try {
        const r = await api("GET", "/api/terminal/providers");
        const live = r.market.filter((m) => m.status === "configured").length;
        marketPanel.setStatus(live ? "ok" : "unavailable", `${live}/${r.market.length} configured`);
        marketBody.replaceChildren(h("div", { class: "metrics" }, ...r.market.map((m) => h("div", { class: `metric ${m.status === "configured" ? "" : "demo"}` },
          h("div", { class: "l" }, m.name), h("div", { class: "v", style: { fontSize: "13px" } }, m.purpose),
          h("div", { class: "s" }, m.credential_env ? `Credential: ${m.credential_env} ${m.status === "configured" ? "(present)" : "(missing)"}` : m.credential),
          h("div", { style: { marginTop: "6px" } }, badge(m.status === "configured" ? "ok" : "unavailable", m.status === "configured" ? "Configured" : "Not configured"))))),
          h("div", { class: "small muted", style: { marginTop: "8px" } }, `Checked ${fmt.dateTime(r.as_of)}. Configuration status only — run a connection test to verify a provider responds.`));
      } catch (err) { marketPanel.setStatus("error", "Error"); marketBody.replaceChildren(notice(`Provider status unavailable: ${describe(err)}`, "error")); }
      try {
        const r = await api("GET", "/api/agents/providers");
        aiPanel.setStatus(r.providers.length ? "ok" : "unavailable", r.providers.length ? `${r.providers.length} configured` : "None configured");
        aiBody.replaceChildren(...(r.providers.length ? [h("table", { class: "tbl compact" }, h("thead", {}, h("tr", {}, h("th", {}, "Provider"), h("th", {}, "Model"), h("th", {}, "Role"))),
          h("tbody", {}, ...r.providers.map((p) => h("tr", {}, h("td", {}, p.provider), h("td", { class: "mono" }, p.model_id), h("td", {}, h("span", { class: "tag" }, p.role))))))] : [empty("No AI provider configured", "Set HAIL_AI_PROVIDERS (URL, model and the name of the environment variable holding the key) to enable model-backed tasks.")]),
          h("div", { class: "small muted", style: { marginTop: "8px" } }, "Configured through HAIL_AI_PROVIDERS; API keys are read from the environment by name and are never displayed or stored by the terminal."));
      } catch (err) { aiPanel.setStatus("error", "Error"); aiBody.replaceChildren(notice(`AI provider status unavailable: ${describe(err)}`, "error")); }
    };
    load();

    const runTest = async (includeAi, btn) => {
      btn.disabled = true; testPanel.setStatus("unavailable", "Testing…");
      testBody.replaceChildren(h("div", { class: "skeleton", style: { height: "60px" } }));
      try {
        const r = await api("POST", `/api/admin/providers/test${includeAi ? "?include_ai=true" : ""}`);
        const ok = r.tests.every((t) => t.status === "live") && r.ai.every((t) => t.status === "live");
        testPanel.setStatus(ok ? "ok" : "warn", ok ? "All responded" : "Issues found");
        testBody.replaceChildren(h("table", { class: "tbl compact" }, h("thead", {}, h("tr", {}, h("th", {}, "Provider"), h("th", {}, "Result"), h("th", {}, "Detail"), h("th", { class: "right" }, "Latency"))),
          h("tbody", {}, ...[...r.tests, ...r.ai].map((t) => h("tr", {}, h("td", {}, t.provider, t.model_id ? h("span", { class: "muted small", style: { marginLeft: "6px" } }, t.model_id) : null),
            h("td", {}, badge(t.status, t.status === "live" ? "Responding" : t.status === "unavailable" ? "Not configured" : "Error")), h("td", { class: "small muted" }, t.detail), h("td", { class: "right num" }, t.ms != null ? `${t.ms} ms` : "—"))))),
          h("div", { class: "small muted", style: { marginTop: "6px" } }, `${r.cached ? "Cached result · " : ""}${fmt.dateTime(r.as_of)}${r.ai_note ? ` · ${r.ai_note}` : ""}`));
      } catch (err) { testPanel.setStatus("error", "Error"); testBody.replaceChildren(notice(`Connection test failed: ${describe(err)}`, "error")); }
      finally { btn.disabled = false; }
    };
    if (isAdmin) {
      const dataBtn = h("button", { class: "btn primary", type: "button", onclick: () => runTest(false, dataBtn) }, "Test data providers");
      const aiBtn = h("button", { class: "btn", type: "button", onclick: () => runTest(true, aiBtn) }, "Test data + AI providers");
      testBody.replaceChildren(h("div", { class: "toolbar" }, dataBtn, aiBtn, h("span", { class: "spacer" }),
        h("span", { class: "small muted" }, "The AI test sends one minimal completion to each configured model and consumes provider quota.")),
        empty("No test run this session", "Results show whether each provider actually responds; they are cached for 60 seconds."));
    } else testBody.replaceChildren(notice("Connection tests are available to administrators only.", ""));

    marketPanel.el.style.flex = "1 1 0"; aiPanel.el.style.flex = "1 1 0";
    plannedPanel.el.style.flex = "0 0 34%"; testPanel.el.style.flex = "0 0 30%";
    root.append(h("div", { class: "ws" },
      h("div", { class: "ws-head" }, h("h1", {}, "API Dock"), h("span", { class: "desc" }, "Data providers · AI providers · connection status"),
        h("span", { class: "spacer" }), badge("ok", "Secrets never displayed")),
      h("div", { class: "row", style: { flex: "1" } }, h("div", { class: "col", style: { flex: "1 1 0" } }, marketPanel.el), aiPanel.el, plannedPanel.el),
      testPanel.el));
    return () => {};
  },
};
