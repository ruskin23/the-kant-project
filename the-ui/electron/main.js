const { app, BrowserWindow, ipcMain } = require("electron");
const fs = require("fs");
const path = require("path");
const { pathToFileURL } = require("url");
const { spawn } = require("child_process");
const { Pool } = require("pg");

const REPO_ROOT = path.resolve(__dirname, "..", "..");
const AGENT_DIR = path.join(REPO_ROOT, "agent");
const INDEXER_DIR = path.join(REPO_ROOT, "indexer");
const CRAWLER_DIR = path.join(REPO_ROOT, "crawler");

if (process.env.KNOWBASE_UI_REMOTE_DEBUG) {
  app.commandLine.appendSwitch("remote-debugging-port", process.env.KNOWBASE_UI_REMOTE_DEBUG);
}

const DATABASE_URL = process.env.CRAWLER_DATABASE_URL || "postgresql://localhost/knowbase";
const STATIC_INDEX = path.resolve(__dirname, "..", "static", "index.html");

let mainWindow = null;
let pool = null;

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1520,
    height: 980,
    minWidth: 1100,
    minHeight: 760,
    backgroundColor: "#05070b",
    autoHideMenuBar: true,
    title: "The Kant Project",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  const initialRoute = process.env.KNOWBASE_UI_INITIAL_ROUTE;
  mainWindow.loadFile(STATIC_INDEX, initialRoute ? { hash: `/${initialRoute}` } : {});

  if (process.env.KNOWBASE_UI_DEVTOOLS === "1") {
    mainWindow.webContents.openDevTools({ mode: "detach" });
  }

  if (process.env.KNOWBASE_UI_FORWARD_CONSOLE === "1") {
    mainWindow.webContents.on("console-message", (...args) => {
      const d = args[1];
      if (d && typeof d === "object" && "message" in d) {
        process.stderr.write(`[renderer:${d.level || "log"}] ${d.sourceId || ""}:${d.lineNumber || 0} ${d.message}\n`);
      } else {
        const [, level, message, line, source] = args;
        const tag = ["verbose", "info", "warn", "error"][level] || "log";
        process.stderr.write(`[renderer:${tag}] ${source}:${line} ${message}\n`);
      }
    });
    mainWindow.webContents.on("render-process-gone", (_event, details) => {
      process.stderr.write(`[renderer:crash] ${JSON.stringify(details)}\n`);
    });
    mainWindow.webContents.on("did-fail-load", (_e, code, desc, url) => {
      process.stderr.write(`[renderer:fail-load] ${code} ${desc} ${url}\n`);
    });
  }
}

async function start() {
  await app.whenReady();
  pool = new Pool({
    connectionString: DATABASE_URL,
  });
  registerDataHandlers();
  registerAgentHandlers();
  registerIndexerHandlers();
  registerCrawlerHandlers();
  createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
}

app.on("before-quit", async () => {
  shutdownAgent();
  shutdownIndexer();
  if (pool) {
    await pool.end();
    pool = null;
  }
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    app.quit();
  }
});

start().catch((error) => {
  console.error(error);
  app.quit();
});

