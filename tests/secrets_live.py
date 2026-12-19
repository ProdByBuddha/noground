"""Real-desktop test on a Mac: password fields never reach the pictures sent to the model. Costs no tokens: replies are canned.
Each page paints its field bright green, and every picture noground saved is searched for that green.
Needs Screen Recording and Accessibility for dist/noground.app. Run: python3 tests/secrets_live.py"""
import http.server, os, pathlib, subprocess, sys, tempfile, threading, time
from PIL import Image
root = pathlib.Path(__file__).parent.parent; tmp = pathlib.Path(tempfile.mkdtemp(prefix='ngsecret'))
STYLE = '<style>body{background:#fff;font:20px sans-serif;margin:30px} input{display:block;margin:20px 0;width:420px;height:90px;font-size:40px;border:0;background:#00ff00;color:#00ff00}</style>'
PAGES = {
    # The password field has focus.
    'focused': '<input type=password value="hunter2hunter2" autofocus>',
    # The same field as plain text: the control, so a green-free picture means something.
    'plain': '<input type=text value="hunter2hunter2" autofocus>',
    # Focus is in a search box; the password field is elsewhere on the page.
    'unfocused': '<input type=search value="" autofocus style="background:#ddd"><input type=password value="hunter2hunter2">',
    # The page reveals the password a moment after load, as a "show password" button does.
    'revealed': '<input id=p type=password value="hunter2hunter2" autofocus><script>setTimeout(()=>p.type="text",1500)</script>',
}
for k, v in PAGES.items(): (tmp/f'{k}.html').write_text(f'<!doctype html>{STYLE}{v}')
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a): super().__init__(*a, directory=str(tmp))
    def log_message(*_): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
X, Y, WW, HH = 915, 60, 590, 640

def green(path):
    """How many clearly green pixels a picture has."""
    im = Image.open(path).convert('RGB')
    return sum(1 for r, g, b in im.getdata() if g > r + 60 and g > b + 60)

def go(name, script, secs):
    d = tmp/name; d.mkdir(); (d/'s.txt').write_text(script)
    p = subprocess.Popen(['open', '-n', '-W', '--env', f'NOGROUND_DEBUG={d}', '--stderr', f'{d}/err', str(root/'dist/noground.app'), '--args', 'run', name, '--apps', 'Google Chrome', '--script', f'{d}/s.txt', '--log', f'{d}/log', '--max-turns', '6'])
    t = time.time()
    while p.poll() is None and time.time() - t < secs: time.sleep(0.1)
    if p.poll() is None: # stop only the noground started for this run: its command line names this run's own folder
        for l in subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout.splitlines():
            pid, cmd = l.strip().split(' ', 1)
            if cmd.startswith(str(root/'dist/noground.app/Contents/MacOS/noground')) and str(d) in cmd: os.kill(int(pid), 2)
        p.wait(10)
    time.sleep(0.3)
    return sorted(d.glob('look-*.jpg')), (d/'log').read_text() if (d/'log').exists() else '', (d/'err').read_text() if (d/'err').exists() else ''

bad = 0
def check(n, ok, why=''):
    global bad; bad += not ok; print('ok  ' if ok else 'FAIL', n, '' if ok else str(why)[-700:])
for page, script, secs, want in [('plain', 'w 300\n\ndone\n', 8, 'green'), ('focused', 'w 300\n\ndone\n', 8, 'none'), ('unfocused', 'w 300\n\ndone\n', 8, 'none'), ('revealed', 'w 3000\n\nw 300\n\ndone\n', 12, 'none')]:
    br = subprocess.Popen(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', f'--app=http://127.0.0.1:{srv.server_port}/{page}.html', f'--user-data-dir={tmp}/c-{page}', '--no-first-run', '--no-default-browser-check', f'--window-position={X},{Y}', f'--window-size={WW},{HH}'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(4)
    looks, log, err = go(page, script, secs)
    counts = [green(p) for p in looks]
    if want == 'green': check(f'{page}: the control field is seen ({counts} green pixels)', bool(looks) and all(c > 200 for c in counts), (looks, err, log[-500:]))
    else: check(f'{page}: no trace of the password field in {len(looks)} pictures ({counts})', bool(looks) and all(c < 20 for c in counts), (err, log[-500:]))
    br.terminate(); br.wait(10)
print('pictures and logs:', tmp); sys.exit(bad > 0)
