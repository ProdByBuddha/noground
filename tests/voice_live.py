"""Voice, end to end on a Mac: a recording plays into the on-device recognizer, Claude acts on what it hears.
Usage: python3 tests/voice_live.py RECORDING.aiff [noground options, such as --ears apple]   Uses a few turns of your Claude plan."""
import http.server, json, os, pathlib, subprocess, sys, tempfile, threading, time
root = pathlib.Path(__file__).parent.parent; got = []; tmp = pathlib.Path(tempfile.mkdtemp(prefix='ngvoice'))
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a): super().__init__(*a, directory=str(root/'demos'))
    def do_POST(s): got.append((time.time(), s.path.split('?')[1].split('&')[0])); s.send_response(204); s.end_headers()
    def log_message(*_): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
br = subprocess.Popen(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', f'--app=http://127.0.0.1:{srv.server_port}/mail.html', f'--user-data-dir={tmp}/c', '--no-first-run', '--no-default-browser-check', '--window-position=915,60', '--window-size=590,640', '--force-renderer-accessibility'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(4)
subprocess.run(['afconvert', '-f', 'WAVE', '-d', 'LEI16@16000', '-c', '1', sys.argv[1], f'{tmp}/in.wav'], check=True)
p = subprocess.Popen(['open', '-n', '-W', '--env', f'NOGROUND_VOICE_FILE={tmp}/in.wav', '--stderr', f'{tmp}/err', str(root/'dist/noground.app'), '--args', 'run', '--listen', '--apps', 'Google Chrome', '--log', f'{tmp}/log', *sys.argv[2:]])
t = time.time()
while time.time() - t < float(os.environ.get('SECS', 60)) and p.poll() is None and '"Stop"' not in ((tmp/'log').read_text() if (tmp/'log').exists() else ''): time.sleep(0.2)
time.sleep(1)
for l in subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout.splitlines():
    pid, cmd = l.strip().split(' ', 1)
    if 'noground.app/Contents/MacOS/noground' in cmd and str(tmp) in cmd: os.kill(int(pid), 2)
p.wait(10); br.terminate()
print((tmp/'err').read_text().strip() if (tmp/'err').exists() else ''); print('page saw:', [g[1] for g in got])
L = [json.loads(l) for l in open(tmp/'log')]
for l in L:
    e = l['e']; s = json.dumps(e)
    if any(k in s for k in ('"in": "Steer', '"in": "Draft', '"in": "Commit', '"send"', '"delta"', 'Inject', '"in": "Stop', '"in": "Yes', '"in": "No', 'AskConfirm', 'Finished', 'dead')): print(l['t'], s[:170])
