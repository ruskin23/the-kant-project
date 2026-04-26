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
  if (searching) {
    resultsBody = loadingState("Searching live experiment…");
  } else if (error) {
    resultsBody = errorState(error);
  } else if (lastQuery && !results.length) {
    resultsBody = emptyState(`No results for "${lastQuery}".`);
  } else if (!lastQuery) {
    resultsBody = emptyState("Type a query and press Enter.");
  } else {
    resultsBody = h("div", { class: "results-list" }, results.map(resultCard));
  }

  mount(
    el,
    h("header", { class: "page-head index-head" }, [
      h("div", { class: "index-title" }, [
        h("span", { class: "eyebrow" }, "Retriever laboratory"),
        h("h1", {}, "Live retrieval against the embedding store."),
        h("p", { class: "page-lede" },
          "Query the live experiment via the indexer's retriever (warm Python subprocess). Click any result to jump to the page in the viewer."),
      ]),
      h("div", { class: "index-chip-stack" }, [
        h("span", { class: "pill pill-gold" }, "dense search"),
        h("span", { class: "pill pill-teal" }, `live · ${state.liveExperiment || "baseline"}`),
      ]),
    ]),
    h("section", { class: "index-split" }, [
      h("div", { class: "panel dense" }, [
        h("div", { class: "panel-head" }, [
          h("h2", {}, "Index configuration"),
          h("span", { class: "mini" }, "live recipe"),
        ]),
        h("div", { class: "panel-body" }, [
          h("div", { class: "config-list" }, [
            configItem("Embedder", "bge-small-en-v1.5", "Sentence-transformer baseline. 384-dim float vectors, normalized at index time."),
            configItem("Chunk policy", "one_per_extraction", "One vector per extraction unit — heading-aware boundaries set by the crawler's TOC pass."),
            configItem("Vector store", "pgvector", "Postgres with pgvector extension. Cosine distance."),
            configItem("Retriever", "dense · k=8", "Pure dense retrieval over the live experiment."),
          ]),
        ]),
      ]),
      h("div", { class: "panel dense index-query-panel" }, [
        h("div", { class: "panel-head" }, [
          h("h2", {}, "Query trace"),
          h("span", { class: "mini" }, lastQuery ? `“${lastQuery}”` : "—"),
        ]),
        h("div", { class: "index-query-row" }, [
          h("input", {
            class: "input",
            id: "index-query-field",
            placeholder: "what is a group, according to the abstract algebra book?",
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
        h("div", { class: "index-results-scroll" }, [resultsBody]),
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
  const tone = r.score >= 0.75 ? "teal" : r.score >= 0.65 ? "sky" : "gold";
  return h("div", {
    class: "result-card",
    style: "cursor:pointer;",
    title: "Open in viewer",
    onclick: () => jumpToResult(r),
  }, [
    h("div", { class: "result-top" }, [
      h("span", { class: "row-title" }, r.heading || "(untitled)"),
      h("span", { class: `pill pill-${tone}` }, `score ${r.score.toFixed(3)}`),
    ]),
    h("div", { class: "result-meta" }, [
      h("span", {}, r.book_title || ""),
      h("span", {}, formatPageRange(r.page_start, r.page_end)),
    ]),
    h("p", { class: "result-snippet" }, (r.text || "").slice(0, 300)),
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
  // Once extractions for the book load, find the one matching the result's
  // extraction_id (preferred) or page range.
  const tryPick = () => {
    const ext = getState().extractionsByBook[r.book_id];
    if (!ext?.length) return false;
    let idx = ext.findIndex((x) => x.extraction_id === r.extraction_id);
    if (idx < 0) {
      idx = ext.findIndex((x) =>
        x.page_start && x.page_end &&
        r.page_start >= x.page_start && r.page_start <= x.page_end &&
        (x.heading || "") === (r.heading || ""),
      );
    }
    if (idx < 0) {
      idx = ext.findIndex((x) =>
        x.page_start && x.page_end &&
        r.page_start >= x.page_start && r.page_start <= x.page_end,
      );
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
