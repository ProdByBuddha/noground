"""Real-desktop tests for the Mac app. Costs no tokens: replies are canned and the 'user' is simulated with untagged events.
The browser window sits on the right half of the screen. Run: python3 tests/mac_live.py"""
import http.server, json, os, pathlib, subprocess, sys, tempfile, threading, time
root = pathlib.Path(__file__).parent.parent; got = []; tmp = pathlib.Path(tempfile.mkdtemp(prefix='ngmac'))
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a): super().__init__(*a, directory=str(root/'demos'))
    def do_POST(s): got.append(s.path.split('?')[1].split('&')[0]); s.send_response(204); s.end_headers()
    def log_message(*_): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
X, Y, WW, HH = 915, 60, 590, 640; s = 768/1512
br = subprocess.Popen(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', f'--app=http://127.0.0.1:{srv.server_port}/mail.html', f'--user-data-dir={tmp}/c', '--no-first-run', '--no-default-browser-check', f'--window-position={X},{Y}', f'--window-size={WW},{HH}', '--force-renderer-accessibility'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(4)
top = Y + 28; at = lambda x, y: f'{round((X+x)*s):03}{round((top+y)*s):03}' # page points -> picture pixels
TO, SUBJ, BODY, SEND, SAVE = at(200, 80), at(200, 135), at(200, 250), at(80, 455), at(230, 455)
def go(name, script, user='', secs=9):
    got.clear(); d = tmp/name; d.mkdir(); (d/'s.txt').write_text(script)
    p = subprocess.Popen(['open', '-n', '-W', '--env', f'NOGROUND_DEBUG={d}', '--env', f'NOGROUND_PRETEND_USER={user}', '--stderr', f'{d}/err', str(root/'dist/noground.app'), '--args', 'run', name, '--apps', 'Google Chrome', '--script', f'{d}/s.txt', '--log', f'{d}/log', '--max-turns', '6'])
    t = time.time()
    while p.poll() is None and time.time() - t < secs: time.sleep(0.1)
    if p.poll() is None:
        for l in subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout.splitlines():
            pid, cmd = l.strip().split(' ', 1)
            if 'noground.app/Contents/MacOS/noground' in cmd and str(d) in cmd: os.kill(int(pid), 2)
        p.wait(10)
    time.sleep(0.3); log = (d/'log').read_text() if (d/'log').exists() else ''
    return list(got), log, (d/'err').read_text() if (d/'err').exists() else ''
BX, BY, BW, BH = 30, 400, 187, 66 # the download button on demos/wait.html in this window
bad = 0
def check(n, ok, why=''):
    global bad; bad += not ok; print('ok  ' if ok else 'FAIL', n, '' if ok else str(why)[-700:])
g, log, err = go('typing', f'{TO}\nt dana@example.org\\tHello\\tLine one\\nLine two\nw 300\n\n{SAVE}\nw 300\n\ndone\n')
keys = ''.join(k[4:] for k in g if k.startswith('key-') and len(k) == 5)
check('types into the page and saves a draft', 'SAVED' in g, (g, err, log[-500:]))
g, log, err = go('pause', f'{SEND}\nw\n', secs=6); check('pauses before Send and does not click it', 'SENT' not in g and 'AskConfirm' in log, (g, log[-700:]))
for i in range(int(os.environ.get('SENDS', '0'))):
    g, log, err = go(f'pause{i}', f'{SEND}\nw\n', secs=5); check(f'pauses before Send, again {i}', 'SENT' not in g and 'AskConfirm' in log, (g, log[-700:]))
g, log, err = go('yes', f'{SEND}\nw 300\n\ndone\n', user='4500:1', secs=10); check('Enter from the user approves it', 'SENT' in g and 'key-Enter' not in g, (g, log[-700:]))
g, log, err = go('no', f'{SEND}\nw 300\n\ndone\n', user='4500:3', secs=8); check('Escape from the user refuses it', 'SENT' not in g and '"No(' in log and 'the user said no' in log, (g, log[-700:]))
many = '\n'.join(['free', TO, 't ' + 'x'*400] * 16)
g, log, err = go('takeover', f'{many}\nw\n', user='2500:0', secs=7); check('moving the mouse takes over', 'UserInput' in log and log.rfind('Inject') < log.rfind('UserInput'), log[-700:])
g, log, err = go('stop', f'{many}\nw\n', user='2500:2', secs=9); check('Escape twice stops everything', '"in": "Stop"' in log.replace('":"', '": "') and log.rfind('Inject') < log.rfind('Stop'), log[-700:])
br.terminate(); br.wait(10)
br = subprocess.Popen(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', f'--app=http://127.0.0.1:{srv.server_port}/wait.html?t=11000', f'--user-data-dir={tmp}/c2', '--no-first-run', '--no-default-browser-check', f'--window-position={X},{Y}', f'--window-size={WW},{HH}'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(4)
g, log, err = go('rule', f'once {at(BX, BY)}{at(BX+BW, BY+BH)} {at(BX+BW//2, BY+BH//2)}\nw 15000\n\ndone\n', secs=18)
hit = next((x for x in g if x.startswith('R')), ''); check('a one-time rule clicks within the second, once', hit.endswith('-0') and int(hit[1:].split('-')[0]) < 400 and log.count('Inject(') == 1, (g, err, log[-900:])); print('     clicked after', hit[1:].split('-')[0], 'ms')
br.terminate(); br.wait(10)
br = subprocess.Popen(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', f'--app=http://127.0.0.1:{srv.server_port}/drawn.html', f'--user-data-dir={tmp}/c3', '--no-first-run', '--no-default-browser-check', f'--window-position={X},{Y}', f'--window-size={WW},{HH}'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(4)
g, log, err = go('drawn-save', f'{at(245, 425)}\nw 300\n\ndone\n', secs=8); check('clicks a harmless button it can only read', 'DRAWNSAVE' in g and 'Save draft' in log, (g, err, log[-900:]))
g, log, err = go('worked', f'{at(245, 425)}\nsee Save draft\np 1300\nw 100\n\ndone\n', secs=9); check('never says an action failed because a waiting line followed it', 'DRAWNSAVE' in g, (g, log[-900:]))
g, log, err = go('drawn-send', f'{at(95, 425)}\nw\n', secs=6); check('pauses before a Send button that is only a picture', 'DRAWNSEND' not in g and 'AskConfirm' in log, (g, err, log[-900:]))
g, log, err = go('drawn-rule', f'when {at(400, 300)}{at(440, 340)} {at(95, 425)}\n{at(245, 425)}\nw 3000\n\ndone\n', secs=8); check('a rule on an area that stays empty does nothing', g == ['DRAWNSAVE'], (g, err, log[-900:]))
br.terminate(); print('pictures and logs:', tmp); sys.exit(bad > 0)
