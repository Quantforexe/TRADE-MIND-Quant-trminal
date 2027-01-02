// Demonstration content. Every object carries demo: true and the interface labels it DEMO at all times.
// Nothing here is a real event, headline, release, position or price. It exists so the workstation can be
// demonstrated and reviewed before live providers are connected; it is never shown as live information.

export const DEMO_EVENTS = [
  { id: "e1", category: "Geopolitical", title: "Trade-policy talks scheduled between major economies", location: "Geneva", country: "Switzerland", lat: 46.2, lon: 6.1,
    summary: "Demonstration item: delegations are expected to discuss tariff schedules and export controls. Market relevance is illustrative only.",
    source: "Demo intelligence feed", time: "07:40", relevance: "FX, equities" },
  { id: "e2", category: "Central bank", title: "Policy decision press conference (demo)", location: "Frankfurt", country: "Germany", lat: 50.1, lon: 8.7,
    summary: "Demonstration item: a rate decision and accompanying statement, followed by a press conference.", source: "Demo intelligence feed", time: "12:15", relevance: "EUR, bonds" },
  { id: "e3", category: "Economic", title: "Inflation print preview (demo)", location: "Washington, D.C.", country: "United States", lat: 38.9, lon: -77.0,
    summary: "Demonstration item: a consumer-price release with forecast and previous values shown as placeholders.", source: "Demo intelligence feed", time: "13:30", relevance: "USD, rates" },
  { id: "e4", category: "Energy", title: "Crude inventory estimate (demo)", location: "New York", country: "United States", lat: 40.7, lon: -74.0,
    summary: "Demonstration item: weekly storage estimates for crude and refined products.", source: "Demo intelligence feed", time: "15:30", relevance: "Energy" },
  { id: "e5", category: "Financial", title: "Sovereign-bond auction announcement (demo)", location: "Tokyo", country: "Japan", lat: 35.7, lon: 139.7,
    summary: "Demonstration item: a scheduled government-bond auction with conventional maturities.", source: "Demo intelligence feed", time: "03:05", relevance: "JPY, yields" },
  { id: "e6", category: "Central bank", title: "Monetary policy meeting minutes (demo)", location: "London", country: "United Kingdom", lat: 51.5, lon: -0.1,
    summary: "Demonstration item: minutes of the most recent policy meeting, including the vote split.", source: "Demo intelligence feed", time: "09:30", relevance: "GBP, gilts" },
  { id: "e7", category: "Geopolitical", title: "Regional election monitoring (demo)", location: "Brasília", country: "Brazil", lat: -15.8, lon: -47.9,
    summary: "Demonstration item: an election period with potential fiscal implications.", source: "Demo intelligence feed", time: "11:00", relevance: "EM FX" },
  { id: "e8", category: "Energy", title: "LNG maintenance schedule update (demo)", location: "Perth", country: "Australia", lat: -31.9, lon: 115.9,
    summary: "Demonstration item: planned maintenance at a liquefaction facility.", source: "Demo intelligence feed", time: "22:10", relevance: "Natural gas" },
  { id: "e9", category: "Economic", title: "Employment survey release (demo)", location: "Ottawa", country: "Canada", lat: 45.4, lon: -75.7,
    summary: "Demonstration item: a monthly labour-force survey.", source: "Demo intelligence feed", time: "13:30", relevance: "CAD" },
  { id: "e10", category: "Financial", title: "Index rebalancing effective date (demo)", location: "Hong Kong", country: "China", lat: 22.3, lon: 114.2,
    summary: "Demonstration item: quarterly review changes take effect at the open.", source: "Demo intelligence feed", time: "01:00", relevance: "Equities" },
].map((e) => ({ ...e, demo: true }));

export const EVENT_CATEGORIES = ["Geopolitical", "Economic", "Financial", "Energy", "Central bank"];

