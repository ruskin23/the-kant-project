import { h, clear } from "./util.js";

export function renderNavMeta(state) {
  const el = document.getElementById("nav-meta");
  if (!el) return;
  clear(el);

  const live = state.liveExperiment || "baseline";

  el.appendChild(h("span", { class: "meta-item meta-live" }, [
    h("span", { class: "meta-dot" }),
    h("span", {}, ["live ", h("b", {}, live)]),
  ]));
  el.appendChild(h("span", { class: "meta-item" }, [h("b", {}, String(state.books.length)), " books"]));
}
