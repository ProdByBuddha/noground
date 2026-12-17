"""Live camera test: plays an IPN Hand test video into noground as if it were the webcam, in real time, and records what
Claude says next to the labelled gestures. Score with score.py. usage: cam.py VIDEO_NAME START_S SECS [-- extra noground options]
Environment: NG_BIN (the noground to test), TAG (run name), CAM_TASK (task text; task.txt is the one in docs/RESULTS.md),
CAM_DISPLAY (X display with a screen running, default :78). The videos are not included: IPN Hand, CC BY 4.0."""
import json, os, subprocess, sys, time, pathlib, statistics as S
H = "/var/tmp/noground/hands/"; NG = os.environ.get("NG_BIN") or os.path.join(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../.."), "target/release/noground"); FPS = 30
av = sys.argv[1:sys.argv.index("--")] if "--" in sys.argv else sys.argv[1:]; extra = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
name, start, secs = av[0], float(av[1]), float(av[2])
NAMES = {3: "click", 4: "click", 5: "throw up", 6: "throw down", 7: "throw left", 8: "throw right", 9: "open twice", 10: "double click", 11: "double click", 12: "zoom in", 13: "zoom out", 14: "grab"}
ev = []
for l in open(f"{H}ann/temporal_annotations/{name}.txt"):
    if l.strip():
        c, a, b = (int(x) for x in l.split(","))
        if c in NAMES and start + 8 < (a - 1) / FPS < start + secs - 2: ev.append((c, (a - 1) / FPS - start, b / FPS - start))
TASK = os.environ.get("CAM_TASK") or ("The camera picture shows a person making hand gestures. Ignore slow pointing and resting hands. Each time they make a quick gesture, "
        "say its name at once, using one of these words: click, double click, throw up, throw down, throw left, throw right, open twice, zoom in, zoom out, grab. "
        "Left and right are as seen in the camera picture. Say each gesture once. Do not click or type anything. Never finish.")
run = pathlib.Path(os.path.join(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../.."), f"runs/{time.strftime('%m%d-%H%M%S')}-{os.environ.get('TAG', 'x')}-{name.replace('#', '')}")); run.mkdir(parents=True)
cam = (f"docker run --rm -i -v {H}vid:/v:ro noground-desktop ffmpeg -hide_banner -loglevel error -nostdin -re -ss {start} -t {secs + 15} "
       f"-i '/v/{name}.avi' -vf scale=640:360:force_original_aspect_ratio=increase,crop=640:360,fps=12 -f rawvideo -pix_fmt bgra - | python3 -u {os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stamp.py')} {run}/camstart")
env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "CODEX_API_KEY", "ANTHROPIC_API_KEY")} | {"DISPLAY": os.environ.get("CAM_DISPLAY", ":78")}
br = subprocess.Popen(["/opt/google/chrome/chrome", "--ozone-platform=x11", "--disable-gpu", "--app=data:text/html,<body style='background:%23222'></body>", f"--user-data-dir={run}/chrome", "--no-first-run", "--window-position=0,0", "--window-size=1600,900"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(4)
t0 = time.time()
ng = subprocess.Popen([NG, "run", TASK, "--apps", "Google-chrome", "--camera", cam, "--log", str(run / "log.jsonl")] + extra, env=env, stdin=subprocess.DEVNULL, stdout=open(run / "out.txt", "w"), stderr=open(run / "err.txt", "w"))
while time.time() - t0 < secs + 6 and ng.poll() is None: time.sleep(0.2)
for p in (ng, br):
    if p.poll() is None: p.send_signal(2)
for p in (ng, br):
    try: p.wait(10)
    except subprocess.TimeoutExpired: p.terminate(); p.wait(5)
# the camera picture arrives about when noground starts; the log's clock starts with noground
said, cams, summ = [], None, {}
for l in open(run / "log.jsonl"):
    o = json.loads(l); e = o.get("e", {})
    s = json.dumps(e)
    if isinstance(e, dict) and "summary" in e: summ = e["summary"]
    if isinstance(e, dict) and isinstance(e.get("out"), str):
        import re
        for m in re.finditer(r'Say\("((?:[^"\\]|\\.)*)"\)', e["out"]):
            if e["out"].startswith(("Inject", "Do", "Run", "Check")) or True: said.append((o["t"] / 1000, m.group(1).lower(), e["out"][:12]))
json.dump({"t0": t0, "name": name, "start": start, "secs": secs, "events": ev, "said": said, "summary": summ, "run": str(run)}, open(run / "result.json", "w"))
print(json.dumps({"events": len(ev), "said": len(said), "summary": summ, "run": str(run)}))
