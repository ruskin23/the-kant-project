import { h, mount, pages, loadingState, emptyState, errorState } from "./util.js";
import { setState } from "../state.js";

let pdfFrame = null;
let pdfFrameKey = null;
let pdfFrameLoaded = false;
let keyboardBound = false;

export function renderViewer(state) {
  const el = document.getElementById("page-viewer");
  if (!el) return;

  bindKeyboard();

  const book = state.books.find((b) => b.id === state.selectedBookId);
  if (!book) {
    mount(el, h("header", { class: "page-head" }, [
      h("div", {}, [
        h("span", { class: "eyebrow" }, "Archive // Viewer"),
        h("h1", {}, "Pick a volume to open the folio."),
        h("p", { class: "page-lede" }, "Open the Library to select a book — the viewer renders the PDF alongside the hierarchical extraction route."),
      ]),
    ]));
    return;
  }

  const extractions = state.extractionsByBook[book.id];
  const loading = state.loading[`extractions:${book.id}`];
  const err = state.errors[`extractions:${book.id}`];

  let rightBody;
  if (loading) rightBody = loadingState("Loading extractions…");
  else if (err) rightBody = errorState(err);
  else if (!extractions?.length) rightBody = emptyState("No extractions yet for this book.");
  else
    rightBody = h(
      "div",
      { class: "extract-list", style: "display:flex;flex-direction:column;gap:8px;" },
      extractions.map((x, i) => extractionItem(x, i, state.selectedExtractionId === i)),
    );

  const activeExtraction = typeof state.selectedExtractionId === "number"
    ? extractions?.[state.selectedExtractionId]
    : null;
  const heroPill = activeExtraction
    ? `${activeExtraction.heading || "extract"} · ${pages(activeExtraction.page_start, activeExtraction.page_end)}`
    : `${extractions?.length ?? 0} extractions`;

  mount(
    el,
    h("header", { class: "page-head viewer-head" }, [
      h("div", { class: "viewer-title" }, [
        h("span", { class: "eyebrow" }, "Reader chamber"),
        h("h1", {}, book.title),
        h("p", { class: "page-lede" }, `${book.total_pages ?? "?"} pages · ${extractions?.length ?? 0} extractions · live experiment ${state.liveExperiment || "baseline"}`),
      ]),
      h("div", { class: "viewer-pill-stack" }, [
        h("span", { class: "pill pill-teal" }, heroPill),
      ]),
    ]),

    h("section", { class: "viewer-split" }, [
      h("div", { class: "panel dense viewer-pdf" }, [
        h("div", { class: "panel-head" }, [
          h("h2", {}, "Folio view"),
          h("span", { class: "mini" },
            state.viewer.pdfUrl
              ? `page ${(activeExtraction?.page_start) ?? "—"} / ${book.total_pages ?? "?"}`
              : (state.viewer.pdfStatus || "—")),
        ]),
        h("div", { class: "viewer-pdf-stage" }, []),
      ]),

      h("div", { class: "panel dense viewer-extracts" }, [
        h("div", { class: "panel-head" }, [
          h("h2", {}, "Extraction route"),
          h("span", { class: "mini" }, extractions?.length ? `${extractions.length} total` : "—"),
        ]),
        h("div", { class: "panel-body" }, [rightBody]),
      ]),
    ]),
  );

  attachPdfFrame(el, book, state.viewer, activeExtraction);
  scrollActiveExtractionIntoView(el);
}

function attachPdfFrame(root, book, viewer, activeExtraction) {
  const stage = root.querySelector(".viewer-pdf-stage");
  if (!stage) return;

  if (!viewer.pdfUrl) {
    stage.appendChild(
      h("div", { class: "folio-placeholder" }, [
        h("div", { class: "folio" }, [
          h("div", { class: "folio-head" }, [
            h("span", {}, book.title.toLowerCase()),
            h("span", {}, `p. ${activeExtraction?.page_start ?? "—"}`),
          ]),
          h("h3", {}, activeExtraction?.heading || book.title),
          h("p", {}, viewer.pdfStatus || "PDF source unavailable — the book's file may have moved."),
        ]),
      ]),
    );
    return;
  }

  const desiredPage = activeExtraction?.page_start || 1;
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
  const active = root.querySelector(".extract.active");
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
  const levelClass = `l${lvl}`;
  return h(
    "div",
    {
      class: `extract ${levelClass} ${active ? "active" : ""}`.trim(),
      "data-extraction-index": String(index),
      onclick: () => setState({ selectedExtractionId: index }),
    },
    [
      h("div", { class: "extract-top" }, [
        h("span", { class: `lvl ${levelClass}` }, `L${lvl}`),
        h("span", { class: "extract-title" }, x.heading || "(untitled)"),
        h("span", { class: "extract-pages" }, pages(x.page_start, x.page_end)),
      ]),
      x.content ? h("p", { class: "extract-snippet" }, x.content.slice(0, 240)) : null,
      h("div", { class: "extract-foot" }, [
        h("span", {}, active ? "selected" : `level ${lvl} segment`),
        h("span", {}, x.line_start && x.line_end ? `lines ${x.line_start}–${x.line_end}` : "—"),
      ]),
    ],
  );
}
