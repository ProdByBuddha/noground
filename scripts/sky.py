"""Films one Skydive-style demo on the private Linux screen. scripts/sky.py NAME [extra noground options]
The spoken lines are computer speech, fed to the real recognizer through a stand-in microphone. Saves runs/sky/NAME-TIME/."""
import http.server, json, os, pathlib, shutil, subprocess, sys, tempfile, threading, time
root = pathlib.Path(__file__).parent.parent; sys.path.insert(0, str(root/'scripts')); from sky_demos import DEMOS
D = ':77'; name = sys.argv[1]; C = DEMOS[name]; out = root/'runs/sky'/f'{name}-{time.strftime("%m%d-%H%M%S")}'; out.mkdir(parents=True); mic = out/'mic'; mic.mkdir(); voice = root/'runs/sky-voice'/name; env = dict(os.environ, DISPLAY=D)
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a): super().__init__(*a, directory=str(root))
    def do_POST(s):
        with open(out/'page.jsonl', 'a') as f: f.write(json.dumps({'t': time.time()*1000, 'v': s.path}) + '\n')
        s.send_response(204); s.end_headers()
    def log_message(*_): pass
    def do_GET(s): # films need answers to 'give me only this part', or the player cannot jump
        f = pathlib.Path(s.translate_path(s.path)); r = s.headers.get('Range', '')
        if not r.startswith('bytes=') or not f.is_file(): return super().do_GET()
        n = f.stat().st_size; a, b = (r[6:].split(',')[0].split('-') + [''])[:2]; a = int(a or 0); b = min(int(b or n - 1), n - 1)
        s.send_response(206); s.send_header('Content-Type', s.guess_type(str(f))); s.send_header('Accept-Ranges', 'bytes'); s.send_header('Content-Range', f'bytes {a}-{b}/{n}'); s.send_header('Content-Length', str(b - a + 1)); s.end_headers()
        with open(f, 'rb') as h:
            h.seek(a); left = b - a + 1
            try:
                while left and (c := h.read(min(left, 1 << 18))): s.wfile.write(c); left -= len(c)
            except (BrokenPipeError, ConnectionResetError): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
br = None
if 'url' in C:
    u = C['url'] if '://' in C['url'] else f'http://127.0.0.1:{srv.server_port}/{C["url"]}'
    br = subprocess.Popen(['/opt/google/chrome/chrome', '--ozone-platform=x11', '--disable-gpu', '--kiosk', '--guest', f'--user-data-dir={tempfile.mkdtemp(prefix="ngsky")}', '--no-first-run', '--no-default-browser-check', '--disable-background-timer-throttling', '--autoplay-policy=no-user-gesture-required', '--window-position=0,0', '--window-size=1600,900', f'--force-device-scale-factor={C.get("zoom", 1)}', u], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
if 'start' in C: subprocess.run(C['start'], shell=True, check=True, cwd=root, env=env)
time.sleep(C.get('load', 6))
cmd = [str(root/'target/release/noground'), 'run', C['task'], '--apps', C.get('apps', 'Google-chrome'), '--record', str(out/'overlay.jsonl'), '--log', str(out/'log.jsonl'), *C.get('opts', []), *sys.argv[2:]]
if C.get('say'): cmd += ['--listen', '--ears', 'parakeet-cuda']; env.update(NG_MIC=str(mic), PATH=f'{root}/scripts/fakemic:' + env['PATH'], HF_HOME=os.path.expanduser('~/Projects/noground-voice/hf'), HF_HUB_OFFLINE='1')
rec = subprocess.Popen(['docker', 'exec', '-i', 'noground-screen', 'ffmpeg', '-v', 'error', '-y', '-f', 'x11grab', '-draw_mouse', '1', '-framerate', '60', '-video_size', '1600x900', '-i', D, '-copyts', '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '14', '/tmp/video.mkv'], stdin=subprocess.PIPE)
time.sleep(1); err = open(out/'err.txt', 'w'); ng = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=err, stderr=err)
read = lambda f: [json.loads(l) for l in open(out/f).read().split('\n')[:-1]] if (out/f).exists() else []
def wait(what, secs):
    t = time.time()
    while time.time() - t < secs and ng.poll() is None:
        if what(): return True
        time.sleep(0.05)
    print('waited too long', file=sys.stderr); return False
said = lambda: read('mic/said.jsonl')
def heard(): return next((o['t'] for o in read('overlay.jsonl') if o['t'] > ended*1000 and o['v'].get('caption', '').startswith('\u201c')), None)
if C.get('say'):
    wait(lambda: 'listening with' in (out/'err.txt').read_text(), 90); ended = time.time() + 1
    for i, (when, words) in enumerate(C['say']):
        if isinstance(when, (int, float)): time.sleep(max(0, ended + when - time.time()))
        elif when == 'ask': wait(lambda: any('ask' in o['v'] and o['t'] > ended*1000 for o in read('overlay.jsonl')), 45); time.sleep(1.6)
        else:
            s = float(when.split()[1]); wait(heard, 8)
            def settled(): # the line was heard, Claude answered it, and nothing has been written since
                L = read('log.jsonl'); o = next(x['t'] for x in read('overlay.jsonl') if x['v'].get('hud', {}).get('turns') == 1) - next(l['t'] for l in L if 'send' in l['e']); h = heard(); R = [l['t'] + o for l in L if 'delta' in l['e'] and l['t'] + o > h]
                k = max([n for n, l in enumerate(L) if 'send' in l['e']]); last = ''.join(l['e'].get('delta', '') for l in L[k:]) or ''.join(l['e'].get('delta', '') for l in L[max([n for n, l in enumerate(L[:k]) if 'send' in l['e']], default=0):k])
                return R and time.time()*1000 - R[-1] > s*1000 and last.strip().split('\n')[-1] == 'w' # a plain w means Claude is waiting for you
            wait(settled, 60)
        shutil.copy(voice/f'{i:02}-mic.wav', mic/'tmp'); (mic/'tmp').rename(mic/'next.wav'); wait(lambda: len(said()) > i, 5); e = said()[-1]; ended = e['t']/1000 + e['secs']
        time.sleep(max(0, ended - time.time()))
try: ng.wait(C.get('tail', 10))
except subprocess.TimeoutExpired:
    ng.send_signal(2)
    try: ng.wait(8)
    except subprocess.TimeoutExpired: ng.kill()
time.sleep(1); rec.stdin.write(b'q'); rec.stdin.flush(); rec.wait(30)
if br: br.terminate()
if 'stop' in C: subprocess.run(C['stop'], shell=True, cwd=root, env=env)
subprocess.run(['docker', 'cp', '-q', 'noground-screen:/tmp/video.mkv', str(out/'video.mkv')], check=True); print(out)
