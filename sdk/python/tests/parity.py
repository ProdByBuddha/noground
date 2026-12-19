"""Parity check: the same task, page and model, run by noground itself and by the SDK.

    python parity.py VARIANT MODE SEED

VARIANT  cli        noground run (Claude Code for claude-* models, else Codex), on the host, looking at the sandbox's screen
         openai     the SDK, OpenAI Chat Completions format, agent inside the sandbox
         anthropic  the SDK, Anthropic Messages format, agent inside the sandbox
MODE     grid (click 40 circles), form, wait, jump (30 s of clicking a jumping circle)

Both SDK variants talk to `noground proxy` (NG_PROXY, default http://127.0.0.1:8788), which answers with Claude Code,
so no API is paid for. Needs Docker, the noground-sandbox image (sdk/sandbox), NG_AGENT (static Linux agent) and NG_CLI.
Prints one JSON line and appends it to NG_RESULTS.
"""

import asyncio
import json
import os
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
NG = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "src"))
from noground import Anthropic, Computer, Docker, OpenAI  # noqa: E402

variant, mode, seed = sys.argv[1], sys.argv[2], int(sys.argv[3])
MODEL = os.environ.get("M", "claude-sonnet-5-5")
PROXY = os.environ.get("NG_PROXY", "http://127.0.0.1:8788")
BOX, DISP = os.environ.get("NG_BOX", "ngsdk-test"), os.environ.get("NG_DISPLAY", ":88")
TASK = {"jump": "An orange circle jumps somewhere else each time it is clicked. Click it as many times as you can. Never finish; keep going until you are stopped. Do not use hit.",
        "grid": "Click every orange circle exactly once. Finish when none are left.",
        "form": "Fill in this form, then click Continue: event name Winter Meetup, city Duluth, Thursday, 45 guests, a workshop, parking needed, no outdoor seating. Finish when it says the event was created.",
        "wait": "An export is running. When the Open file button appears, click it at once. Do not click anything before that. Finish after you have clicked it."}[mode]
secs = {"jump": 30, "grid": 90, "form": 90, "wait": 60}[mode]
limit = {"jump": 75, "grid": 120, "form": 120, "wait": 110}[mode]
page = {"form": NG / "bench/freefall/form.html", "wait": NG / "bench/freefall/wait.html"}.get(mode, NG / "bench/arena.html")

SERVER = r'''
import http.server, sys, json, time
page = open(sys.argv[1], "rb").read()
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s): s.send_response(200); s.send_header("Content-Type", "text/html"); s.end_headers(); s.wfile.write(page)
    def do_POST(s):
        d = json.loads(s.rfile.read(int(s.headers["Content-Length"]))); d.pop("events", None); d["at"] = time.time()
        open("/tmp/result.json", "w").write(json.dumps(d)); s.send_response(204); s.end_headers()
    def log_message(*_): pass
http.server.ThreadingHTTPServer(("127.0.0.1", 8000), H).serve_forever()
'''


SSH = os.environ.get("NG_SSH")  # run Docker on another computer, for example user@server


def sh(*a, input=None, check=True):
    if SSH:
        import shlex
        a = ("ssh", "-T", "-o", "BatchMode=yes", SSH, " ".join(shlex.quote(x) for x in a))
    return subprocess.run(a, input=input, capture_output=True, check=check)


def put(path, data: bytes):
    sh("docker", "exec", "-i", BOX, "sh", "-c", f"cat > {path}", input=data)


def result():
    r = sh("docker", "exec", BOX, "cat", "/tmp/result.json", check=False)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout else None


