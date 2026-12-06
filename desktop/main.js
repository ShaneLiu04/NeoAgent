/**
 * NeoAgent Studio — Production Electron Main Process
 *
 * Spawns the embedded Python `neoagent.desktop` control-plane server on a free
 * loopback port, waits for `/api/health`, and mounts a security-hardened
 * BrowserWindow (`contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`).
 */

const { app, BrowserWindow, ipcMain, dialog, shell } = require("electron");
const { spawn } = require("child_process");
const http = require("http");
const net = require("net");
const path = require("path");

let pyBackend = null;
let mainWindow = null;
let shuttingDown = false;

function findFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.listen(0, "127.0.0.1", () => {
      const port = srv.address().port;
      srv.close(() => resolve(port));
    });
    srv.on("error", reject);
  });
}

function waitForHealth(url, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  return new Promise((resolve, reject) => {
    const check = () => {
      http
        .get(`${url}/api/health`, (res) => {
          res.resume();
          if (res.statusCode === 200) resolve();
          else retry();
        })
        .on("error", retry);
    };
    const retry = () => {
      if (Date.now() > deadline) reject(new Error("Backend health check timed out"));
      else setTimeout(check, 150);
    };
    check();
  });
}

function stopBackend() {
  shuttingDown = true;
  if (pyBackend) {
    pyBackend.kill();
    pyBackend = null;
  }
}

function failAndQuit(message) {
  if (shuttingDown) return;
  stopBackend();
  dialog.showErrorBox("NeoAgent Studio failed to start", String(message));
  app.quit();
}

function isAppUrl(target, serverUrl) {
  try {
    return new URL(target).origin === new URL(serverUrl).origin;
  } catch {
    return false;
  }
}

async function createStudioWindow() {
  const port = await findFreePort();
  const repoRoot = process.env.NEOAGENT_PROJECT_ROOT || path.resolve(__dirname, "..");
  const pyBin = process.env.NEOAGENT_PYTHON || "python";

  pyBackend = spawn(
    pyBin,
    ["-m", "neoagent.desktop", "--root", repoRoot, "--port", String(port), "--headless"],
    {
      cwd: repoRoot,
      env: { ...process.env, PYTHONPATH: path.resolve(__dirname, "..") },
      stdio: "ignore",
    }
  );
  // A missing interpreter (ENOENT) is emitted here; unhandled it crashes the main process.
  pyBackend.on("error", (err) => failAndQuit(`Could not start the Python backend (${pyBin}): ${err.message}`));
  pyBackend.on("exit", (code) => {
    pyBackend = null;
    if (!shuttingDown && !mainWindow) failAndQuit(`Python backend exited early (code ${code})`);
  });

  const serverUrl = `http://127.0.0.1:${port}`;
  await waitForHealth(serverUrl);

  mainWindow = new BrowserWindow({
    width: 1460,
    height: 920,
    minWidth: 1080,
    minHeight: 700,
    title: "NeoAgent Studio",
    backgroundColor: "#0b0f19",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  // Register navigation guards before any content loads: the window must only ever show
  // the local Studio origin; http(s) links open in the system browser instead.
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//.test(url) && !isAppUrl(url, serverUrl)) shell.openExternal(url);
    return { action: "deny" };
  });
  mainWindow.webContents.on("will-navigate", (event, url) => {
    if (!isAppUrl(url, serverUrl)) event.preventDefault();
  });
  mainWindow.on("closed", () => {
    mainWindow = null;
  });

  await mainWindow.loadURL(serverUrl);
}

ipcMain.handle("neoagent:pickWorkspace", async () => {
  const res = await dialog.showOpenDialog({ properties: ["openDirectory"] });
  return res.canceled ? null : res.filePaths[0];
});

app.whenReady().then(() => createStudioWindow().catch((err) => failAndQuit(err.message)));

app.on("window-all-closed", () => {
  stopBackend();
  if (process.platform !== "darwin") app.quit();
});

// Cmd+Q on macOS skips `window-all-closed`; never leave the backend orphaned.
app.on("will-quit", stopBackend);
