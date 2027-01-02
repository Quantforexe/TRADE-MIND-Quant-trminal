// TradeMind web client — core helpers (no build step; ES modules served from /static/js).
export const SVG_NS = "http://www.w3.org/2000/svg";

export const ICONS = {
  overview: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  markets: "M7 5v14M17 5v14M4 9h6v6H4zM14 6h6v8h-6z",
  world: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c3 3.5 3 14 0 18M12 3c-3 3.5-3 14 0 18",
  macro: "M3 20h18M5 16l4-5 3 3 5-7 2 3",
  news: "M4 5h13v14H4zM17 8h3v10a1 1 0 0 1-1 1H6M7 9h7M7 12h7M7 15h4",
  quant: "M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3M8 15h8",
  qml: "M4 7l8-4 8 4-8 4zM4 12l8 4 8-4M4 17l8 4 8-4",
  portfolio: "M12 3v18M3 12h18M5 7h14v10H5z",
  ai: "M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3M7 7h10v10H7z",
  api: "M9 7V3M15 7V3M7 7h10v5a5 5 0 0 1-10 0zM12 17v4",
  settings: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1",
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4",
  bell: "M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 20a2 2 0 0 0 4 0",
  chevronDown: "M6 9l6 6 6-6", chevronRight: "M9 6l6 6-6 6", chevronLeft: "M15 6l-6 6 6 6",
  maximize: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5", minimize: "M5 12h14",
  refresh: "M20 12a8 8 0 1 1-2.3-5.7M20 4v5h-5",
  star: "M12 3l2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3 6.4 20.2l1.1-6.2L3 9.6l6.2-.9z",
  close: "M6 6l12 12M18 6L6 18",
  alert: "M12 3l10 18H2zM12 10v4M12 17v1",
  check: "M4 12l5 5L20 7", clock: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2",
  play: "M6 4l14 8-14 8z", filter: "M3 5h18l-7 8v6l-4 2v-8z",
  plus: "M12 5v14M5 12h14",
  lock: "M6 11h12v9H6zM8 11V7a4 4 0 0 1 8 0v4",
  database: "M12 3c5 0 8 1.3 8 3s-3 3-8 3-8-1.3-8-3 3-3 8-3zM4 6v12c0 1.7 3 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3 3 8 3s8-1.3 8-3",
  doc: "M6 3h9l4 4v14H6zM15 3v4h4M8 11h8M8 15h8",
  logout: "M10 4H5v16h5M14 8l4 4-4 4M18 12H9",
  user: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM4 21a8 8 0 0 1 16 0",
  activity: "M3 12h4l3-8 4 16 3-8h4", link: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
  layers: "M4 7l8-4 8 4-8 4zM4 12l8 4 8-4M4 17l8 4 8-4",
  info: "M12 8h.01M12 11v5M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14M10 11v6M14 11v6", external: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z", pin: "M12 21s-6-6-6-11a6 6 0 0 1 12 0c0 5-6 11-6 11zM12 7a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
};

export function icon(name, size = 16, cls = "") {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("width", size); svg.setAttribute("height", size);
  svg.setAttribute("fill", "none"); svg.setAttribute("stroke", "currentColor"); svg.setAttribute("stroke-width", "1.6");
  svg.setAttribute("stroke-linecap", "round"); svg.setAttribute("stroke-linejoin", "round");
  if (cls) svg.setAttribute("class", cls);
  const p = document.createElementNS(SVG_NS, "path"); p.setAttribute("d", ICONS[name] || ICONS.overview); svg.append(p);
  return svg;
}

export function brandMark(size = 26) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 32 32"); svg.setAttribute("width", size); svg.setAttribute("height", size);
  svg.setAttribute("class", "brand-mark");
  svg.innerHTML = `<rect x="1" y="1" width="30" height="30" rx="3" fill="#15181d" stroke="#343b46"/>
    <path d="M7 22V12" stroke="#e2a63d" stroke-width="2.6" stroke-linecap="round"/>
    <path d="M13 22V8" stroke="#dde1e6" stroke-width="2.6" stroke-linecap="round"/>
    <path d="M19 22V14" stroke="#43b387" stroke-width="2.6" stroke-linecap="round"/>
    <path d="M25 22V10" stroke="#a7b0bb" stroke-width="2.6" stroke-linecap="round"/>
    <path d="M6 17l6-5 6 3 8-7" fill="none" stroke="#e2a63d" stroke-width="1.2" opacity=".9"/>`;
  return svg;
}
