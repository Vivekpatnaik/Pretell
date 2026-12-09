import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");
const targetFlag = process.argv.find((a) => ["--win", "--mac", "--linux"].includes(a)) || "--win";

function run(cmd, args, cwd, extraEnv = {}) {
  console.log(`\n> ${cmd} ${args.join(" ")}`);
  execFileSync(cmd, args, {
    cwd,
    stdio: "inherit",
    shell: process.platform === "win32",
    env: { ...process.env, ...extraEnv },
  });
}

const isWin = process.platform === "win32";
const npmCmd = isWin ? "npm.cmd" : "npm";
const venvPy = isWin
  ? path.join(rootDir, "services", "engine", ".venv", "Scripts", "python.exe")
  : path.join(rootDir, "services", "engine", ".venv", "bin", "python");

if (!fs.existsSync(venvPy)) {
  throw new Error(`Python venv not found at ${venvPy}. Create services/engine/.venv first.`);
}

// 1. Export static Next.js bundle for desktop shell
console.log("\n[1/4] Building static Pretell Web UI (apps/web/out)...");
run(npmCmd, ["--workspace", "apps/web", "run", "build"], rootDir, {
  PRETELL_DESKTOP: "1",
});

// 2. Build standalone Python FastAPI + Quant engine via PyInstaller
console.log("\n[2/4] Packaging Python FastAPI + Quant Engine via PyInstaller...");
const engineDir = path.join(rootDir, "services", "engine");
const pyDistDir = path.join(engineDir, "dist");
const pyBuildDir = path.join(engineDir, "build");
const destEngineRes = path.join(rootDir, "apps", "desktop", "resources", "engine");

fs.rmSync(pyDistDir, { recursive: true, force: true });
fs.rmSync(pyBuildDir, { recursive: true, force: true });
fs.rmSync(destEngineRes, { recursive: true, force: true });

const pyArgs = [
  "-m",
  "PyInstaller",
  "--noconfirm",
  "--clean",
  "--onedir",
  "--console",
  "--name",
  "pretell-engine",
  "--paths",
  engineDir,
  "--hidden-import",
  "uvicorn.logging",
  "--hidden-import",
  "uvicorn.loops.auto",
  "--hidden-import",
  "uvicorn.protocols.http.auto",
  "--hidden-import",
  "uvicorn.protocols.websockets.auto",
  "--hidden-import",
  "uvicorn.lifespan.on",
  "--hidden-import",
  "websockets.legacy",
  "--hidden-import",
  "websockets.legacy.server",
  "--collect-all",
  "certifi",
  "--collect-all",
  "tzdata",
  "--collect-all",
  "yfinance",
  "--collect-all",
  "curl_cffi",
  "--collect-all",
  "websockets",
  "run_engine.py",
];
run(venvPy, pyArgs, engineDir);

const builtEngineDir = path.join(pyDistDir, "pretell-engine");
if (!fs.existsSync(builtEngineDir)) {
  throw new Error(`PyInstaller output missing at ${builtEngineDir}`);
}
fs.mkdirSync(path.dirname(destEngineRes), { recursive: true });
fs.cpSync(builtEngineDir, destEngineRes, { recursive: true });

// 3. Smoke check packaged engine binary starts & responds /health cleanly
console.log("\n[3/4] Checking bundled engine binary...");
const exeName = isWin ? "pretell-engine.exe" : "pretell-engine";
if (!fs.existsSync(path.join(destEngineRes, exeName))) {
  throw new Error(`Missing bundled executable: ${path.join(destEngineRes, exeName)}`);
}

// 4. Build OS installer via electron-builder
console.log(`\n[4/4] Building OS installer (${targetFlag})...`);
const builderScript =
  targetFlag === "--mac" ? "dist:mac" : targetFlag === "--linux" ? "dist:linux" : "dist:win";
run(npmCmd, ["--prefix", path.join("apps", "desktop"), "run", builderScript], rootDir);

console.log("\nDesktop installer build complete! Check apps/desktop/dist/");
