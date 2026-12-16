"""Times a ten-step export in a small app, planning ahead or not. Mac. Usage: scripts/steps.py [runs]"""
import http.server, json, os, pathlib, statistics as st, subprocess, sys, tempfile, threading, time
root = pathlib.Path(__file__).parent.parent; got = []
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a): super().__init__(*a, directory=str(root/'demos'))
    def do_POST(s): got.append((time.time(), s.path.split('?')[1])); s.send_response(204); s.end_headers()
    def log_message(*_): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
TASK = 'Export this report: File menu, Export, Document, then choose PDF, Continue, All pages, Next, name it Q4 report, Finish.'
R = {'ahead': [], 'step by step': []}
for i in range(int(sys.argv[1]) if len(sys.argv) > 1 else 3):
    for mode, extra in (('ahead', []), ('step by step', ['--no-ahead'])):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix='ngsteps')); got.clear()
        br = subprocess.Popen(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', f'--app=http://127.0.0.1:{srv.server_port}/steps.html', f'--user-data-dir={tmp}/c', '--no-first-run', '--no-default-browser-check', '--window-position=915,60', '--window-size=590,640'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(3.5)
        p = subprocess.Popen(['open', '-n', '-W', '--env', f'NOGROUND_DEBUG={tmp}', '--stderr', f'{tmp}/err', str(root/'dist/noground.app'), '--args', 'run', TASK, '--apps', 'Google Chrome', '--log', f'{tmp}/log', '--max-turns', '40', *extra])
        t = time.time()
        while p.poll() is None and time.time() - t < 60: time.sleep(0.1)
        if p.poll() is None:
            for l in subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout.splitlines():
                pid, cmd = l.strip().split(' ', 1)
                if 'noground.app/Contents/MacOS/noground' in cmd and str(tmp) in cmd: os.kill(int(pid), 2)
            p.wait(10)
        br.terminate(); L = [json.loads(l) for l in open(tmp/'log')]
        s = next((l['e']['summary'] for l in L if 'summary' in l['e']), {}); t0 = next((l['t'] for l in L if 'send' in l['e']), 0)
        names = [g[1] for g in got]; done = 'DONE' in names
        # from the first picture sent to the page saying it is finished: the log clock gives the first part, the page the rest
        first = next((l['t'] for l in L if 'in' in l['e'] and str(l['e']['in']).startswith('Done')), 0)
        total = (first - t0)/1000 + (got[names.index('DONE')][0] - got[0][0] if done else 0)
        R[mode].append((done, total, s.get('turns'))); print(mode, 'finished' if done else f'FAILED {names}', f'{total:.1f} s', s.get('turns'), 'looks', '| named', sum('named' in l['e'] for l in L), tmp, flush=True)
for m, v in R.items(): ok = [x for x in v if x[0]]; print(m, f'{len(ok)} of {len(v)} finished, median {st.median(x[1] for x in ok):.1f} s, {st.median(x[2] for x in ok):.0f} looks' if ok else 'none finished')
