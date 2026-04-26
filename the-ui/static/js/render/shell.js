import { h, clear } from "./util.js";

export function renderNavMeta(state) {
  const el = document.getElementById("nav-meta");
  if (!el) return;
  clear(el);
  const book = state.books.find((b) => b.id === state.selectedBookId);
  el.appendChild(h("span", {}, `runtime · ${window.knowbaseDesktop?.runtime || "browser"}`));
  el.appendChild(h("span", {}, `books · ${state.books.length}`));
  if (book) el.appendChild(h("span", {}, `active · ${book.title}`));
}