function registerDataHandlers() {
  ipcMain.handle("data:fetch-books", async () => {
    const rows = await query(`
      SELECT b.id, b.title, b.authors, b.total_pages, b.pdf_path,
             TO_CHAR(b.created_at, 'Mon DD, YYYY') AS created_at,
             (SELECT COUNT(*) FROM extractions e WHERE e.book_id = b.id) AS extraction_count
      FROM books b
      ORDER BY b.created_at DESC
    `);

    return rows.map((row) => ({
      ...row,
      has_pdf: Boolean(row.pdf_path && fs.existsSync(row.pdf_path)),
    }));
  });

  ipcMain.handle("data:fetch-extractions", async (_event, bookId) => {
    return query(`
      SELECT heading, content, level, page_start, page_end,
             line_start, line_end
      FROM extractions
      WHERE book_id = $1
      ORDER BY page_start, line_start
    `, [bookId]);
  });

  ipcMain.handle("data:fetch-toc", async (_event, bookId) => {
    return query(`
      SELECT id, level, title, page_number, parent_id
      FROM toc
      WHERE book_id = $1
      ORDER BY page_number, level
    `, [bookId]);
  });

  ipcMain.handle("data:fetch-dashboard-signals", async () => {
    const [crawl, embed, recentFiles, recentExtractions, experimentRows, agentRows] = await Promise.all([
      query(`
        SELECT
          GREATEST(0, EXTRACT(EPOCH FROM (now()::timestamp - MAX(discovered_at))))::bigint AS last_discovery_age_s,
          GREATEST(0, EXTRACT(EPOCH FROM (now()::timestamp - MAX(segmented_at))))::bigint AS last_segmentation_age_s,
          COUNT(*) FILTER (WHERE segmentation_status = 'pending') AS pending_segmentation,
          COUNT(*) FILTER (WHERE segmentation_status = 'failed') AS failed_segmentation,
          COUNT(*) FILTER (WHERE embedding_status = 'pending') AS pending_embedding,
          COUNT(*) FILTER (WHERE embedding_status = 'failed') AS failed_embedding,
          COUNT(*) AS total_files
        FROM source_files
      `),
      query(`
        SELECT
          GREATEST(0, EXTRACT(EPOCH FROM (now()::timestamp - MAX(finished_at))))::bigint AS last_run_finished_age_s,
          COUNT(*) FILTER (WHERE status = 'processed') AS runs_processed,
          COUNT(*) FILTER (WHERE status = 'failed') AS runs_failed,
          COUNT(DISTINCT experiment) AS experiment_count
        FROM embedding_runs
      `),
      query(`
        SELECT sf.normalized_name, sf.file_name, sf.segmentation_status, sf.embedding_status,
               GREATEST(0, EXTRACT(EPOCH FROM (now()::timestamp - sf.discovered_at)))::bigint AS discovered_age_s,
               GREATEST(0, EXTRACT(EPOCH FROM (now()::timestamp - sf.segmented_at)))::bigint AS segmented_age_s,
               GREATEST(0, EXTRACT(EPOCH FROM (now()::timestamp - sf.embedded_at)))::bigint AS embedded_age_s,
               b.title AS book_title
        FROM source_files sf
        LEFT JOIN books b ON b.id = sf.book_id
        ORDER BY GREATEST(
          COALESCE(sf.embedded_at, '-infinity'::timestamp),
          COALESCE(sf.segmented_at, '-infinity'::timestamp),
          COALESCE(sf.discovered_at, '-infinity'::timestamp)
        ) DESC
        LIMIT 8
      `),
      query(`
        SELECT e.id, e.heading, e.level, e.page_start, e.page_end, b.title AS book_title
        FROM extractions e
        JOIN books b ON b.id = e.book_id
        ORDER BY e.id DESC
        LIMIT 5
      `),
      query(`
        SELECT live_experiment, COUNT(*) AS file_count
        FROM source_files
        WHERE live_experiment IS NOT NULL
        GROUP BY live_experiment
        ORDER BY file_count DESC
        LIMIT 1
      `),
      query(`
        SELECT COUNT(*) AS total,
               GREATEST(0, EXTRACT(EPOCH FROM (now()::timestamp - MAX(updated_at))))::bigint AS last_active_age_s
        FROM chat_sessions
      `),
    ]);

    return {
      crawl: crawl[0] || {},
      embed: embed[0] || {},
      recentFiles,
      recentExtractions,
      liveExperiment: experimentRows[0]?.live_experiment || null,
      liveExperimentFileCount: experimentRows[0]?.file_count || 0,
      agentSessions: agentRows[0] || { total: 0, last_active_age_s: null },
    };
  });

  ipcMain.handle("data:resolve-pdf-source", async (_event, bookId) => {
    const rows = await query(`
      SELECT pdf_path
      FROM books
      WHERE id = $1
    `, [bookId]);

    const row = rows[0];
    if (!row || !row.pdf_path) {
      return {
        ok: false,
        detail: "No PDF path stored for this book",
      };
    }

    if (!fs.existsSync(row.pdf_path)) {
      return {
        ok: false,
        detail: `PDF file not found: ${row.pdf_path}`,
      };
    }

    return {
      ok: true,
      url: pathToFileURL(row.pdf_path).toString(),
    };
  });
}

async function query(text, params = []) {
  try {
    const result = await pool.query(text, params);
    return result.rows;
  } catch (error) {
    throw new Error(`Database query failed: ${error.message}`);
  }
}

// ---------- Agent (chat) subprocess + IPC ----------

let agentProc = null;
let agentReady = null; // Promise resolves once subprocess emits {type:"ready"}
let agentBuffer = "";
let agentReqCounter = 0;

function broadcast(channel, payload) {
  for (const win of BrowserWindow.getAllWindows()) {
    win.webContents.send(channel, payload);
  }
}