# A fresh sandbox for every run: nothing carries over from the last one.
sh("docker", "rm", "-f", BOX, check=False)
sh("docker", "run", "-d", "--rm", "--name", BOX, "--ipc=host", "--shm-size=1g", "-e", f"DISPLAY={DISP}", "-v", "/tmp/.X11-unix:/tmp/.X11-unix", "noground-sandbox")
time.sleep(2)
put("/tmp/srv.py", SERVER.encode())
put("/tmp/page.html", page.read_bytes())
sh("docker", "exec", "-d", BOX, "python3", "/tmp/srv.py", "/tmp/page.html")
url = f"http://127.0.0.1:8000/?mode={mode}&secs={secs}&size=64&n=40&speed=120&seed={seed}&delay=45&post=/result"
sh("docker", "exec", "-d", BOX, "google-chrome", "--no-sandbox", "--disable-gpu", "--ozone-platform=x11", f"--app={url}", "--user-data-dir=/tmp/chrome",
   "--no-first-run", "--no-default-browser-check", "--disable-background-timer-throttling", "--window-position=0,0", "--window-size=1280,800")
time.sleep(5)

out = pathlib.Path(os.environ.get("NG_RUNS", "/var/tmp/noground/parity")) / f"{time.strftime('%m%d-%H%M%S')}-{variant}-{mode}-{seed}"
out.mkdir(parents=True)
t0 = time.time()
summary, status, events = {}, None, []

if variant == "cli":
    env = {k: os.environ[k] for k in ("HOME", "USER", "LANG", "PATH") if k in os.environ} | {"DISPLAY": DISP}
    p = subprocess.Popen([os.environ["NG_CLI"], "run", TASK, "--backend", "claude" if MODEL.startswith("claude") else "codex", "--model", MODEL, "--effort", "low", "--apps", "Google-chrome", "--log", str(out / "log.jsonl")],
                         stdin=subprocess.DEVNULL, stdout=open(out / "cli.out", "w"), stderr=open(out / "cli.err", "w"), env=env)
    end = None
    while time.time() - t0 < limit and p.poll() is None:
        if end is None and result():
            end = time.time()
        if end and time.time() - end > 15:
            break
        time.sleep(0.1)
    if p.poll() is None:
        p.send_signal(2)
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.terminate()
            p.wait(10)
    status = "exited" if p.returncode == 0 else f"code {p.returncode}"
    for line in open(out / "log.jsonl"):
        if '"summary"' in line:
            summary = json.loads(line)["e"]["summary"]
else:
    model = OpenAI(MODEL, api_key="local", base_url=PROXY + "/v1", reasoning_effort="low") if variant == "openai" else Anthropic(MODEL, api_key="local", base_url=PROXY)

    async def go():
        pc = Computer(Docker(BOX, display=DISP, host=SSH), model, apps=["Google-chrome"], agent=os.environ["NG_AGENT"], log="/tmp/ng.log", on_event=events.append)
        await pc.start()
        task = asyncio.create_task(pc.run(TASK, timeout=limit))
        end = None
        while not task.done() and time.time() - t0 < limit:
            if end is None and result():
                end = time.time()
            if end and time.time() - end > 15:
                break
            await asyncio.sleep(0.1)
        if not task.done():
            await pc.stop()
        r = await asyncio.wait_for(task, 20) if not task.done() else task.result()
        await pc.close()
        return r

    r = asyncio.run(go())
    status = r.status
    log = sh("docker", "exec", BOX, "cat", "/tmp/ng.log", check=False).stdout.decode()
    (out / "log.jsonl").write_text(log)
    for line in log.splitlines():
        if '"summary"' in line:
            summary = json.loads(line)["e"]["summary"]
    summary["sdk_usage"] = r.usage.as_dict()
    summary["sdk_calls"] = r.calls

got = result() or {}
sh("docker", "rm", "-f", BOX, check=False)
summary.pop("first_token_ms", None)
res = {"variant": variant, "mode": mode, "seed": seed, "model": MODEL, "status": status, "page": got, "wall_s": round((got.get("at") or time.time()) - t0, 1), "own": summary,
       "says": [e.get("text") for e in events if e.get("type") in ("say", "done", "ask")][-3:], "run": out.name}
(out / "result.json").write_text(json.dumps(res, indent=1))
with open(os.environ.get("NG_RESULTS", "/var/tmp/noground/parity/results.jsonl"), "a") as f:
    f.write(json.dumps(res) + "\n")
print(json.dumps(res))
