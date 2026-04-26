import { fetchBooks, fetchExtractions, fetchToc, resolvePdfSource, fetchDashboardSignals } from "./api.js";
import { getState, setState, subscribe, patch } from "./state.js";
import { startRouter, onRoute } from "./router.js";

import { renderNavMeta } from "./render/shell.js";
import { renderDashboard } from "./render/dashboard.js";
import { renderLibrary } from "./render/library.js";
import { renderViewer } from "./render/viewer.js";
import { renderIndex } from "./render/index.js";
import { renderChat } from "./render/chat.js";

async function ensureBooks() {
  const s = getState();
  if (s.books.length || s.loading.books) return;
  patch("loading", { books: true });
  try {
    const books = await fetchBooks();
    setState({ books });
    patch("loading", { books: false });
    if (!getState().selectedBookId && books.length) {
      setState({ selectedBookId: books[0].id });
    }
  } catch (err) {
    patch("errors", { books: String(err?.message || err) });
    patch("loading", { books: false });
  }
}

async function ensureExtractions(bookId) {
  if (bookId == null) return;
  const s = getState();
  const key = `extractions:${bookId}`;
  if (s.extractionsByBook[bookId] || s.loading[key]) return;
  patch("loading", { [key]: true });
  try {
    const [rows, toc] = await Promise.all([fetchExtractions(bookId), fetchToc(bookId)]);
    setState({
      extractionsByBook: { ...getState().extractionsByBook, [bookId]: rows },
      tocByBook: { ...getState().tocByBook, [bookId]: toc },
    });
  } catch (err) {
    patch("errors", { [key]: String(err?.message || err) });
  } finally {
    patch("loading", { [key]: false });
  }
}

async function ensureDashboardSignals() {
  const s = getState();
  if (s.loading.dashboard || s.dashboard?.signals) return;
  patch("loading", { dashboard: true });
  try {
    const signals = await fetchDashboardSignals();
    patch("dashboard", { signals });
    if (signals?.liveExperiment) setState({ liveExperiment: signals.liveExperiment });
  } catch (err) {
    patch("errors", { dashboard: String(err?.message || err) });
  } finally {
    patch("loading", { dashboard: false });
  }
}

async function ensurePdf(bookId) {
  if (bookId == null) return;
  patch("viewer", { pdfUrl: null, pdfStatus: "resolving…" });
  try {
    const result = await resolvePdfSource(bookId);
    if (result?.ok) {
      patch("viewer", { pdfUrl: result.url, pdfStatus: "loaded" });
    } else {
      patch("viewer", { pdfUrl: null, pdfStatus: result?.detail || "unavailable" });
    }
  } catch (err) {
    patch("viewer", { pdfUrl: null, pdfStatus: String(err?.message || err) });
  }
}

function renderAll(state) {
  renderNavMeta(state);
  renderDashboard(state);
  renderLibrary(state);
  renderViewer(state);
  renderIndex(state);
  renderChat(state);
}

async function boot() {
  window.__knowbaseState = getState;
  subscribe(renderAll);
  renderAll(getState());

  await ensureBooks();

  onRoute("dashboard", () => { ensureDashboardSignals(); });
  onRoute("library", () => {});
  onRoute("viewer", async () => {
    const { selectedBookId } = getState();
    if (selectedBookId == null) return;
    await Promise.all([ensureExtractions(selectedBookId), ensurePdf(selectedBookId)]);
  });
  onRoute("index", () => {});
  onRoute("chat", () => {});

  startRouter();
}

subscribe((s) => {
  if (s.route === "viewer" && s.selectedBookId != null) {
    ensureExtractions(s.selectedBookId);
    if (!s.viewer.pdfUrl && s.viewer.pdfStatus !== "resolving…") {
      ensurePdf(s.selectedBookId);
    }
  }
});

boot().catch((err) => {
  console.error("boot failed", err);
  document.getElementById("app").innerHTML =
    `<pre style="color:var(--ruby);padding:24px;">boot failed: ${err?.message || err}</pre>`;
});
