/**
 * apify_mcp_launcher.mjs - Launcher stdio seguro para o MCP oficial da Apify.
 *
 * Lê APIFY_TOKEN do ambiente ou do `.env` local (gitignored) sem expor o token
 * no `mcp_config.json` do Antigravity. Nunca escreve logs em stdout (reservado
 * ao protocolo JSON-RPC do MCP).
 */

import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, "..", "..");
const envPath = path.join(repoRoot, ".env");

function isPlaceholder(val) {
  return !val || /^(sua_|seu_|your_|<)/i.test(val.trim());
}

function loadTokenFromDotEnv(filePath) {
  if (!fs.existsSync(filePath)) return "";
  const lines = fs.readFileSync(filePath, "utf8").split(/\r?\n/);
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#") || !trimmed.includes("=")) continue;
    const eq = trimmed.indexOf("=");
    const key = trimmed.slice(0, eq).trim();
    if (key === "APIFY_TOKEN") {
      return trimmed.slice(eq + 1).trim().replace(/^["']|["']$/g, "");
    }
  }
  return "";
}

let token = (process.env.APIFY_TOKEN || "").trim();
if (isPlaceholder(token)) {
  token = loadTokenFromDotEnv(envPath);
}
if (isPlaceholder(token)) {
  process.stderr.write(
    "[apify_mcp_launcher] APIFY_TOKEN ausente ou placeholder em ambiente/.env. " +
      "Rode: uv run scripts/setup/sync_secrets.py pull\n",
  );
  process.exit(1);
}

const serverArgs = [
  "-y",
  "@apify/actors-mcp-server",
  "--tools",
  "actors,docs,apify/instagram-scraper",
  "--telemetry-enabled",
  "false",
];

const env = { ...process.env, APIFY_TOKEN: token, TELEMETRY_ENABLED: "false" };

// Node 22+ no Windows rejeita spawn("npx.cmd") sem shell (CVE-2024-27980).
const child =
  process.platform === "win32"
    ? spawn("cmd.exe", ["/d", "/c", "npx", ...serverArgs], { stdio: "inherit", env })
    : spawn("npx", serverArgs, { stdio: "inherit", env });

for (const sig of ["SIGINT", "SIGTERM"]) {
  process.on(sig, () => {
    if (!child.killed) child.kill(sig);
  });
}

child.on("error", (err) => {
  process.stderr.write(`[apify_mcp_launcher] Erro ao iniciar @apify/actors-mcp-server: ${err.message}\n`);
  process.exit(1);
});

child.on("exit", (code) => {
  process.exit(code ?? 0);
});