export const DEMO_HEADLINES = [
  { id: "n1", headline: "Sample headline: majors trade in narrow ranges ahead of data", source: "Demo newswire", time: "07:52", category: "Forex", asset: "EUR/USD", region: "Global", sentiment: "neutral" },
  { id: "n2", headline: "Sample headline: precious metals hold near recent highs", source: "Demo newswire", time: "07:31", category: "Commodities", asset: "XAU/USD", region: "Global", sentiment: "positive" },
  { id: "n3", headline: "Sample headline: technology shares lead a broad advance", source: "Demo newswire", time: "06:58", category: "Equities", asset: "NASDAQ", region: "United States", sentiment: "positive" },
  { id: "n4", headline: "Sample headline: policy makers reiterate data-dependent stance", source: "Demo newswire", time: "06:12", category: "Central banks", asset: "USD", region: "United States", sentiment: "neutral" },
  { id: "n5", headline: "Sample headline: crude extends decline on inventory expectations", source: "Demo newswire", time: "05:47", category: "Commodities", asset: "WTI", region: "Global", sentiment: "negative" },
  { id: "n6", headline: "Sample headline: yields edge higher at the long end", source: "Demo newswire", time: "05:20", category: "Economy", asset: "US10Y", region: "United States", sentiment: "neutral" },
  { id: "n7", headline: "Sample headline: trade negotiations continue behind closed doors", source: "Demo newswire", time: "04:55", category: "Geopolitics", asset: "DXY", region: "Asia", sentiment: "neutral" },
  { id: "n8", headline: "Sample headline: digital assets consolidate after volatile session", source: "Demo newswire", time: "04:10", category: "Crypto", asset: "BTC/USD", region: "Global", sentiment: "neutral" },
  { id: "n9", headline: "Sample headline: European bourses open mixed", source: "Demo newswire", time: "08:01", category: "Equities", asset: "DAX", region: "Europe", sentiment: "neutral" },
  { id: "n10", headline: "Sample headline: yen firms as yields steady", source: "Demo newswire", time: "03:33", category: "Forex", asset: "USD/JPY", region: "Japan", sentiment: "neutral" },
  { id: "n11", headline: "Sample headline: copper steadies after supply update", source: "Demo newswire", time: "02:48", category: "Commodities", asset: "HG", region: "Global", sentiment: "positive" },
  { id: "n12", headline: "Sample headline: consumer confidence survey beats expectations (illustrative)", source: "Demo newswire", time: "02:05", category: "Economy", asset: "USD", region: "United States", sentiment: "positive" },
].map((n) => ({ ...n, demo: true, summary: "Demonstration summary: this text is placeholder content used to review the layout of the news workspace. No news provider is connected." }));

export const DEMO_CALENDAR = [
  { id: "c1", event: "CPI (demo)", country: "United States", currency: "USD", time: "13:30", importance: "high", previous: "0.3%", forecast: "0.3%", actual: null, category: "Inflation" },
  { id: "c2", event: "Policy rate decision (demo)", country: "Euro area", currency: "EUR", time: "12:15", importance: "high", previous: "—", forecast: "—", actual: null, category: "Monetary policy" },
  { id: "c3", event: "Retail sales (demo)", country: "United Kingdom", currency: "GBP", time: "07:00", importance: "medium", previous: "0.2%", forecast: "0.3%", actual: null, category: "Consumption" },
  { id: "c4", event: "Unemployment rate (demo)", country: "Australia", currency: "AUD", time: "00:30", importance: "medium", previous: "4.1%", forecast: "4.1%", actual: null, category: "Labour" },
  { id: "c5", event: "Industrial production (demo)", country: "Japan", currency: "JPY", time: "05:00", importance: "low", previous: "0.1%", forecast: "0.2%", actual: null, category: "Activity" },
  { id: "c6", event: "GDP flash (demo)", country: "Canada", currency: "CAD", time: "13:30", importance: "high", previous: "0.4%", forecast: "0.3%", actual: null, category: "Growth" },
  { id: "c7", event: "Consumer confidence (demo)", country: "Germany", currency: "EUR", time: "09:00", importance: "low", previous: "88.5", forecast: "89.0", actual: null, category: "Sentiment" },
  { id: "c8", event: "Treasury auction (demo)", country: "United States", currency: "USD", time: "17:00", importance: "low", previous: "—", forecast: "—", actual: null, category: "Bonds" },
].map((c) => ({ ...c, demo: true, source: "Demo calendar (placeholder)" }));

export const DEMO_POSITIONS = [
  { symbol: "XAU/USD", side: "Long", size: 2.0, entry: 3540.00, mark: 3575.90, pnl: 71.80, pnlPct: 1.01, exposure: 7151.80 },
  { symbol: "EUR/USD", side: "Short", size: 100000, entry: 1.1720, mark: 1.1685, pnl: 35.00, pnlPct: 0.30, exposure: 116850 },
  { symbol: "GBP/JPY", side: "Long", size: 50000, entry: 191.40, mark: 192.05, pnl: 32.50, pnlPct: 0.34, exposure: 96025 },
  { symbol: "BTC/USD", side: "Long", size: 0.25, entry: 93500, mark: 96100, pnl: 650.00, pnlPct: 2.78, exposure: 24025 },
  { symbol: "US 10Y", side: "Short", size: 5, entry: 5.12, mark: 5.06, pnl: 30.00, pnlPct: 1.17, exposure: 5060 },
  { symbol: "SPX", side: "Long", size: 2, entry: 6820.00, mark: 6845.50, pnl: 51.00, pnlPct: 0.37, exposure: 13691 },
  { symbol: "WTI", side: "Short", size: 3, entry: 61.20, mark: 60.75, pnl: 135.00, pnlPct: 0.73, exposure: 18225 },
  { symbol: "AUD/USD", side: "Long", size: 80000, entry: 0.6410, mark: 0.6395, pnl: -12.00, pnlPct: -0.23, exposure: 51160 },
].map((p) => ({ ...p, demo: true }));
