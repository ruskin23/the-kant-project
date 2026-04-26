import { h, mount, loadingState, emptyState, errorState } from "./util.js";
import { getState, setState, patch } from "../state.js";
import { navigate } from "../router.js";

let bound = false;
let unsubEvent = null;
let unsubStatus = null;

export function renderChat(state) {
  const el = document.getElementById("page-chat");
  if (!el) return;

  bindAgent();

  const sessions = state.chat.sessions || [];
  const activeId = state.chat.activeSessionId;
  const messages = activeId ? (state.chat.messagesBySession[activeId] || []) : [];
  const status = state.chat.agentStatus || "idle";
  const sending = !!state.chat.sending;
  const draft = state.chat.draft || "";

  let sessionsBody;
  if (state.loading.sessions) {
    sessionsBody = loadingState("Loading sessions…");
  } else if (state.errors.sessions) {
    sessionsBody = errorState(state.errors.sessions);
  } else if (!sessions.length) {
    sessionsBody = emptyState("No sessions yet. Start a new one.");
  } else {
    sessionsBody = h(
      "div",
      { style: "display:flex;flex-direction:column;gap:8px;" },
      sessions.map((s) => sessionRow(s, s.id === activeId)),
    );
  }

  let streamBody;
  if (!activeId) {
    streamBody = emptyState("Pick a session, or start a new one.");
  } else if (state.loading[`history:${activeId}`]) {
    streamBody = loadingState("Loading history…");
  } else if (!messages.length) {
    streamBody = emptyState("New session. Ask a question to begin.");
  } else {
    streamBody = h("div", {}, messages.map((m) => messageBubble(m)));
  }

  mount(
    el,
    h("header", { class: "page-head chat-head" }, [
      h("div", { class: "chat-title" }, [
        h("span", { class: "eyebrow" }, "Agent chamber"),
        h("h1", {}, "Grounded chat against the live experiment."),
        h("p", { class: "page-lede" },
          "Streams from the agent module (OpenAI Agents SDK) with `search_knowbase` + `list_indexed_books` tools. Sessions persist across runs."),
      ]),
      h("div", { class: "chat-status-stack" }, [
        h("span", { class: `pill ${status === "ready" ? "pill-teal" : status === "starting" ? "pill-gold" : ""}` },
          `agent · ${status}`),
        h("button", {
          class: "btn",
          onclick: () => startNewSession(),
        }, "New session"),
      ]),
    ]),

    h("section", { class: "chat-split" }, [
      h("div", { class: "panel dense chat-sessions" }, [
        h("div", { class: "panel-head" }, [
          h("h2", {}, "Sessions"),
          h("span", { class: "mini" }, `${sessions.length} saved`),
        ]),
        h("div", { class: "panel-body" }, [sessionsBody]),
      ]),

      h("div", { class: "panel dense chat-main" }, [
        h("div", { class: "panel-head" }, [
          h("h2", {}, activeId || "Grounded conversation"),
          h("span", { class: "mini" }, sending ? "streaming…" : "answer trace · live"),
        ]),
        h("div", { class: "chat-stream", id: "chat-stream" }, [streamBody]),
        h("div", { class: "chat-input" }, [
          h("div", { class: "chat-input-frame" }, [
            h("span", { class: "chat-input-label" }, "Ask a question. Press Enter to send."),
            h("input", {
              class: "input",
              id: "chat-input-field",
              placeholder: "What is a group, according to the abstract algebra book?",
              value: draft,
              disabled: sending,
              oninput: (e) => patch("chat", { draft: e.target.value }),
              onkeydown: (e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  submitDraft();
                }
              },
            }),
          ]),
          h("button", {
            class: "btn btn-primary",
            disabled: sending || !draft.trim(),
            onclick: () => submitDraft(),
          }, sending ? "…" : "Send"),
        ]),
      ]),
    ]),
  );

  scrollStreamToBottom();
}

function bindAgent() {
  if (bound) return;
  bound = true;
  const agent = window.knowbaseDesktop?.agent;
  if (!agent) return;

  unsubStatus = agent.onStatus((evt) => {
    patch("chat", { agentStatus: evt.status });
  });
  unsubEvent = agent.onEvent((evt) => {
    handleAgentEvent(evt);
  });

  loadSessions();
  agent.start().catch((e) => patch("chat", { agentStatus: `error: ${e.message || e}` }));
}

