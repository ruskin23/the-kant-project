import { h, mount, pages, loadingState, emptyState, errorState } from "./util.js";
import { getState, setState } from "../state.js";

let pdfFrame = null;
let pdfFrameKey = null;
let pdfFrameLoaded = false;
let keyboardBound = false;
let outlineFilter = "";
let lastBookId = null;

export function renderViewer(state) {
  const el = document.getElementById("page-viewer");
  if (!el) return;

  bindKeyboard();

  const book = state.books.find((b) => b.id === state.selectedBookId);
  if (!book) {
    mount(el, h("header", { class: "page-head" }, [
      h("div", { class: "page-head-main" }, [
        h("h1", { class: "page-title" }, "No volume open"),
        h("span", { class: "page-sub" }, "Open a book from the Library to inspect its extraction."),
      ]),
    ]));
    return;
  }

  if (book.id !== lastBookId) {
    outlineFilter = "";
    lastBookId = book.id;
  }

  const extractions = state.extractionsByBook[book.id];
  const loading = state.loading[`extractions:${book.id}`];
  const err = state.errors[`extractions:${book.id}`];
  const hasExt = Array.isArray(extractions) && extractions.length > 0;

  const cov = hasExt ? computeCoverage(extractions, Number(book.total_pages) || 0) : null;

  let panelBody;
  if (loading) panelBody = loadingState("Loading extractions…");
  else if (err) panelBody = errorState(err);
  else if (!hasExt) panelBody = emptyState("No extractions yet for this book.");
  else panelBody = buildOutline(extractions, state.selectedExtractionId);

  const activeExtraction = typeof state.selectedExtractionId === "number"
    ? extractions?.[state.selectedExtractionId]
    : null;
  const pinnedPage = state.viewer.pageBookId === book.id ? state.viewer.page : null;
  const currentPage = activeExtraction?.page_start ?? pinnedPage ?? null;

  const tools = hasExt ? h("div", { class: "outline-tools" }, [
    h("div", { class: "search-input outline-search" }, [
      h("span", { html: SEARCH_ICON }),
      h("input", {
        class: "input",
        type: "search",
        placeholder: "Filter headings…",
        value: outlineFilter,
        oninput: onFilterInput,
      }),
    ]),
    cov ? coverageBar(extractions, cov, book.id) : null,
  ]) : null;

  mount(
    el,
    h("header", { class: "page-head" }, [
      h("div", { class: "page-head-main" }, [
        h("h1", { class: "page-title" }, book.title),
        h("span", { class: "page-sub" },
          `${book.total_pages ?? "?"} pages · ${extractions?.length ?? 0} extractions`),
      ]),
      h("div", { class: "page-head-actions" }, [
        h("span", { class: "chip" }, `live · ${state.liveExperiment || "baseline"}`),
      ]),
    ]),

    h("section", { class: "viewer-grid" }, [
      h("div", { class: "panel" }, [
        h("div", { class: "panel-head" }, [
          h("h2", {}, "Extraction route"),
          h("span", { class: "mini" }, cov ? `${cov.pct}% of pages covered` : (extractions?.length ? `${extractions.length} segments` : "—")),
        ]),
        tools,
        h("div", { class: "panel-body" }, [panelBody]),
      ]),

      h("div", { class: "panel" }, [
        h("div", { class: "panel-head" }, [
          h("h2", {}, "Folio"),
          h("span", { class: "mini" },
            state.viewer.pdfUrl
              ? `page ${currentPage ?? "—"} / ${book.total_pages ?? "?"}`
              : (state.viewer.pdfStatus || "—")),
        ]),
        h("div", { class: "pdf-stage" }, []),
      ]),
    ]),
  );

  attachPdfFrame(el, book, state.viewer, activeExtraction, currentPage);
  scrollActiveExtractionIntoView(el);
}

