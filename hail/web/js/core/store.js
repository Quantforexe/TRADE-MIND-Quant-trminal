// Client-side state: persisted display preferences and tiny observable stores shared across workspaces.
const KEY = "trademind.prefs.v1";

const DEFAULTS = { demo: true, density: "comfortable", sidebar: true, splits: {}, watchlist: ["XAUUSD", "EURUSD", "SPX"] };

export const prefs = (() => {
  let data = {};
  try { data = { ...DEFAULTS, ...(JSON.parse(localStorage.getItem(KEY) || "{}")) }; } catch (e) { data = { ...DEFAULTS }; }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(data)); } catch (e) { /* storage unavailable */ } };
  return {
    get: (k) => data[k],
    set(k, v) { data[k] = v; save(); document.dispatchEvent(new CustomEvent("tm:prefs", { detail: { key: k, value: v } })); },
    all: () => ({ ...data }),
  };
})();

export function createStore(initial) {
  let state = initial;
  const subs = new Set();
  return {
    get: () => state,
    set(patch) { state = { ...state, ...patch }; subs.forEach((f) => f(state)); },
    subscribe(f) { subs.add(f); return () => subs.delete(f); },
  };
}

export const stores = {
  instruments: createStore({ list: [], byId: {}, categories: {}, ticker: [], loaded: false }),
  quotes: createStore({ items: {}, asOf: null, status: "loading", error: null }),   // id -> quote
  health: createStore({ data: null, status: "loading" }),
  providers: createStore({ list: [], test: null }),
  tasks: createStore({ tasks: [], approvals: [] }),
  layout: createStore({ splitRatios: prefs.get("splits") || {} }),
};

export function setSplitRatio(id, ratio) {
  const r = { ...(prefs.get("splits") || {}), [id]: ratio };
  prefs.set("splits", r);
  stores.layout.set({ splitRatios: r });
}
