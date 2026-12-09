const { app, BrowserWindow, Menu, dialog, ipcMain, shell } = require("electron");
const fs = require("node:fs");
const http = require("node:http");
const net = require("node:net");
const path = require("node:path");
const { spawn, execFileSync } = require("node:child_process");

const MIME_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".ico": "image/x-icon",
  ".woff": "font/woff",
  ".woff2": "font/woff2",
  ".ttf": "font/ttf",
  ".txt": "text/plain; charset=utf-8",
};

let mainWindow = null;
let uiServer = null;
let engineProc = null;
let currentEngineUrl = "http://127.0.0.1:8000";
let currentUiUrl = "http://127.0.0.1:3000";
let engineLogBuffer = [];
let desktopLogFile = null;

function logLine(line) {
  const stamped = `[${new Date().toISOString()}] ${line}`;
  engineLogBuffer.push(stamped);
  if (engineLogBuffer.length > 200) {
    engineLogBuffer = engineLogBuffer.slice(-200);
  }
  if (desktopLogFile) {
    try {
      fs.appendFileSync(desktopLogFile, stamped + "\n", "utf8");
    } catch {
      // ignore log write failure
    }
  }
}

function isPortAvailable(port) {
  return new Promise((resolve) => {
    const srv = net.createServer();
    srv.unref();
    srv.on("error", () => resolve(false));
    srv.listen(port, "127.0.0.1", () => {
      srv.close(() => resolve(true));
    });
  });
}

async function pickPort(preferredPort) {
  if (await isPortAvailable(preferredPort)) {
    return preferredPort;
  }
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on("error", reject);
    srv.listen(0, "127.0.0.1", () => {
      const addr = srv.address();
      const port = typeof addr === "object" && addr ? addr.port : preferredPort;
      srv.close(() => resolve(port));
    });
  });
}

function getWebOutDir() {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, "web");
  }
  return path.resolve(__dirname, "..", "..", "web", "out");
}

function getEngineCommand() {
  const exeName = process.platform === "win32" ? "pretell-engine.exe" : "pretell-engine";
  if (app.isPackaged) {
    const exePath = path.join(process.resourcesPath, "engine", exeName);
    return { command: exePath, args: [], cwd: path.dirname(exePath) };
  }
  const bundledExe = path.resolve(__dirname, "..", "resources", "engine", exeName);
  if (fs.existsSync(bundledExe)) {
    return { command: bundledExe, args: [], cwd: path.dirname(bundledExe) };
  }
  const repoRoot = path.resolve(__dirname, "..", "..", "..");
  const venvPy =
    process.platform === "win32"
      ? path.join(repoRoot, "services", "engine", ".venv", "Scripts", "python.exe")
      : path.join(repoRoot, "services", "engine", ".venv", "bin", "python");
  const runPy = path.join(repoRoot, "services", "engine", "run_engine.py");
  return { command: venvPy, args: [runPy], cwd: path.join(repoRoot, "services", "engine") };
}

function ensureUserEnvFile(dataDir) {
  fs.mkdirSync(dataDir, { recursive: true });
  const envPath = path.join(dataDir, ".env");
  if (!fs.existsSync(envPath)) {
    const template = [
      "# Pretell Desktop User Settings",
      "# Add optional free API keys below and restart Pretell from File -> Restart Engine.",
      "# Yahoo Finance, NSE/BSE, Binance & Frankfurter FX work out of the box with zero keys.",
      "",
      "FINNHUB_API_KEY=",
      "FRED_API_KEY=",
      "GEMINI_API_KEY=",
      "GROQ_API_KEY=",
      "",
      "# Keep false unless intentionally enabling real-money broker dispatch:",
      "LIVE_TRADING_ENABLED=false",
      "",
    ].join("\n");
    fs.writeFileSync(envPath, template, "utf8");
  }
  return envPath;
}

function startStaticUiServer(webDir, uiPort, engineUrl) {
  const wsEngineUrl = engineUrl.replace(/^http/i, "ws");
  const csp = [
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline' 'unsafe-eval'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    `connect-src 'self' ${engineUrl} ${wsEngineUrl} http://127.0.0.1:8000 ws://127.0.0.1:8000`,
    "frame-ancestors 'none'",
    "object-src 'none'",
    "base-uri 'self'",
  ].join("; ");

  return new Promise((resolve, reject) => {
    const server = http.createServer((req, res) => {
      const reqUrl = new URL(req.url || "/", `http://127.0.0.1:${uiPort}`);
      let relPath = decodeURIComponent(reqUrl.pathname);
      if (relPath === "/" || relPath === "") {
        relPath = "/index.html";
      }
      const safePath = path.normalize(relPath).replace(/^(\.\.[/\\])+/, "");
      let filePath = path.join(webDir, safePath);
      if (!filePath.startsWith(webDir)) {
        res.writeHead(403);
        res.end("Forbidden");
        return;
      }
      if (!fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
        const htmlFallback = `${filePath}.html`;
        if (fs.existsSync(htmlFallback) && fs.statSync(htmlFallback).isFile()) {
          filePath = htmlFallback;
        } else {
          filePath = path.join(webDir, "index.html");
        }
      }
      if (!fs.existsSync(filePath)) {
        res.writeHead(404);
        res.end("Desktop UI bundle not found. Run npm run desktop:build first.");
        return;
      }
      const ext = path.extname(filePath).toLowerCase();
      res.writeHead(200, {
        "Content-Type": MIME_TYPES[ext] || "application/octet-stream",
        "Content-Security-Policy": csp,
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Cache-Control": ext === ".html" ? "no-store" : "public, max-age=31536000, immutable",
      });
      fs.createReadStream(filePath).pipe(res);
    });

    server.on("error", reject);
    server.listen(uiPort, "127.0.0.1", () => resolve(server));
  });
}