const SEARCH_ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg>`;

function onFilterInput(e) {
  outlineFilter = e.target.value;
  const s = getState();
  const ext = s.extractionsByBook[s.selectedBookId] || [];
  const body = document.querySelector("#page-viewer .panel-body");
  if (body) mount(body, buildOutline(ext, s.selectedExtractionId));
}

function buildOutline(extractions, selectedId) {
  const f = outlineFilter.trim().toLowerCase();
  let rows = extractions.map((x, i) => ({ x, i }));
  if (f) rows = rows.filter(({ x }) => (x.heading || "").toLowerCase().includes(f));
  if (!rows.length) {
    return emptyState(f ? `No headings match “${outlineFilter.trim()}”.` : "No extractions yet for this book.");
  }
  return h("div", { class: "outline" }, rows.map(({ x, i }) => extractionItem(x, i, selectedId === i)));
}

function computeCoverage(extractions, total) {
  if (!total) {
    return { segs: null, pct: null, gaps: 0 };
  }
  const covered = new Array(total + 1).fill(false);
  for (const x of extractions) {
    const a = Math.max(1, x.page_start || 0);
    const b = Math.min(total, x.page_end || x.page_start || 0);
    for (let p = a; p <= b; p++) covered[p] = true;
  }
  const segs = [];
  let coveredCount = 0;
  let gaps = 0;
  let p = 1;
  while (p <= total) {
    const on = covered[p];
    let q = p;
    while (q + 1 <= total && covered[q + 1] === on) q++;
    segs.push({ on, a: p, b: q });
    if (on) coveredCount += q - p + 1;
    else gaps += 1;
    p = q + 1;
  }
  return { segs, pct: Math.round((coveredCount / total) * 100), gaps };
}

function coverageBar(extractions, cov, bookId) {
  if (!cov.segs) return null;
  return h("div", {
    class: "coverage",
    title: `${cov.pct}% of pages covered · ${cov.gaps} gap${cov.gaps === 1 ? "" : "s"}`,
  }, cov.segs.map((s) => h("div", {
    class: `cov-seg ${s.on ? "on" : "off"}`,
    style: `flex-grow:${s.b - s.a + 1}`,
    title: `pp. ${s.a}–${s.b} · ${s.on ? "covered" : "no extraction — click to view page"}`,
    onclick: s.on ? () => jumpToPage(extractions, s.a) : () => jumpToBarPage(bookId, s.a),
  })));
}

function jumpToPage(extractions, page) {
  const idx = extractions.findIndex((x) =>
    x.page_start && page >= x.page_start && page <= (x.page_end || x.page_start));
  if (idx >= 0) setState({ selectedExtractionId: idx });
}

// Navigate the PDF to an arbitrary page (e.g. a gap with no extraction),
// pinned to this book so it doesn't leak to another volume.
function jumpToBarPage(bookId, page) {
  const v = getState().viewer;
  setState({ selectedExtractionId: null, viewer: { ...v, page, pageBookId: bookId } });
}

function attachPdfFrame(root, book, viewer, activeExtraction, currentPage) {
  const stage = root.querySelector(".pdf-stage");
  if (!stage) return;

  if (!viewer.pdfUrl) {
    stage.appendChild(
      h("div", { class: "pdf-placeholder" }, [
        h("div", { class: "folio" }, [
          h("div", { class: "folio-head" }, [
            h("span", {}, book.title),
            h("span", {}, `p. ${currentPage ?? "—"}`),
          ]),
          h("h3", {}, activeExtraction?.heading || book.title),
          h("p", {}, viewer.pdfStatus || "PDF source unavailable — the book's file may have moved."),
        ]),
      ]),
    );
    return;
  }

  const desiredPage = currentPage || 1;
  const key = `${book.id}::${viewer.pdfUrl}`;

  if (!pdfFrame || pdfFrameKey !== key) {
    pdfFrame = document.createElement("iframe");
    pdfFrame.title = book.title;
    pdfFrame.setAttribute("type", "application/pdf");
    pdfFrameLoaded = false;
    pdfFrame.addEventListener("load", () => { pdfFrameLoaded = true; });
    pdfFrame.src = `${viewer.pdfUrl}#page=${desiredPage}&toolbar=1&view=FitH`;
    pdfFrameKey = key;
  } else {
    navigateFrameToPage(viewer.pdfUrl, desiredPage);
  }

  stage.appendChild(pdfFrame);
}

function navigateFrameToPage(pdfUrl, page) {
  if (!pdfFrame) return;
  const fragment = `#page=${page}&toolbar=1&view=FitH`;
  if (pdfFrameLoaded) {
    try {
      pdfFrame.contentWindow.location.hash = fragment;
      return;
    } catch (e) {
      // fall through to src reset
    }
  }
  pdfFrame.src = `${pdfUrl}${fragment}`;
}

function scrollActiveExtractionIntoView(root) {
  const active = root.querySelector(".ext-row.active");
  if (!active) return;
  active.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function bindKeyboard() {
  if (keyboardBound) return;
  keyboardBound = true;
  window.addEventListener("keydown", (e) => {
    if (e.target && /^(INPUT|TEXTAREA)$/.test(e.target.tagName)) return;
    if (location.hash !== "#/viewer") return;
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp" && e.key !== "j" && e.key !== "k") return;
    const { extractionsByBook, selectedBookId, selectedExtractionId } = window.__knowbaseState?.() || {};
    const ext = extractionsByBook?.[selectedBookId];
    if (!ext?.length) return;
    const cur = typeof selectedExtractionId === "number" ? selectedExtractionId : -1;
    const next = (e.key === "ArrowDown" || e.key === "j")
      ? Math.min(ext.length - 1, cur + 1)
      : Math.max(0, cur - 1);
    if (next !== cur) {
      e.preventDefault();
      setState({ selectedExtractionId: next });
    }
  });
}

function extractionItem(x, index, active) {
  const lvl = x.level ? Math.min(Math.max(x.level, 1), 4) : 1;
  const line = h("div", { class: "ext-line" }, [
    h("span", { class: "ext-caret" }, "▸"),
    h("span", { class: "ext-mark" }, String(lvl)),
    h("span", { class: "ext-name", title: x.heading || "" }, x.heading || "(untitled)"),
    h("span", { class: "ext-pg" }, pages(x.page_start, x.page_end)),
  ]);

  const children = [line];
  if (active) {
    children.push(h("div", { class: "ext-detail" }, [
      x.content
        ? h("p", { class: "ext-text" }, x.content)
        : h("p", { class: "ext-text muted" }, "(no extracted text)"),
      h("div", { class: "ext-meta" }, [
        h("span", {}, pages(x.page_start, x.page_end)),
        x.line_start && x.line_end ? h("span", {}, `lines ${x.line_start}–${x.line_end}`) : null,
        h("span", {}, `level ${lvl}`),
      ]),
    ]));
  }

  return h("div", {
    class: `ext-row l${lvl} ${active ? "active" : ""}`.trim(),
    "data-extraction-index": String(index),
    onclick: () => setState({ selectedExtractionId: index }),
  }, children);
}
