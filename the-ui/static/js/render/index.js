import { h, mount, loadingState, emptyState, errorState } from "./util.js";
import { getState, setState, patch } from "../state.js";
import { navigate } from "../router.js";

let warmStarted = false;

export function renderIndex(state) {
  const el = document.getElementById("page-index");
  if (!el) return;

  warmIndexer();

  const draft = state.retrieval.draft || "";
  const lastQuery = state.retrieval.query || "";
  const results = state.retrieval.results || [];
  const searching = !!state.retrieval.searching;
  const error = state.retrieval.error;

  let resultsBody;
  if (searching) resultsBody = loadingState("Searching the live experiment…");
  else if (error) resultsBody = errorState(error);
  else if (lastQuery && !results.length) resultsBody = emptyState(`No results for “${lastQuery}”.`);
  else if (!lastQuery) resultsBody = emptyState("Type a query and press Enter to search the embedding store.");
  else resultsBody = results.map(resultCard);

  mount(
    el,
    h("header", { class: "page-head" }, [
      h("div", { class: "page-head-main" }, [
        h("h1", { class: "page-title" }, "Search"),
        h("span", { class: "page-sub" }, "Dense retrieval over the live experiment — click a result to open it."),
      ]),
      h("div", { class: "page-head-actions" }, [
        h("span", { class: "pill accent" }, "dense · k=8"),
        h("span", { class: "chip" }, `live · ${state.liveExperiment || "baseline"}`),
      ]),
    ]),

    h("section", { class: "search-grid" }, [
      h("div", { class: "panel" }, [
        h("div", { class: "panel-head" }, [
          h("h2", {}, "Recipe"),
          h("span", { class: "mini" }, "live"),
        ]),
        h("div", { class: "panel-body" }, [
          h("div", { class: "config-list" }, [
            configItem("Embedder", "bge-small-en-v1.5", "Sentence-transformer baseline. 384-dim vectors, normalized at index time."),
            configItem("Chunking", "one_per_extraction", "One vector per extraction unit — heading-aware boundaries from the crawler's TOC pass."),
            configItem("Store", "pgvector", "Postgres with the pgvector extension. Cosine distance."),
            configItem("Retriever", "dense", "Pure dense retrieval over the live experiment."),
          ]),
        ]),
      ]),

      h("div", { class: "panel query-panel" }, [
        h("div", { class: "query-bar" }, [
          h("input", {
            class: "input",
            placeholder: "e.g. what does Kant mean by the categorical imperative?",
            value: draft,
            disabled: searching,
            oninput: (e) => patch("retrieval", { draft: e.target.value }),
            onkeydown: (e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                runSearch();
              }
            },
          }),
          h("button", {
            class: "btn btn-primary",
            disabled: searching || !draft.trim(),
            onclick: () => runSearch(),
          }, searching ? "…" : "Search"),
        ]),
        h("div", { class: "results" }, Array.isArray(resultsBody) ? resultsBody : [resultsBody]),
      ]),
    ]),
  );
}

function warmIndexer() {
  if (warmStarted) return;
  warmStarted = true;
  window.knowbaseDesktop?.indexer?.start?.().catch((e) => {
    console.warn("indexer start failed:", e?.message || e);
  });
}

async function runSearch() {
  const s = getState();
  const text = (s.retrieval.draft || "").trim();
  if (!text || s.retrieval.searching) return;
  patch("retrieval", { query: text, searching: true, error: null, results: [] });
  try {
    const results = await window.knowbaseDesktop.indexer.search(text, 8, null);
    patch("retrieval", { searching: false, results });
  } catch (e) {
    patch("retrieval", { searching: false, error: String(e?.message || e), results: [] });
  }
}

function resultCard(r) {
  const tone = r.score >= 0.75 ? "good" : r.score >= 0.65 ? "info" : "warn";
  return h("div", {
    class: "result",
    title: "Open in viewer",
    onclick: () => jumpToResult(r),
  }, [
    h("div", { class: "result-head" }, [
      h("span", { class: "result-title" }, r.heading || "(untitled)"),
      h("span", { class: `badge ${tone}` }, `score ${r.score.toFixed(3)}`),
    ]),
    h("div", { class: "result-meta" }, [
      h("span", {}, r.book_title || ""),
      h("span", { class: "dot" }, "·"),
      h("span", {}, formatPageRange(r.page_start, r.page_end)),
    ]),
    h("p", { class: "result-snippet" }, (r.text || "").slice(0, 320)),
  ]);
}

function formatPageRange(s, e) {
  if (!s) return "p. ?";
  if (!e || e === s) return `p. ${s}`;
  return `pp. ${s}–${e}`;
}

function jumpToResult(r) {
  setState({ selectedBookId: r.book_id, selectedExtractionId: null });
  navigate("viewer");
  const tryPick = () => {
    const ext = getState().extractionsByBook[r.book_id];
    if (!ext?.length) return false;
    let idx = ext.findIndex((x) => x.extraction_id === r.extraction_id);
    if (idx < 0) {
      idx = ext.findIndex((x) =>
        x.page_start && x.page_end &&
        r.page_start >= x.page_start && r.page_start <= x.page_end &&
        (x.heading || "") === (r.heading || ""));
    }
    if (idx < 0) {
      idx = ext.findIndex((x) =>
        x.page_start && x.page_end &&
        r.page_start >= x.page_start && r.page_start <= x.page_end);
    }
    if (idx >= 0) setState({ selectedExtractionId: idx });
    return idx >= 0;
  };
  if (!tryPick()) {
    let attempts = 0;
    const t = setInterval(() => {
      attempts += 1;
      if (tryPick() || attempts > 20) clearInterval(t);
    }, 150);
  }
}

function configItem(label, value, note) {
  return h("div", { class: "config-item" }, [
    h("div", { class: "config-item-top" }, [
      h("span", { class: "config-label" }, label),
      h("span", { class: "config-value" }, value),
    ]),
    h("p", { class: "config-note" }, note),
  ]);
}
