"""Runs one benchmark: opens the target page in its own browser window, lets noground loose on it, and
reports what the page itself counted. Usage: scripts/bench.py MODE [--task T] [--script F] [--secs N] [--record F] [-- extra noground options]"""
import argparse, http.server, json, os, pathlib, subprocess, sys, tempfile, threading, time
root = pathlib.Path(__file__).parent.parent
TASKS = {
 'moving': 'An orange circle drifts around the dark area and jumps somewhere else each time it is clicked. Click it as many times as you can. Do not use hit. Never finish; keep going until you are stopped.',
 'jump': 'An orange circle jumps somewhere else each time it is clicked. Click it as many times as you can. Do not use hit. Never finish; keep going until you are stopped.',
 'grid': 'Click every orange circle exactly once, all of them in one reply, then say done when none are left.',
 'react': 'An orange circle appears at a random place after a pause. Click it as soon as it appears. Do not use hit. Never finish.',
}
p = argparse.ArgumentParser(); p.add_argument('mode'); p.add_argument('--task'); p.add_argument('--reflex', action='store_true'); p.add_argument('--script'); p.add_argument('--secs', type=int, default=30)
p.add_argument('--size', type=int, default=64); p.add_argument('--n', type=int, default=40); p.add_argument('--speed', type=int, default=120); p.add_argument('--seed', type=int, default=1); p.add_argument('--record'); p.add_argument('--limit', type=int, default=0)
a, extra = p.parse_known_args(); extra = [x for x in extra if x != '--']
got = {}; done = threading.Event()
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s): s.send_response(200); s.send_header('Content-Type', 'text/html'); s.end_headers(); s.wfile.write((root/'bench/arena.html').read_bytes())
    def do_POST(s): got.update(json.loads(s.rfile.read(int(s.headers['Content-Length'])))); s.send_response(204); s.end_headers(); done.set()
    def log_message(*_): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); port = srv.server_port; threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{port}/?mode={a.mode}&secs={a.secs}&size={a.size}&n={a.n}&speed={a.speed}&seed={a.seed}&post=/result'
tmp = tempfile.mkdtemp(prefix='ngbench'); stamp = time.strftime('%m%d-%H%M%S'); run = root/'runs'/f'{stamp}-{a.mode}'; run.mkdir(parents=True)
mac = sys.platform == 'darwin'
br = subprocess.Popen(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' if mac else '/opt/google/chrome/chrome', *([] if mac else ['--ozone-platform=x11', '--disable-gpu']), f'--app={url}', f'--user-data-dir={tmp}', '--no-first-run', '--disable-features=BatterySaverModeAvailable,RenderBlockingFullFrameRate', '--disable-background-timer-throttling', '--no-default-browser-check', *(['--window-position=0,33', '--window-size=1512,860'] if mac else ['--window-position=0,0', '--window-size=1600,900'])], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(4)
task = a.task or (TASKS[a.mode] if not a.reflex else f'An orange circle moves around the dark area and jumps when clicked. Box it tightly with a hit line, max 5000 fires, for {a.secs + 5} seconds, so the program clicks it wherever it goes. Then wait. Never finish.')
args = ['run', task, '--apps', 'Google Chrome' if mac else 'Google-chrome', '--log', str(run/'log.jsonl')] + (['--script', os.path.abspath(a.script)] if a.script else []) + (['--record', os.path.abspath(a.record)] if a.record else []) + extra
if mac: cmd = ['open', '-n', '-W', '--env', f'NOGROUND_DEBUG={run}', '--stdout', str(run/'out.txt'), '--stderr', str(run/'err.txt'), str(root/'dist/noground.app'), '--args'] + args
else: cmd = [str(root/'target/release/noground')] + args
ng = subprocess.Popen(cmd, stdin=subprocess.DEVNULL) if mac else subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=open(run/'out.txt', 'w'), stderr=open(run/'err.txt', 'w'))
t = time.time(); limit = a.limit or a.secs + 45
while time.time() - t < limit and not done.is_set() and ng.poll() is None: time.sleep(0.1)
time.sleep(0.5)
def mine():
    if not mac: return ng.pid
    # only the noground process this script started: it carries this run's log path
    for l in subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout.splitlines():
        pid, cmd = l.strip().split(' ', 1)
        if 'noground.app/Contents/MacOS/noground' in cmd and str(run) in cmd: return int(pid)
if ng.poll() is None and (pid := mine()): os.kill(pid, 2)
try: ng.wait(12)
except subprocess.TimeoutExpired: pass
br.terminate()
if not got: got['error'] = 'the page never finished'
ev = got.pop('events', []); (run/'events.json').write_text(json.dumps(ev))
log = [json.loads(l) for l in open(run/'log.jsonl')] if (run/'log.jsonl').exists() else []
s = next((l['e']['summary'] for l in log if 'summary' in l['e']), {})
if s: ft = sorted(s.pop('first_token_ms')); got['noground'] = s | {'median_first_token_ms': ft[len(ft)//2] if ft else None}
if s and got.get('hits'): got['tokens_per_hit'] = round((s['input'] + s['output']) / got['hits'], 1)
(run/'result.json').write_text(json.dumps(got, indent=1)); print(json.dumps(got, indent=1)); print('run folder:', run)
for f in ('err.txt',): 
    if (run/f).exists() and (t := (run/f).read_text().strip()): print(f, t[-600:])
