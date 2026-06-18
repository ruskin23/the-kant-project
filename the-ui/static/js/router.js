import { setState } from "./state.js";

const ROUTES = new Set(["dashboard", "library", "viewer", "index", "chat"]);
const DEFAULT_ROUTE = "dashboard";

const handlers = new Map();

export function onRoute(name, handler) {
  if (!ROUTES.has(name)) throw new Error(`unknown route: ${name}`);
  handlers.set(name, handler);
}

export function navigate(name) {
  if (!ROUTES.has(name)) name = DEFAULT_ROUTE;
  window.location.hash = `#/${name}`;
}

export function currentRoute() {
  const hash = window.location.hash || "";
  const match = hash.match(/^#\/([a-z]+)/);
  const name = match ? match[1] : DEFAULT_ROUTE;
  return ROUTES.has(name) ? name : DEFAULT_ROUTE;
}

export function startRouter() {
  const apply = () => {
    const name = currentRoute();
    setState({ route: name });
    for (const page of document.querySelectorAll(".page")) {
      page.classList.toggle("active", page.dataset.page === name);
    }
    for (const link of document.querySelectorAll(".nav-item")) {
      link.classList.toggle("active", link.dataset.route === name);
    }
    const handler = handlers.get(name);
    if (handler) handler();
  };
  window.addEventListener("hashchange", apply);
  apply();
}
