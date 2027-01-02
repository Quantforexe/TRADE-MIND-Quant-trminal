// Workspace registry. Each workspace is { id, title, icon, mount(root, ctx) -> cleanup|null }.
// ctx = { me, navigate(id, arg), toast(message, kind), arg }.
import overview from "./overview.js";
import markets from "./markets.js";
import world from "./world.js";
import macro from "./macro.js";
import news from "./news.js";
import quant from "./quant.js";
import qml from "./qml.js";
import portfolio from "./portfolio.js";
import ai from "./ai.js";
import api from "./api.js";
import settings from "./settings.js";

export const WORKSPACES = {
  overview, markets, world, macro, news, quant, qml, portfolio, ai, api, settings,
};

export const WORKSPACE_ORDER = ["overview", "markets", "world", "macro", "news", "quant", "qml", "portfolio", "ai", "api", "settings"];
