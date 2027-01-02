// Panel container (collapse / expand / maximise) and the resizable two-pane splitter.
import { h } from "./dom.js";
import { icon } from "./icons.js";
import { setSplitRatio, stores } from "./store.js";

const STATUS_TEXT = { live: "Live", cached: "Cached", demo: "Demo", unavailable: "Unavailable", error: "Error",
                      ok: "OK", warn: "Warning", verified: "Verified study" };

export function panel({ title, status = null, statusText = null, body = null, foot = null, actions = [],
                        className = "", collapsed = false, maximizable = true, id = null }) {
  const statusEl = status ? h("span", { class: `badge ${status}` }, statusText || STATUS_TEXT[status] || status) : null;
  const bodyEl = body?.classList?.contains("panel-body") ? body : h("div", { class: "panel-body" }, body);   // a flush body is used directly so flex children can fill it
  let placeholder = null;
  const maxBtn = h("button", { class: "pbtn", title: "Maximise / restore", onclick: () => {
    const on = el.classList.toggle("max");
    maxBtn.replaceChildren(icon(on ? "minimize" : "maximize"));
    if (on) {                                       // keep the layout stable while the panel is maximised
      const r = el.getBoundingClientRect();
      const horizontal = el.parentElement?.classList.contains("h") || el.parentElement?.classList.contains("row");
      placeholder = h("div", { style: { flex: `0 0 ${Math.round(horizontal ? r.width : r.height)}px`, minHeight: "0" } });
      el.before(placeholder);
    } else if (placeholder) { placeholder.remove(); placeholder = null; }
    window.dispatchEvent(new Event("tm:resize"));
  } }, icon("maximize"));
  const colBtn = h("button", { class: "pbtn collapse", title: "Collapse / expand", onclick: () => {
    el.classList.toggle("collapsed");
    window.dispatchEvent(new Event("tm:resize"));
  } }, icon("chevronDown"));
  const el = h("section", { class: `panel ${className}`, id },
    h("header", { class: "panel-head" }, h("span", { class: "panel-title" }, title), h("span", { class: "spacer" }),
      statusEl, ...actions, colBtn, maximizable ? maxBtn : null),
    bodyEl, foot ? h("div", { class: "panel-foot" }, foot) : null);
  if (collapsed) el.classList.add("collapsed");
  return {
    el, body: bodyEl,
    setStatus(status, text) {
      if (!statusEl) return;
      statusEl.className = `badge ${status}`;
      statusEl.textContent = text || STATUS_TEXT[status] || status;
    },
    setFoot(nodes) { const f = el.querySelector(".panel-foot"); if (f) f.replaceChildren(...nodes); },
  };
}

export function split(a, b, { dir = "h", ratio = 0.6, id = null, min = 0.15, max = 0.85 } = {}) {
  const saved = id ? (stores.layout.get().splitRatios[id] ?? ratio) : ratio;
  const paneA = h("div", { class: "pane", style: { flex: `0 0 ${saved * 100}%` } }, a);
  const paneB = h("div", { class: "pane", style: { flex: "1 1 0" } }, b);
  const gutter = h("div", { class: "gutter", title: "Drag to resize" });
  const root = h("div", { class: `split ${dir}` }, paneA, gutter, paneB);
  let current = saved;
  gutter.addEventListener("pointerdown", (ev) => {
    ev.preventDefault();
    gutter.setPointerCapture(ev.pointerId);
    gutter.classList.add("active");
    document.body.classList.add("resizing");
    if (dir === "v") document.body.classList.add("v");
    const rect = root.getBoundingClientRect();
    const move = (e) => {
      const pos = dir === "h" ? (e.clientX - rect.left) / rect.width : (e.clientY - rect.top) / rect.height;
      current = Math.min(max, Math.max(min, pos));
      paneA.style.flex = `0 0 ${current * 100}%`;
      window.dispatchEvent(new Event("tm:resize"));
    };
    const up = () => {
      gutter.classList.remove("active");
      document.body.classList.remove("resizing", "v");
      gutter.removeEventListener("pointermove", move);
      gutter.removeEventListener("pointerup", up);
      gutter.removeEventListener("pointercancel", up);
      if (id) setSplitRatio(id, current);
      window.dispatchEvent(new Event("tm:resize"));
    };
    gutter.addEventListener("pointermove", move);
    gutter.addEventListener("pointerup", up);
    gutter.addEventListener("pointercancel", up);
  });
  return root;
}

/** Observe a container's size and call fn(width, height) — used by charts and the map. Returns a stop function. */
export function observeSize(el, fn) {
  const ro = new ResizeObserver((entries) => { for (const e of entries) fn(e.contentRect.width, e.contentRect.height); });
  ro.observe(el);
  return () => ro.disconnect();
}