async function loadSessions() {
  const agent = window.knowbaseDesktop?.agent;
  if (!agent) return;
  patch("loading", { sessions: true });
  try {
    const list = await agent.listSessions();
    const sessions = list.map((row) => ({
      id: row.id,
      messageCount: row.message_count || 0,
      preview: (row.first_user_text || "").slice(0, 100),
      updatedAt: row.updated_at,
    }));
    patch("chat", { sessions });
  } catch (e) {
    patch("errors", { sessions: String(e?.message || e) });
  } finally {
    patch("loading", { sessions: false });
  }
}

async function selectSession(sessionId) {
  patch("chat", { activeSessionId: sessionId });
  const s = getState();
  if (s.chat.messagesBySession[sessionId]) return;
  patch("loading", { [`history:${sessionId}`]: true });
  try {
    const msgs = await window.knowbaseDesktop.agent.loadHistory(sessionId);
    patch("chat", {
      messagesBySession: { ...getState().chat.messagesBySession, [sessionId]: msgs },
    });
  } catch (e) {
    patch("errors", { [`history:${sessionId}`]: String(e?.message || e) });
  } finally {
    patch("loading", { [`history:${sessionId}`]: false });
  }
}

function startNewSession() {
  const id = `chat-${nowStamp()}`;
  const s = getState();
  patch("chat", {
    activeSessionId: id,
    sessions: [{ id, messageCount: 0, preview: "", updatedAt: new Date().toISOString() }, ...s.chat.sessions],
    messagesBySession: { ...s.chat.messagesBySession, [id]: [] },
  });
}

async function submitDraft() {
  const s = getState();
  const text = (s.chat.draft || "").trim();
  if (!text || s.chat.sending) return;
  let sessionId = s.chat.activeSessionId;
  if (!sessionId) {
    sessionId = `chat-${nowStamp()}`;
    patch("chat", {
      activeSessionId: sessionId,
      sessions: [{ id: sessionId, messageCount: 0, preview: text.slice(0, 100), updatedAt: new Date().toISOString() }, ...s.chat.sessions],
    });
  }
  const existing = s.chat.messagesBySession[sessionId] || [];
  const userMsg = { role: "user", text };
  const assistantPlaceholder = { role: "assistant", text: "", streaming: true, toolCalls: [] };
  patch("chat", {
    draft: "",
    sending: true,
    pendingReqId: null,
    messagesBySession: {
      ...getState().chat.messagesBySession,
      [sessionId]: [...existing, userMsg, assistantPlaceholder],
    },
  });
  try {
    const { reqId } = await window.knowbaseDesktop.agent.send(sessionId, text);
    patch("chat", { pendingReqId: reqId, pendingSessionId: sessionId });
  } catch (e) {
    appendErrorToStreamingAssistant(sessionId, String(e?.message || e));
    patch("chat", { sending: false, pendingReqId: null });
  }
}

function handleAgentEvent(evt) {
  const s = getState();
  const reqId = evt.reqId;
  if (!reqId || reqId !== s.chat.pendingReqId) return;
  const sessionId = s.chat.pendingSessionId;
  if (!sessionId) return;
  const list = (s.chat.messagesBySession[sessionId] || []).slice();
  const idx = list.length - 1;
  const last = list[idx];
  if (!last || last.role !== "assistant") return;

  if (evt.type === "delta") {
    list[idx] = { ...last, text: (last.text || "") + (evt.text || "") };
  } else if (evt.type === "tool_call") {
    list[idx] = { ...last, toolCalls: [...(last.toolCalls || []), { name: evt.name }] };
  } else if (evt.type === "tool_output") {
    const calls = (last.toolCalls || []).slice();
    if (calls.length) calls[calls.length - 1] = { ...calls[calls.length - 1], output: evt.output };
    list[idx] = { ...last, toolCalls: calls };
  } else if (evt.type === "done") {
    list[idx] = { ...last, streaming: false };
    patch("chat", { sending: false, pendingReqId: null });
    setTimeout(() => loadSessions(), 200);
  } else if (evt.type === "error") {
    list[idx] = { ...last, text: (last.text || "") + `\n[error: ${evt.message}]`, streaming: false };
    patch("chat", { sending: false, pendingReqId: null });
  } else {
    return;
  }
  patch("chat", {
    messagesBySession: {
      ...getState().chat.messagesBySession,
      [sessionId]: list,
    },
  });
}

