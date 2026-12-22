import { spawn } from "node:child_process";

function origin(name, schemes) {
  const url = new URL(process.env[name] ?? "");
  if (!schemes.includes(url.protocol) || process.env[name] !== url.origin) {
    throw new Error("Invalid deployment origin for " + name);
  }
}

try {
  origin("TWIGGY_WEB_ORIGIN", ["https:"]);
  origin("TWIGGY_API_URL", ["https:", "http:"]);
} catch {
  console.error(
    "Set valid TWIGGY_WEB_ORIGIN and TWIGGY_API_URL before starting.",
  );
  process.exit(1);
}

const port = Number(process.env.PORT ?? 3000);
if (!Number.isInteger(port) || port < 1 || port > 65535) process.exit(1);
const server = spawn(
  process.execPath,
  [
    "./node_modules/next/dist/bin/next",
    "start",
    "--hostname",
    "0.0.0.0",
    "--port",
    String(port),
  ],
  { stdio: "inherit" },
);
for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, () => server.kill(signal));
}
server.on("exit", (code) => (process.exitCode = code ?? 1));
