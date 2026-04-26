import { h, mount, loadingState, errorState } from "./util.js";
import { navigate } from "../router.js";
import { setState } from "../state.js";

export function renderDashboard(state) {
  const el = document.getElementById("page-dashboard");
  if (!el) return;

  const totalExtractions = state.books.reduce(
    (n, b) => n + Number(b.extraction_count || 0),
    0,
  );
  const totalPages = state.books.reduce(
    (n, b) => n + Number(b.total_pages || 0),
    0,
  );
  const signals = state.dashboard?.signals;
  const dashErr = state.errors.dashboard;
  const dashLoading = state.loading.dashboard;

  let signalsBody;
  if (dashLoading && !signals) signalsBody = loadingState("Loading module signals…");
  else if (dashErr) signalsBody = errorState(dashErr);
  else if (!signals) signalsBody = loadingState("Loading module signals…");
  else signalsBody = renderSignals(signals, state);

  mount(
    el,
    h("section", { class: "dashboard-hero" }, [
      h("div", { class: "panel dashboard-hero-card" }, [
        h("span", { class: "eyebrow" }, "Reliquary // Overview"),
        h("h1", { class: "dashboard-hero-title" }, "Local control room for the library."),
        h("p", { class: "page-lede" },
          "Crawler ingests PDFs into Postgres. Indexer embeds them into the live experiment. Agent answers grounded questions over those embeddings. This dashboard reflects what's actually in the database right now."),
        h("div", { class: "hero-pills" }, [
          h("span", { class: "pill pill-gold" }, `Books · ${state.books.length}`),
          h("span", { class: "pill pill-teal" }, `Extractions · ${formatN(totalExtractions)}`),
          h("span", { class: "pill pill-sky" }, `Pages · ${formatN(totalPages)}`),
          h("span", { class: "pill" }, `Live · ${signals?.liveExperiment || "—"}`),
        ]),
        h("div", { style: "display:flex;gap:8px;margin-top:14px;flex-wrap:wrap;" }, [
          quickLink("Library", "library"),
          quickLink("Viewer", "viewer"),
          quickLink("Index", "index"),
          quickLink("Chat", "chat"),
        ]),
      ]),
    ]),
    signalsBody,
  );
}

function renderSignals(signals, state) {
  const crawl = signals.crawl || {};
  const embed = signals.embed || {};
  const agent = signals.agentSessions || {};

  const moduleRows = [
    moduleRow(
      "Crawler",
      summarize([
        `${crawl.total_files ?? 0} sources tracked`,
        crawl.last_discovery_age_s != null ? `last scan ${ageStr(crawl.last_discovery_age_s)}` : "no scans yet",
        Number(crawl.pending_segmentation || 0) > 0 ? `${crawl.pending_segmentation} pending` : null,
        Number(crawl.failed_segmentation || 0) > 0 ? `${crawl.failed_segmentation} failed` : null,
      ]),
      Number(crawl.failed_segmentation || 0) > 0 ? "risk" : Number(crawl.pending_segmentation || 0) > 0 ? "warm" : "good",
      Number(crawl.pending_segmentation || 0) > 0 ? "pending" : "idle",
    ),
    moduleRow(
      "Indexer",
      summarize([
        `${embed.runs_processed ?? 0} runs processed`,
        signals.liveExperiment ? `live experiment ${signals.liveExperiment}` : "no live experiment",
        embed.last_run_finished_age_s != null ? `last embed ${ageStr(embed.last_run_finished_age_s)}` : null,
        Number(embed.runs_failed || 0) > 0 ? `${embed.runs_failed} failed` : null,
        Number(crawl.pending_embedding || 0) > 0 ? `${crawl.pending_embedding} pending` : null,
      ]),
      Number(embed.runs_failed || 0) > 0 ? "risk" : signals.liveExperiment ? "good" : "warm",
      signals.liveExperiment ? "live" : "no live",
    ),
    moduleRow(
      "Agent",
      summarize([
        `${agent.total ?? 0} sessions`,
        agent.last_active_age_s != null ? `last turn ${ageStr(agent.last_active_age_s)}` : "never used",
      ]),
      "good",
      "ready",
    ),
    moduleRow(
      "UI",
      "Electron renderer (vanilla JS) speaking IPC to Postgres and the agent/indexer subprocesses.",
      "sky",
      "online",
    ),
  ];

  return h("section", { class: "dashboard-grid" }, [
    h("div", { class: "panel dense" }, [
      h("div", { class: "panel-head" }, [
        h("h2", {}, "Modules"),
        h("span", { class: "mini" }, "live"),
      ]),
      h("div", { class: "panel-body" }, [
        h("div", { class: "dashboard-list" }, moduleRows),
      ]),
    ]),

    h("div", { class: "panel dense" }, [
      h("div", { class: "panel-head" }, [
        h("h2", {}, "Recent sources"),
        h("span", { class: "mini" }, `${signals.recentFiles?.length || 0}`),
      ]),
      h("div", { class: "panel-body" }, [
        h("div", { class: "dashboard-list" },
          (signals.recentFiles || []).map((f) => sourceRow(f)),
        ),
      ]),
    ]),

    h("div", { class: "panel dense" }, [
      h("div", { class: "panel-head" }, [
        h("h2", {}, "Recent extractions"),
        h("span", { class: "mini" }, `${signals.recentExtractions?.length || 0}`),
      ]),
      h("div", { class: "panel-body" }, [
        h("div", { class: "dashboard-list" },
          (signals.recentExtractions || []).map((e) => extractionRow(e, state)),
        ),
      ]),
    ]),
  ]);
}