function appendErrorToStreamingAssistant(sessionId, message) {
  const s = getState();
  const list = (s.chat.messagesBySession[sessionId] || []).slice();
  if (!list.length) return;
  const idx = list.length - 1;
  const last = list[idx];
  if (last.role === "assistant") {
    list[idx] = { ...last, text: `[error: ${message}]`, streaming: false };
    patch("chat", {
      messagesBySession: { ...getState().chat.messagesBySession, [sessionId]: list },
    });
  }
}

function nowStamp() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}-${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`;
}

function scrollStreamToBottom() {
  const stream = document.getElementById("chat-stream");
  if (!stream) return;
  stream.scrollTop = stream.scrollHeight;
}

function sessionRow(s, active) {
  return h("div", {
    class: `row session-card ${active ? "active" : ""}`.trim(),
    onclick: () => selectSession(s.id),
  }, [
    h("span", { class: "session-title" }, s.id),
    h("p", { class: "session-note" },
      `${s.messageCount} msgs · ${s.preview || "—"}`),
  ]);
}

function messageBubble(m) {
  if (m.role === "user") {
    return h("div", { class: "bubble bubble-user" }, [
      h("span", { class: "bubble-speaker", style: "color:var(--sky);" }, "You"),
      h("div", { class: "bubble-body" }, m.text || ""),
    ]);
  }
  const toolPills = (m.toolCalls || []).map((c) => h("span", { class: "citation citation-sky" }, `tool · ${c.name}`));
  const citations = extractCitations(m.text || "");
  const citationPills = citations.map((c) => h("span", {
    class: "citation citation-teal",
    style: "cursor:pointer;",
    title: "Open in viewer",
    onclick: () => jumpToCitation(c),
  }, `${c.book} · pp. ${c.pageStart}${c.pageEnd && c.pageEnd !== c.pageStart ? "–" + c.pageEnd : ""}`));
  return h("div", { class: "bubble bubble-assistant" }, [
    h("span", { class: "bubble-speaker" }, "Knowbase Agent"),
    h("div", { class: "bubble-body" }, m.text || (m.streaming ? "…" : "")),
    (toolPills.length || citationPills.length)
      ? h("div", { class: "bubble-citations" }, [...toolPills, ...citationPills])
      : null,
  ]);
}

const CITATION_RX = /\(([^()]*?),\s*([^()]*?),\s*pp?\.\s*(\d+)(?:\s*[–\-—]\s*(\d+))?\)/g;

function stripEmphasis(s) {
  return (s || "")
    .replace(/^[\s*_]+|[\s*_]+$/g, "")
    .trim();
}

function extractCitations(text) {
  const out = [];
  let m;
  CITATION_RX.lastIndex = 0;
  while ((m = CITATION_RX.exec(text))) {
    const pageStart = parseInt(m[3], 10);
    const pageEnd = m[4] ? parseInt(m[4], 10) : pageStart;
    out.push({
      book: stripEmphasis(m[1]),
      heading: stripEmphasis(m[2]),
      pageStart,
      pageEnd,
    });
  }
  const seen = new Set();
  return out.filter((c) => {
    const k = `${c.book}::${c.pageStart}-${c.pageEnd}`;
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });
}

function jumpToCitation(c) {
  const s = getState();
  const book = s.books.find((b) => norm(b.title) === norm(c.book) || norm(b.title).includes(norm(c.book)));
  if (!book) return;
  setState({ selectedBookId: book.id, selectedExtractionId: null });
  navigate("viewer");
  // Once extractions load for the book, find the one whose page range covers c.pageStart.
  const tryPick = () => {
    const ext = getState().extractionsByBook[book.id];
    if (!ext?.length) return false;
    const idx = ext.findIndex((x) =>
      x.page_start && x.page_end &&
      c.pageStart >= x.page_start && c.pageStart <= x.page_end
    );
    if (idx >= 0) setState({ selectedExtractionId: idx });
    return idx >= 0;
  };
  if (!tryPick()) {
    let attempts = 0;
    const t = setInterval(() => {
      attempts += 1;
      if (tryPick() || attempts > 20) clearInterval(t);
    }, 150);
  }
}

function norm(s) {
  return (s || "").toLowerCase().replace(/[^a-z0-9]+/g, "");
}
