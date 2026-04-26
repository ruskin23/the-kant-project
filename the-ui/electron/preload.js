const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("knowbaseDesktop", {
  runtime: "electron",
  data: {
    fetchBooks: () => ipcRenderer.invoke("data:fetch-books"),
    fetchExtractions: (bookId) => ipcRenderer.invoke("data:fetch-extractions", bookId),
    fetchToc: (bookId) => ipcRenderer.invoke("data:fetch-toc", bookId),
    resolvePdfSource: (bookId) => ipcRenderer.invoke("data:resolve-pdf-source", bookId),
    fetchDashboardSignals: () => ipcRenderer.invoke("data:fetch-dashboard-signals"),
  },
  agent: {
    start: () => ipcRenderer.invoke("agent:start"),
    send: (sessionId, text) => ipcRenderer.invoke("agent:send", { sessionId, text }),
    listSessions: () => ipcRenderer.invoke("agent:list-sessions"),
    loadHistory: (sessionId) => ipcRenderer.invoke("agent:load-history", sessionId),
    onEvent: (handler) => {
      const fn = (_e, evt) => handler(evt);
      ipcRenderer.on("agent:event", fn);
      return () => ipcRenderer.removeListener("agent:event", fn);
    },
    onStatus: (handler) => {
      const fn = (_e, evt) => handler(evt);
      ipcRenderer.on("agent:status", fn);
      return () => ipcRenderer.removeListener("agent:status", fn);
    },
  },
  indexer: {
    start: () => ipcRenderer.invoke("indexer:start"),
    search: (text, k, bookIds) => ipcRenderer.invoke("indexer:search", { text, k, bookIds }),
  },
  crawler: {
    scan: () => ipcRenderer.invoke("crawler:scan"),
    status: () => ipcRenderer.invoke("crawler:status"),
  },
});
