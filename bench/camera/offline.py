"""Asks Claude about each picture camstrip made, one at a time with no memory, and scores the answers against the labels.
offline.py NAME DIR TASKFILE [N_PARALLEL]   Uses the signed-in Claude Code login only."""
import json, os, sys, subprocess, base64, glob, re, concurrent.futures as cf
name, d, taskf = sys.argv[1:4]; par = int(sys.argv[4]) if len(sys.argv) > 4 else 4
task = open(taskf).read().strip(); system = open(os.path.join(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../.."), "src/prompt.txt")).read()
env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "CODEX_API_KEY", "ANTHROPIC_API_KEY")}
def ask(img):
    msg = {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": f"TASK: {task}\nf1"}, {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(open(img, "rb").read()).decode()}}]}}
    p = subprocess.run([__import__("shutil").which("claude") or os.path.expanduser("~/.local/bin/claude"), "-p", "--model", "claude-sonnet-5-5", "--effort", "low", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--system-prompt", system],
                       input=json.dumps(msg) + "\n", capture_output=True, text=True, env=env, timeout=120)
    text, use = "", {}
    for l in p.stdout.splitlines():
        try: o = json.loads(l)
        except Exception: continue
        if o.get("type") == "result": text = o.get("result", ""); use = o.get("usage", {})
    return float(os.path.basename(img)[:-4]), text, use
imgs = sorted(glob.glob(f"{d}/*.jpg"), key=lambda p: float(os.path.basename(p)[:-4]))
with cf.ThreadPoolExecutor(par) as ex: res = list(ex.map(ask, imgs))
out = d + "/answers-" + os.path.basename(taskf) + ".json"; json.dump(res, open(out, "w"))
print("saved", out, len(res))