function ensureAgent() {
  if (agentProc) return agentReady;
  const env = { ...process.env, PYTHONUNBUFFERED: "1" };
  const proc = spawn("uv", ["run", "python", "main.py", "chat", "--ipc"], {
    cwd: AGENT_DIR,
    env,
    stdio: ["pipe", "pipe", "pipe"],
  });
  agentProc = proc;
  agentBuffer = "";

  agentReady = new Promise((resolve, reject) => {
    let resolved = false;
    const onLine = (line) => {
      let evt;
      try { evt = JSON.parse(line); } catch (_) { return; }
      if (evt.type === "ready" && !resolved) {
        resolved = true;
        broadcast("agent:status", { status: "ready" });
        resolve(evt);
      } else if (evt.type === "error" && !evt.reqId && !resolved) {
        resolved = true;
        reject(new Error(evt.message || "agent error"));
      } else {
        broadcast("agent:event", evt);
      }
    };

    proc.stdout.on("data", (chunk) => {
      agentBuffer += chunk.toString();
      let nl;
      while ((nl = agentBuffer.indexOf("\n")) >= 0) {
        const line = agentBuffer.slice(0, nl).trim();
        agentBuffer = agentBuffer.slice(nl + 1);
        if (line) onLine(line);
      }
    });

    proc.stderr.on("data", (chunk) => {
      process.stderr.write(`[agent] ${chunk}`);
    });

    proc.on("exit", (code, signal) => {
      process.stderr.write(`[agent] exited code=${code} signal=${signal}\n`);
      agentProc = null;
      agentReady = null;
      broadcast("agent:status", { status: "exited", code, signal });
      if (!resolved) reject(new Error(`agent exited before ready (code=${code})`));
    });
    proc.on("error", (err) => {
      process.stderr.write(`[agent] spawn error: ${err.message}\n`);
      if (!resolved) reject(err);
    });
  });

  broadcast("agent:status", { status: "starting" });
  return agentReady;
}

function shutdownAgent() {
  if (!agentProc) return;
  try { agentProc.stdin.end(); } catch (_) {}
  try { agentProc.kill("SIGTERM"); } catch (_) {}
  agentProc = null;
  agentReady = null;
}

function registerAgentHandlers() {
  ipcMain.handle("agent:start", async () => {
    await ensureAgent();
    return { ok: true };
  });

  ipcMain.handle("agent:send", async (_event, { sessionId, text }) => {
    if (!text || typeof text !== "string") throw new Error("text required");
    if (!sessionId || typeof sessionId !== "string") throw new Error("sessionId required");
    await ensureAgent();
    const reqId = `r${Date.now()}-${++agentReqCounter}`;
    const payload = JSON.stringify({ type: "send", session: sessionId, text, reqId }) + "\n";
    agentProc.stdin.write(payload);
    return { reqId };
  });

  ipcMain.handle("agent:list-sessions", async () => {
    const rows = await query(`
      SELECT s.session_id AS id,
             to_char(s.created_at, 'YYYY-MM-DD HH24:MI:SS') AS created_at,
             to_char(s.updated_at, 'YYYY-MM-DD HH24:MI:SS') AS updated_at,
             GREATEST(0, EXTRACT(EPOCH FROM (now()::timestamp - s.updated_at)))::bigint AS updated_age_s,
             (SELECT COUNT(*) FROM chat_messages m WHERE m.session_id = s.session_id) AS message_count,
             (
               SELECT
                 COALESCE(
                   m2.message_data->>'content',
                   m2.message_data->'content'->0->>'text'
                 )
               FROM chat_messages m2
               WHERE m2.session_id = s.session_id
                 AND m2.message_data->>'role' = 'user'
               ORDER BY m2.id ASC LIMIT 1
             ) AS first_user_text
      FROM chat_sessions s
      ORDER BY s.updated_at DESC
    `);
    return rows.map((row) => ({
      id: row.id,
      created_at: row.created_at,
      updated_at: row.updated_at,
      updated_age_s: row.updated_age_s,
      message_count: Number(row.message_count) || 0,
      first_user_text: row.first_user_text || "",
    }));
  });

  ipcMain.handle("agent:load-history", async (_event, sessionId) => {
    if (!sessionId) return [];
    const rows = await query(
      `
        SELECT message_data
        FROM chat_messages
        WHERE session_id = $1
        ORDER BY id ASC
      `,
      [sessionId],
    );
    const messages = [];
    for (const row of rows) {
      const data = row.message_data;
      if (!data || typeof data !== "object") continue;
      const role = data.role;
      let text = "";
      if (typeof data.content === "string") {
        text = data.content;
      } else if (Array.isArray(data.content)) {
        text = data.content
          .map((c) => (typeof c === "string" ? c : c.text || ""))
          .filter(Boolean)
          .join("");
      }
      if ((role === "user" || role === "assistant") && text.trim()) {
        messages.push({ role, text });
      }
    }
    return messages;
  });
}