function stopEngineProcess() {
  if (!engineProc || engineProc.killed) {
    engineProc = null;
    return;
  }
  const pid = engineProc.pid;
  try {
    if (process.platform === "win32" && pid) {
      execFileSync("taskkill", ["/PID", String(pid), "/T", "/F"], { stdio: "ignore" });
    } else {
      engineProc.kill("SIGTERM");
    }
  } catch {
    try {
      engineProc.kill();
    } catch {
      // ignore already exited
    }
  } finally {
    engineProc = null;
  }
}

async function waitForEngineHealth(engineUrl, timeoutMs = 35000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(`${engineUrl}/health`);
      if (res.ok) {
        return true;
      }
    } catch {
      // engine still warming up
    }
    if (engineProc && engineProc.exitCode !== null) {
      throw new Error(`Engine exited early with code ${engineProc.exitCode}`);
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error("Timed out waiting for Pretell AI Engine to start.");
}

async function startBackendEngine(enginePort, uiPort, dataDir) {
  stopEngineProcess();
  const { command, args, cwd } = getEngineCommand();
  if (!fs.existsSync(command)) {
    throw new Error(`Engine binary/python not found at: ${command}`);
  }
  const launchArgs = [...args, "--host", "127.0.0.1", "--port", String(enginePort)];
  const env = {
    ...process.env,
    PRETELL_DATA_DIR: dataDir,
    PRETELL_ENGINE_HOST: "127.0.0.1",
    PRETELL_ENGINE_PORT: String(enginePort),
    ENGINE_ENV: "development",
    TRUSTED_HOSTS: "127.0.0.1,localhost,testserver",
    CORS_ORIGINS: `http://127.0.0.1:${uiPort},http://localhost:${uiPort},http://127.0.0.1:3000,http://localhost:3000`,
    PYTHONUNBUFFERED: "1",
  };

  logLine(`Launching engine: ${command} ${launchArgs.join(" ")}`);
  engineProc = spawn(command, launchArgs, {
    cwd,
    env,
    windowsHide: true,
    stdio: ["ignore", "pipe", "pipe"],
  });

  engineProc.stdout?.on("data", (chunk) => logLine(String(chunk).trimEnd()));
  engineProc.stderr?.on("data", (chunk) => logLine(String(chunk).trimEnd()));
  engineProc.on("exit", (code) => {
    logLine(`Engine process exited with code ${code}`);
  });

  await waitForEngineHealth(`http://127.0.0.1:${enginePort}`);
}

function buildSplashDataUrl() {
  const html = `<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<title>Pretell AI Trading Terminal</title>
<style>
  body { margin:0; font-family: system-ui, -apple-system, sans-serif; background:#090b10; color:#f4f4f5; height:100vh; display:flex; align-items:center; justify-content:center; }
  .box { text-align:center; padding:32px; border:1px solid #232836; border-radius:16px; background:#11141d; max-width:420px; }
  .badge { display:inline-block; padding:4px 10px; border-radius:999px; background:rgba(16,185,129,.15); color:#34d399; font-size:12px; font-weight:700; margin-bottom:12px; }
  h1 { margin:0 0 8px; font-size:20px; }
  p { margin:0; font-size:13px; color:#9ca3af; line-height:1.5; }
  .spin { width:28px; height:28px; border:3px solid #232836; border-top-color:#10b981; border-radius:50%; margin:18px auto 0; animation:s .8s linear infinite; }
  @keyframes s { to { transform:rotate(360deg); } }
</style>
</head>
<body>
  <div class="box">
    <div class="badge">PRETELL DESKTOP ENGINE</div>
    <h1>Pretell AI Trading Terminal</h1>
    <p>Starting local Python Quant Engine, Live Market Feeds &amp; Risk Engine...</p>
    <div class="spin"></div>
  </div>
</body>
</html>`;
  return `data:text/html;charset=utf-8,${encodeURIComponent(html)}`;
}

