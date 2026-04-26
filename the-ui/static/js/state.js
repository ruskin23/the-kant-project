const state = {
  route: "dashboard",
  books: [],
  selectedBookId: null,
  extractionsByBook: {},
  tocByBook: {},
  selectedExtractionId: null,
  viewer: { pdfUrl: null, pdfStatus: null },
  dashboard: { signals: null },
  liveExperiment: null,
  retrieval: { query: "", draft: "", results: [], searching: false, error: null },
  chat: {
    sessions: [],
    activeSessionId: null,
    messagesBySession: {},
    draft: "",
    sending: false,
    pendingReqId: null,
    pendingSessionId: null,
    agentStatus: "idle",
  },
  loading: {},
  errors: {},
};

const listeners = new Set();

export function getState() {
  return state;
}

export function setState(patch) {
  Object.assign(state, patch);
  notify();
}

export function patch(key, value) {
  state[key] = { ...state[key], ...value };
  notify();
}

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

function notify() {
  for (const fn of listeners) fn(state);
}