// ---------- Indexer (retrieval) subprocess + IPC ----------

let indexerProc = null;
let indexerReady = null;
let indexerBuffer = "";
let indexerWaiters = new Map(); // reqId -> { resolve, reject }
let indexerReqCounter = 0;

function ensureIndexer() {
  if (indexerProc) return indexerReady;
  const env = { ...process.env, PYTHONUNBUFFERED: "1" };
  const proc = spawn("uv", ["run", "python", "main.py", "query-ipc"], {
    cwd: INDEXER_DIR,
    env,
    stdio: ["pipe", "pipe", "pipe"],
  });
  indexerProc = proc;
  indexerBuffer = "";

  indexerReady = new Promise((resolve, reject) => {
    let resolved = false;
    const onLine = (line) => {
      let evt;
      try { evt = JSON.parse(line); } catch (_) { return; }
      if (evt.type === "ready" && !resolved) {
        resolved = true;
        resolve(evt);
        return;
      }
      const reqId = evt.reqId;
      if (reqId && indexerWaiters.has(reqId)) {
        const waiter = indexerWaiters.get(reqId);
        indexerWaiters.delete(reqId);
        if (evt.type === "error") waiter.reject(new Error(evt.message || "indexer error"));
        else waiter.resolve(evt);
      }
    };

    proc.stdout.on("data", (chunk) => {
      indexerBuffer += chunk.toString();
      let nl;
      while ((nl = indexerBuffer.indexOf("\n")) >= 0) {
        const line = indexerBuffer.slice(0, nl).trim();
        indexerBuffer = indexerBuffer.slice(nl + 1);
        if (line) onLine(line);
      }
    });

    proc.stderr.on("data", (chunk) => {
      process.stderr.write(`[indexer] ${chunk}`);
    });

    proc.on("exit", (code, signal) => {
      process.stderr.write(`[indexer] exited code=${code} signal=${signal}\n`);
      for (const [, waiter] of indexerWaiters) waiter.reject(new Error("indexer exited"));
      indexerWaiters.clear();
      indexerProc = null;
      indexerReady = null;
      if (!resolved) reject(new Error(`indexer exited before ready (code=${code})`));
    });
    proc.on("error", (err) => {
      process.stderr.write(`[indexer] spawn error: ${err.message}\n`);
      if (!resolved) reject(err);
    });
  });
  return indexerReady;
}

function shutdownIndexer() {
  if (!indexerProc) return;
  try { indexerProc.stdin.end(); } catch (_) {}
  try { indexerProc.kill("SIGTERM"); } catch (_) {}
  indexerProc = null;
  indexerReady = null;
}

// ---------- Crawler subprocess (one-shot commands) ----------

function registerCrawlerHandlers() {
  ipcMain.handle("crawler:scan", async () => runCrawlerCommand(["scan"]));
  ipcMain.handle("crawler:status", async () => runCrawlerCommand(["status"]));
}

function runCrawlerCommand(args) {
  return new Promise((resolve, reject) => {
    const proc = spawn("uv", ["run", "python", "main.py", ...args], {
      cwd: CRAWLER_DIR,
      env: { ...process.env, PYTHONUNBUFFERED: "1" },
    });
    let stdout = "";
    let stderr = "";
    proc.stdout.on("data", (c) => { stdout += c.toString(); });
    proc.stderr.on("data", (c) => { stderr += c.toString(); });
    proc.on("error", reject);
    proc.on("exit", (code) => {
      resolve({ code, stdout, stderr });
    });
  });
}

function registerIndexerHandlers() {
  ipcMain.handle("indexer:start", async () => {
    await ensureIndexer();
    return { ok: true };
  });

  ipcMain.handle("indexer:search", async (_event, { text, k = 8, bookIds = null }) => {
    if (!text || typeof text !== "string") throw new Error("text required");
    await ensureIndexer();
    const reqId = `q${Date.now()}-${++indexerReqCounter}`;
    const payload = JSON.stringify({ type: "search", text, k, bookIds, reqId }) + "\n";
    return new Promise((resolve, reject) => {
      indexerWaiters.set(reqId, { resolve: (evt) => resolve(evt.results || []), reject });
      indexerProc.stdin.write(payload);
    });
  });
}
