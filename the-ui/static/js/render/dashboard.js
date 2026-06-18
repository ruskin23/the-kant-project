import { h, mount, loadingState, errorState } from "./util.js";
import { navigate } from "../router.js";
import { setState } from "../state.js";

export function renderDashboard(state) {
  const el = document.getElementById("page-dashboard");
  if (!el) return;

  const totalExtractions = state.books.reduce((n, b) => n + Number(b.extraction_count || 0), 0);
  const totalPages = state.books.reduce((n, b) => n + Number(b.total_pages || 0), 0);
  const signals = state.dashboard?.signals;
  const dashErr = state.errors.dashboard;
  const dashLoading = state.loading.dashboard;
  const live = signals?.liveExperiment || state.liveExperiment || "—";

  let signalsBody;
  if (dashErr) signalsBody = errorState(dashErr);
  else if (!signals) signalsBody = loadingState("Loading module signals…");
  else signalsBody = renderSignals(signals, state);

  mount(
    el,
    h("header", { class: "page-head" }, [
      h("div", { class: "page-head-main" }, [
        h("h1", { class: "page-title" }, "Dashboard"),
        h("span", { class: "page-sub" }, "Live state of the crawler → indexer → agent pipeline."),
      ]),
    ]),

    h("section", { class: "dash-stats" }, [
      statCard("Books", formatN(state.books.length)),
      statCard("Extractions", formatN(totalExtractions)),
      statCard("Pages", formatN(totalPages)),
      statCard("Live experiment", live, true),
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
      Number(crawl.failed_segmentation || 0) > 0 ? "risk" : Number(crawl.pending_segmentation || 0) > 0 ? "warn" : "good",
      Number(crawl.pending_segmentation || 0) > 0 ? "pending" : "idle",
    ),
    moduleRow(
      "Indexer",
      summarize([
        `${embed.runs_processed ?? 0} runs processed`,
        signals.liveExperiment ? `live ${signals.liveExperiment}` : "no live experiment",
        embed.last_run_finished_age_s != null ? `last embed ${ageStr(embed.last_run_finished_age_s)}` : null,
        Number(embed.runs_failed || 0) > 0 ? `${embed.runs_failed} failed` : null,
        Number(crawl.pending_embedding || 0) > 0 ? `${crawl.pending_embedding} pending` : null,
      ]),
      Number(embed.runs_failed || 0) > 0 ? "risk" : signals.liveExperiment ? "good" : "warn",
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
      "Interface",
      "Electron renderer speaking IPC to Postgres and the agent / indexer subprocesses.",
      "info",
      "online",
    ),
  ];

  return h("section", { class: "dash-grid" }, [
    panel("Modules", "live", h("div", { class: "list" }, moduleRows)),
    panel(
      "Recent sources",
      String(signals.recentFiles?.length || 0),
      (signals.recentFiles || []).length
        ? h("div", { class: "list" }, signals.recentFiles.map(sourceRow))
        : h("div", { class: "state" }, "No sources yet."),
    ),
    panel(
      "Recent extractions",
      String(signals.recentExtractions?.length || 0),
      (signals.recentExtractions || []).length
        ? h("div", { class: "list" }, signals.recentExtractions.map((e) => extractionRow(e, state)))
        : h("div", { class: "state" }, "No extractions yet."),
    ),
  ]);
}

function panel(title, mini, body) {
  return h("div", { class: "panel" }, [
    h("div", { class: "panel-head" }, [
      h("h2", {}, title),
      h("span", { class: "mini" }, mini),
    ]),
    h("div", { class: "panel-body" }, [body]),
  ]);
}

function statCard(label, value, accent) {
  return h("div", { class: `stat ${accent ? "stat-accent" : ""}`.trim() }, [
    h("span", { class: "stat-value", title: value }, value),
    h("span", { class: "stat-label" }, label),
  ]);
}

function summarize(parts) {
  return parts.filter(Boolean).join(" · ");
}

function moduleRow(name, note, tone, label) {
  return h("div", { class: "row" }, [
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
    : "warn";
  return h("div", { class: "row" }, [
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
    class: "row clickable",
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
  const v = Number(n);
  if (!Number.isFinite(v)) return String(n);
  if (v < 1000) return String(v);
  return v.toLocaleString("en-US");
}
