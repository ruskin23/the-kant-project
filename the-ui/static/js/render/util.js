export function h(tag, attrs = {}, children = []) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k.startsWith("on") && typeof v === "function") {
      el.addEventListener(k.slice(2).toLowerCase(), v);
    } else if (k === "html") el.innerHTML = v;
    else el.setAttribute(k, v);
  }
  const list = Array.isArray(children) ? children : [children];
  for (const c of list) {
    if (c == null || c === false) continue;
    el.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
  }
  return el;
}

export function clear(el) {
  while (el.firstChild) el.removeChild(el.firstChild);
  return el;
}

export function mount(el, ...nodes) {
  clear(el);
  for (const n of nodes) if (n) el.appendChild(n);
  return el;
}

export function loadingState(message = "Loading…") {
  return h("div", { class: "state" }, [
    h("span", { class: "spinner" }),
    message,
  ]);
}

export function emptyState(message = "Nothing here yet") {
  return h("div", { class: "state empty" }, message);
}

export function errorState(message) {
  return h("div", { class: "state error" }, `error · ${message}`);
}

export function formatAuthors(authors) {
  if (!authors || !authors.length) return "—";
  if (authors.length <= 2) return authors.join(", ");
  return `${authors[0]} +${authors.length - 1}`;
}

export function pages(start, end) {
  if (!start) return "p. ?";
  if (!end || end === start) return `p. ${start}`;
  return `pp. ${start}–${end}`;
}
