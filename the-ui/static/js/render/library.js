import { h, mount, formatAuthors, loadingState, emptyState, errorState } from "./util.js";
import { setState, getState } from "../state.js";
import { navigate } from "../router.js";
import { fetchBooks } from "../api.js";

const SEARCH_ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg>`;

export function renderLibrary(state) {
  const el = document.getElementById("page-library");
  if (!el) return;

  const search = (state.librarySearch || "").trim();
  const filtered = search
    ? state.books.filter((b) => {
        const hay = `${b.title || ""} ${(b.authors || []).join(" ")}`.toLowerCase();
        return hay.includes(search);
      })
    : state.books;

  const totalExtracts = state.books.reduce((n, b) => n + Number(b.extraction_count || 0), 0);
  const totalPages = state.books.reduce((n, b) => n + Number(b.total_pages || 0), 0);
  const linked = state.books.filter((b) => b.has_pdf).length;

  let body;
  if (state.loading.books) body = loadingState("Loading library…");
  else if (state.errors.books) body = errorState(state.errors.books);
  else if (!state.books.length) body = emptyState("No books yet. Run the crawler scan, then process-pending.");
  else if (!filtered.length) body = emptyState(`No books match “${search}”.`);
  else body = h("section", { class: "lib-grid" }, filtered.map((b) => bookCard(b, state.selectedBookId === b.id)));

  mount(
    el,
    h("header", { class: "page-head" }, [
      h("div", { class: "page-head-main" }, [
        h("h1", { class: "page-title" }, "Library"),
        h("span", { class: "page-sub" },
          `${state.books.length} works · ${formatN(totalPages)} pages · ${formatN(totalExtracts)} extractions · ${linked}/${state.books.length} with PDF`),
      ]),
      h("div", { class: "page-head-actions" }, [
        h("span", { class: "chip" }, `live · ${state.liveExperiment || "baseline"}`),
        h("button", {
          class: "btn",
          disabled: !!state.libraryScanning,
          title: state.libraryScanResult || "Run the crawler scan to discover new PDFs.",
          onclick: () => runScan(),
        }, state.libraryScanning ? "Scanning…" : "Scan sources"),
      ]),
    ]),

    h("section", { class: "lib-toolbar" }, [
      h("div", { class: "search-input" }, [
        h("span", { html: SEARCH_ICON }),
        h("input", {
          class: "input",
          type: "search",
          placeholder: "Search titles or authors…",
          value: state.librarySearch || "",
          oninput: (e) => setState({ librarySearch: e.target.value.toLowerCase() }),
        }),
      ]),
    ]),

    body,
  );
}

async function runScan() {
  if (getState().libraryScanning) return;
  setState({ libraryScanning: true, libraryScanResult: "" });
  try {
    const result = await window.knowbaseDesktop?.crawler?.scan();
    const summary = (result?.stdout || "").trim().split("\n").slice(-3).join(" · ")
      || (result?.stderr || "").trim().split("\n").slice(-1).join("")
      || `exit ${result?.code}`;
    setState({ libraryScanning: false, libraryScanResult: summary });
    try {
      const books = await fetchBooks();
      setState({ books });
    } catch (_) {}
  } catch (e) {
    setState({ libraryScanning: false, libraryScanResult: `error: ${e?.message || e}` });
  }
}

function bookCard(book, active) {
  const title = book.title || "(untitled)";
  const glyph = (title.match(/[A-Za-z0-9]/) || ["§"])[0].toUpperCase();
  return h("article", {
    class: `book-card ${active ? "active" : ""}`.trim(),
    onclick: () => {
      setState({ selectedBookId: book.id, selectedExtractionId: null });
      navigate("viewer");
    },
  }, [
    h("div", { class: "book-cover" }, [
      h("span", { class: "book-cover-glyph" }, glyph),
      h("span", { class: `badge ${book.has_pdf ? "good" : "risk"}` }, book.has_pdf ? "indexed" : "no pdf"),
    ]),
    h("div", { class: "book-info" }, [
      h("h3", { class: "book-title" }, title),
      h("span", { class: "book-author" }, formatAuthors(book.authors)),
      h("div", { class: "book-meta" }, [
        h("span", {}, `${book.total_pages ?? "—"} pages`),
        h("span", { class: "dot" }, "·"),
        h("strong", {}, `${book.extraction_count ?? 0} extracts`),
        h("span", { class: "spacer" }, ""),
        h("span", {}, book.created_at || ""),
      ]),
    ]),
  ]);
}

function formatN(n) {
  const v = Number(n);
  if (v < 1000) return String(v);
  return v.toLocaleString("en-US");
}
