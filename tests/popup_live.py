"""Linux, no tokens: canned replies type into a form while a pop-up takes the keyboard. What ends up in the pop-up?
Usage: NG_DISPLAY=:78 tests/popup_live.py BINARY"""
import http.server, json, os, pathlib, subprocess, sys, tempfile, threading, time
root = pathlib.Path(__file__).parent.parent; got = []
PAGE = '''<!doctype html><meta charset=utf-8><body style="font:24px system-ui;margin:60px;background:#F4F1EA"><input id=a style="width:600px;font:24px system-ui"><div id=m style="display:none;position:fixed;inset:120px 500px 200px 500px;background:#fff;border:3px solid #000;padding:40px">Allow access to your files?<br><br><input id=b style="width:400px;font:24px system-ui"></div>
<script>a.oninput=()=>{if(!window.s){s=1;setTimeout(()=>{m.style.display='block';b.focus()},POP)}};setInterval(()=>fetch('/r',{method:'POST',body:JSON.stringify({a:a.value,b:b.value})}),200)</script>'''
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s): s.send_response(200); s.send_header('Content-Type', 'text/html'); s.end_headers(); s.wfile.write(PAGE.replace('POP', str(POP)).encode())
    def do_POST(s): got.append(json.loads(s.rfile.read(int(s.headers['Content-Length'])))); s.send_response(204); s.end_headers()
    def log_message(*_): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
env = dict(os.environ, DISPLAY=os.environ.get('NG_DISPLAY', ':77')); bad = 0
for POP, want in ((900, 'stops'), (1700, 'stops'), (99999, 'finishes')):
    got.clear(); tmp = tempfile.mkdtemp(prefix='ngpop')
    br = subprocess.Popen(['/opt/google/chrome/chrome', '--ozone-platform=x11', '--disable-gpu', '--kiosk', f'--user-data-dir={tmp}', '--no-first-run', '--guest', '--no-default-browser-check', f'http://127.0.0.1:{srv.server_port}/'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(6)
    f = pathlib.Path(tmp)/'s.txt'; f.write_text('144034\n' + ''.join(f't word{i} \np 300\n' for i in range(12)) + 'w 300\n\nw 300\n\ndone\n')
    subprocess.run([sys.argv[1], 'run', 'test', '--apps', 'Google-chrome', '--script', str(f), '--log', f'{tmp}/log'], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40); time.sleep(.5)
    br.terminate(); br.wait(10); r = got[-1]; log = open(f'{tmp}/log').read(); n = len(r['b'].split())
    ok = (n <= 1 and 'something new appeared' in log) if want == 'stops' else (len(r['a'].split()) == 12 and 'surprise' not in log)
    bad += not ok; print('ok  ' if ok else 'FAIL', f'pop-up after {POP} ms: {len(r["a"].split())} words in the form, {n} words went into the pop-up')
sys.exit(bad > 0)