function installAppMenu(dataDir, uiPort, enginePort) {
  const template = [
    {
      label: "File",
      submenu: [
        {
          label: "Open Settings & Data Folder (.env)",
          click: () => {
            void shell.openPath(dataDir);
          },
        },
        {
          label: "Restart Quant Engine",
          click: async () => {
            try {
              if (mainWindow) {
                await mainWindow.loadURL(buildSplashDataUrl());
              }
              await startBackendEngine(enginePort, uiPort, dataDir);
              if (mainWindow) {
                await mainWindow.loadURL(
                  `${currentUiUrl}/?engineUrl=${encodeURIComponent(currentEngineUrl)}`
                );
              }
            } catch (err) {
              dialog.showErrorBox(
                "Engine Restart Failed",
                err instanceof Error ? err.message : String(err)
              );
            }
          },
        },
        { type: "separator" },
        { role: "quit" },
      ],
    },
    {
      label: "Edit",
      submenu: [
        { role: "undo" },
        { role: "redo" },
        { type: "separator" },
        { role: "cut" },
        { role: "copy" },
        { role: "paste" },
        { role: "selectAll" },
      ],
    },
    {
      label: "View",
      submenu: [
        { role: "reload" },
        { role: "forceReload" },
        { role: "toggleDevTools" },
        { type: "separator" },
        { role: "resetZoom" },
        { role: "zoomIn" },
        { role: "zoomOut" },
        { role: "togglefullscreen" },
      ],
    },
    {
      label: "Help",
      submenu: [
        {
          label: "View Engine Startup Logs",
          click: () => {
            dialog.showMessageBox({
              type: "info",
              title: "Pretell Engine Logs",
              message: `Engine URL: ${currentEngineUrl}\nData Dir: ${dataDir}`,
              detail: engineLogBuffer.slice(-25).join("\n") || "No logs yet.",
            });
          },
        },
        {
          label: "About & Risk Disclosure",
          click: () => {
            dialog.showMessageBox({
              type: "info",
              title: "Pretell AI Trading Terminal",
              message: "Pretell AI Trading Terminal v0.1.0",
              detail:
                "Educational market analytics, charting, backtesting, and paper-first execution software.\nNot SEBI/SEC/FINRA registered advice. Live broker dispatch requires explicit .env unlock.",
            });
          },
        },
      ],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

function createWindow() {
  const iconCandidate = path.resolve(__dirname, "..", "resources", "icon.png");
  mainWindow = new BrowserWindow({
    width: 1420,
    height: 900,
    minWidth: 1024,
    minHeight: 680,
    title: "Pretell — Global AI Trading Terminal",
    backgroundColor: "#f8fafc",
    ...(fs.existsSync(iconCandidate) ? { icon: iconCandidate } : {}),
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
      allowRunningInsecureContent: false,
      preload: path.join(__dirname, "preload.cjs"),
    },
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("https://")) {
      void shell.openExternal(url);
    }
    return { action: "deny" };
  });

  mainWindow.on("closed", () => {
    mainWindow = null;
  });

  return mainWindow;
}

const gotSingleLock = app.requestSingleInstanceLock();
if (!gotSingleLock) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });

  app.whenReady().then(async () => {
    const dataDir = app.getPath("userData");
    desktopLogFile = path.join(dataDir, "desktop.log");
    ensureUserEnvFile(dataDir);
    logLine(`Desktop ready. Packaged=${app.isPackaged} dataDir=${dataDir}`);

    ipcMain.handle("pretell:open-data-folder", () => shell.openPath(dataDir));
    ipcMain.handle("pretell:get-desktop-info", () => ({
      appVersion: app.getVersion(),
      dataDir,
      engineUrl: currentEngineUrl,
      uiUrl: currentUiUrl,
    }));

    const win = createWindow();
    await win.loadURL(buildSplashDataUrl());

    try {
      const uiPort = await pickPort(3000);
      const enginePort = await pickPort(8000);
      currentUiUrl = `http://127.0.0.1:${uiPort}`;
      currentEngineUrl = `http://127.0.0.1:${enginePort}`;
      logLine(`Picked ports uiPort=${uiPort} enginePort=${enginePort}`);

      installAppMenu(dataDir, uiPort, enginePort);

      const webOutDir = getWebOutDir();
      logLine(`Starting static UI server from ${webOutDir}`);
      uiServer = await startStaticUiServer(webOutDir, uiPort, currentEngineUrl);
      await startBackendEngine(enginePort, uiPort, dataDir);
      logLine(`Engine healthy! Loading UI URL ${currentUiUrl}`);

      await win.loadURL(
        `${currentUiUrl}/?engineUrl=${encodeURIComponent(currentEngineUrl)}`
      );
      logLine("Main UI loaded successfully.");
    } catch (err) {
      const detail = `${err instanceof Error ? err.message : String(err)}\n\n${engineLogBuffer
        .slice(-15)
        .join("\n")}`;
      logLine(`FATAL ERROR: ${detail}`);
      dialog.showErrorBox("Failed to Start Pretell Desktop", detail);
      app.quit();
    }
  });

  app.on("before-quit", () => {
    stopEngineProcess();
    if (uiServer) {
      try {
        uiServer.close();
      } catch {
        // ignore
      }
      uiServer = null;
    }
  });

  app.on("window-all-closed", () => {
    stopEngineProcess();
    if (process.platform !== "darwin") {
      app.quit();
    }
  });
}
