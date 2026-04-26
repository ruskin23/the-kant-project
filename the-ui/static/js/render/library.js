import { h, mount, formatAuthors, loadingState, emptyState, errorState } from "./util.js";
import { setState, getState, patch } from "../state.js";
import { navigate } from "../router.js";
import { fetchBooks } from "../api.js";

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

  const totalExtracts = state.books.reduce(
    (n, b) => n + Number(b.extraction_count || 0),
    0,
  );
  const totalPages = state.books.reduce(
    (n, b) => n + Number(b.total_pages || 0),
    0,
  );
  const linked = state.books.filter((b) => b.has_pdf).length;

  let body;
  if (state.loading.books) {
    body = loadingState("Loading library…");
  } else if (state.errors.books) {
    body = errorState(state.errors.books);
  } else if (!state.books.length) {
    body = emptyState("No books yet. Run crawler scan + process-pending.");
  } else if (!filtered.length) {
    body = emptyState(`No books match "${search}".`);
  } else {
    body = h(
      "section",
      { class: "library-grid" },
      filtered.map((b) => bookCard(b, state.selectedBookId === b.id)),
    );
  }

  mount(
    el,
    h("header", { class: "page-head library-head" }, [
      h("div", { class: "library-title" }, [
        h("span", { class: "eyebrow" }, "Library wing"),
        h("h1", {}, "The intake hall of the reliquary."),
        h("p", { class: "page-lede" },
          "Each card is one source PDF, segmented into hierarchical extractions and indexed for retrieval. Select a book to open it in the viewer."),
      ]),
      h("div", { class: "library-hero-stats" }, [
        statCard("Sources", String(state.books.length)),
        statCard("Pages", formatN(totalPages)),
        statCard("Extracts", formatN(totalExtracts)),
        statCard("PDF linked", `${linked}/${state.books.length}`),
      ]),
    ]),
    h("section", { class: "library-toolbar" }, [
      h("input", {
        class: "input",
        type: "search",
        placeholder: "Search titles or authors…",
        id: "library-search",
        value: state.librarySearch || "",
        oninput: (e) => setState({ librarySearch: e.target.value.toLowerCase() }),
      }),
      h("div", { class: "chip" }, `live experiment · ${state.liveExperiment || "baseline"}`),
      h("button", {
        class: "btn",
        disabled: !!state.libraryScanning,
        title: state.libraryScanResult || "Run the crawler scan to discover new PDFs.",
        onclick: () => runScan(),
      }, state.libraryScanning ? "Scanning…" : "Scan sources"),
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
  const titleClean = book.title || "(untitled)";
  return h(
    "article",
    {
      class: `panel library-card ${active ? "active" : ""}`.trim(),
      onclick: () => {
        setState({ selectedBookId: book.id, selectedExtractionId: null });
        navigate("viewer");
      },
    },
    [
      h("div", { class: "card-top" }, [
        h("div", { class: "card-title-block" }, [
          h("h3", { class: "book-title" }, titleClean),
          h("span", { class: "book-author" }, formatAuthors(book.authors)),
        ]),
        h("span", {
          class: `badge ${book.has_pdf ? "good" : "risk"}`,
        }, book.has_pdf ? "indexed" : "no pdf"),
      ]),
      h("div", { class: "book-map" }),
      h("div", { class: "card-meta-row" }, [
        h("span", {}, `${book.total_pages ?? "—"} pages`),
        h("strong", {}, `${book.extraction_count ?? 0} extracts`),
      ]),
      h("div", { class: "card-meta-row" }, [
        h("span", {}, `id ${book.id}`),
        h("span", {}, book.created_at ? `added ${book.created_at}` : "—"),
      ]),
    ],
  );
}

function statCard(label, value) {
  return h("div", { class: "library-stat" }, [
    h("span", { class: "library-stat-label" }, label),
    h("span", { class: "library-stat-value" }, value),
  ]);
}

function formatN(n) {
  if (n < 1000) return String(n);
  return n.toLocaleString("en-US");
}