function quickLink(label, route) {
  return h("button", {
    class: "btn",
    onclick: () => navigate(route),
  }, label);
}

function summarize(parts) {
  return parts.filter(Boolean).join(" · ");
}

function moduleRow(name, note, tone, label) {
  return h("div", { class: "row module-row" }, [
    h("div", { class: "row-top" }, [
      h("span", { class: "row-title" }, name),
      h("span", { class: `badge ${tone}` }, label),
    ]),
    h("p", { class: "row-note" }, note),
  ]);
}

function sourceRow(f) {
  const tone = f.embedding_status === "failed" ? "risk"
    : f.embedding_status === "processed" ? "good"
    : "warm";
  return h("div", { class: "row notice-row" }, [
    h("div", { class: "row-top" }, [
      h("span", { class: "row-title" }, f.book_title || f.normalized_name || f.file_name),
      h("span", { class: `badge ${tone}` }, f.embedding_status),
    ]),
    h("p", { class: "row-note" }, summarize([
      `seg ${f.segmentation_status}`,
      f.embedded_age_s != null ? `embedded ${ageStr(f.embedded_age_s)}` : null,
      f.segmented_age_s != null ? `segmented ${ageStr(f.segmented_age_s)}` : null,
      f.discovered_age_s != null ? `discovered ${ageStr(f.discovered_age_s)}` : null,
    ])),
  ]);
}

function extractionRow(e, state) {
  return h("div", {
    class: "row notice-row",
    style: "cursor:pointer;",
    title: "Open in viewer",
    onclick: () => {
      const book = state.books.find((b) => b.title === e.book_title);
      if (!book) return;
      setState({ selectedBookId: book.id, selectedExtractionId: null });
      navigate("viewer");
    },
  }, [
    h("div", { class: "row-top" }, [
      h("span", { class: "row-title" }, e.heading || "(untitled)"),
      h("span", { class: "badge" }, `L${e.level || 1}`),
    ]),
    h("p", { class: "row-note" }, `${e.book_title} · ${pageRange(e.page_start, e.page_end)}`),
  ]);
}

function pageRange(s, e) {
  if (!s) return "p. ?";
  if (!e || e === s) return `p. ${s}`;
  return `pp. ${s}–${e}`;
}

function ageStr(seconds) {
  const s = Math.max(0, Number(seconds));
  if (s < 60) return `${Math.floor(s)}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 86400 * 30) return `${Math.floor(s / 86400)}d ago`;
  return `${Math.floor(s / (86400 * 30))}mo ago`;
}

function formatN(n) {
  if (n < 1000) return String(n);
  return Number(n).toLocaleString("en-US");
}
