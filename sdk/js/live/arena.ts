// A live check of the SDK against the real agent, the way sdk/python/tests/parity.py does it, in grid mode only.
//
//     node dist-test/live/arena.js openai|anthropic
//
// Starts its own container (NG_BOX, default ngsdk-ts) on its own display (NG_DISPLAY, default :89), serves the arena
// page in it, opens Chrome, and runs one task through `noground proxy` (NG_PROXY, default http://127.0.0.1:8788),
// which needs no API key. Needs Docker, the noground-sandbox image, NG_AGENT (static Linux agent) and NG_PAGE
// (bench/arena.html). Prints one JSON line. The container is removed at the end.

import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";

import { Anthropic, Computer, Docker, OpenAI, type Event } from "../src/index.js";

const variant = process.argv[2] ?? "openai";
const seed = Number(process.argv[3] ?? 1);
const MODEL = process.env.M ?? "gpt-6.1-terra";
const PROXY = process.env.NG_PROXY ?? "http://127.0.0.1:8788";
const BOX = process.env.NG_BOX ?? "ngsdk-ts";
const DISP = process.env.NG_DISPLAY ?? ":89";
const AGENT = process.env.NG_AGENT ?? "/var/tmp/noground/sdk-agent";
const PAGE = process.env.NG_PAGE ?? "arena.html";
const TASK = "Click every orange circle exactly once. Finish when none are left.";
const LIMIT = 120;

const SERVER = String.raw`
import http.server, sys, json, time
page = open(sys.argv[1], "rb").read()
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s): s.send_response(200); s.send_header("Content-Type", "text/html"); s.end_headers(); s.wfile.write(page)
    def do_POST(s):
        d = json.loads(s.rfile.read(int(s.headers["Content-Length"]))); d.pop("events", None); d["at"] = time.time()
        open("/tmp/result.json", "w").write(json.dumps(d)); s.send_response(204); s.end_headers()
    def log_message(*_): pass
http.server.ThreadingHTTPServer(("127.0.0.1", 8000), H).serve_forever()
`;

function docker(args: string[], input?: Buffer | string, check = true) {
  const r = spawnSync("docker", args, { input });
  if (check && r.status !== 0) throw new Error(`docker ${args[0]} failed: ${r.stderr}`);
  return r;
}

function put(path: string, data: Buffer | string) {
  docker(["exec", "-i", BOX, "sh", "-c", `cat > ${path}`], data);
}

function result(): Record<string, any> | null {
  const r = docker(["exec", BOX, "cat", "/tmp/result.json"], undefined, false);
  if (r.status !== 0 || !r.stdout.length) return null;
  try {
    return JSON.parse(r.stdout.toString());
  } catch {
    return null;
  }
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function main() {
  // A fresh sandbox for every run. Only this script's own container is ever removed.
  docker(["rm", "-f", BOX], undefined, false);
  docker(["run", "-d", "--rm", "--name", BOX, "--ipc=host", "--shm-size=1g", "-e", `DISPLAY=${DISP}`, "-v", "/tmp/.X11-unix:/tmp/.X11-unix", "noground-sandbox"]);
  await sleep(2000);
  put("/tmp/srv.py", SERVER);
  put("/tmp/page.html", readFileSync(PAGE));
  docker(["exec", "-d", BOX, "python3", "/tmp/srv.py", "/tmp/page.html"]);
  const url = `http://127.0.0.1:8000/?mode=grid&secs=90&size=64&n=40&speed=120&seed=${seed}&delay=45&post=/result`;
  docker(["exec", "-d", BOX, "google-chrome", "--no-sandbox", "--disable-gpu", "--ozone-platform=x11", `--app=${url}`, "--user-data-dir=/tmp/chrome",
    "--no-first-run", "--no-default-browser-check", "--disable-background-timer-throttling", "--window-position=0,0", "--window-size=1280,800"]);
  await sleep(5000);

  const model = variant === "openai"
    ? new OpenAI(MODEL, { apiKey: "local", baseUrl: PROXY + "/v1", reasoningEffort: "low" })
    : new Anthropic(MODEL, { apiKey: "local", baseUrl: PROXY });
  const events: Event[] = [];
  const pc = new Computer(new Docker(BOX, { display: DISP }), model, { apps: ["Google-chrome"], agent: AGENT, log: "/tmp/ng.log", onEvent: (e) => void events.push(e) });
  const t0 = Date.now();
  await pc.start();
  let finished = false;
  const task = pc.run(TASK, { timeout: LIMIT }).finally(() => (finished = true));
  let end: number | null = null;
  while (!finished && Date.now() - t0 < LIMIT * 1000) {
    if (end === null && result()) end = Date.now();
    if (end !== null && Date.now() - end > 15_000) break;
    await sleep(100);
  }
  if (!finished) await pc.stop();
  const r = await task;
  await pc.close();

  let own: Record<string, unknown> = {};
  const log = docker(["exec", BOX, "cat", "/tmp/ng.log"], undefined, false).stdout.toString();
  for (const line of log.split("\n")) if (line.includes('"summary"')) own = JSON.parse(line).e.summary;
  const got = result() ?? {};
  docker(["rm", "-f", BOX], undefined, false);
  console.log(JSON.stringify({
    variant, seed, model: MODEL, status: r.status, hits: got.hits ?? null, misses: got.misses ?? null, n: got.n ?? null,
    wall_s: Math.round(((got.at ? got.at * 1000 : Date.now()) - t0) / 100) / 10, sdk_usage: r.usage, sdk_calls: r.calls,
    turns: own.turns, says: events.filter((e) => ["say", "done", "ask"].includes(e.type)).map((e) => e.text).slice(-3),
  }));
}

main().catch((e) => {
  console.error(e);
  try {
    execFileSync("docker", ["rm", "-f", BOX], { stdio: "ignore" });
  } catch {
    // Already gone.
  }
  process.exit(1);
});
