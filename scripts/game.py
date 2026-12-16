"""Plays a game on the private Linux screen and records it. scripts/game.py dino|tiles SECONDS [extra noground options]
Saves runs/game-NAME/: video.mkv, overlay.jsonl, log.jsonl and the last screen as end.png."""
import subprocess, sys, time, pathlib, os, tempfile, threading, http.server
root = pathlib.Path(__file__).parent.parent; D = os.environ.get('NG_DISPLAY', ':77'); BOX = os.environ.get('NG_SCREEN', 'noground-screen')
name, secs = sys.argv[1], float(sys.argv[2]); out = root/'runs'/f'game-{name}'; out.mkdir(parents=True, exist_ok=True)
for f in out.iterdir(): f.unlink()
TASK = {'dino': 'This is the Chrome dinosaur game. Play it and get the highest score you can. Press space to start and to jump over things. It speeds up as it goes. If you crash, press space or click the restart button, and use what you learned to get further. Never finish.',
 'trouble': 'Fill in the visitor pass from the note on the left and submit it. You are allowed to submit. Say done when the pass has been printed.',
 'wait': 'An export is running. The download button works for only one second once it is finished. Click Download as soon as it works, then say done.',
 'tiles': 'Play this falling tiles game and get the highest score you can. Read the rules on the right. It speeds up as it goes. If the game ends, press space and use what you learned to get further. Never finish.'}
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a): super().__init__(*a, directory=str(root))
    def do_POST(s): (out/'result.txt').write_text(s.path.split('?')[1].strip('&R')); s.send_response(204); s.end_headers()
    def log_message(*_): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = 'chrome://dino' if name == 'dino' else f'http://127.0.0.1:{srv.server_port}/demos/{name}.html{os.environ.get("Q", "")}'
env = dict(os.environ, DISPLAY=D)
br = subprocess.Popen(['/opt/google/chrome/chrome', '--ozone-platform=x11', '--disable-gpu', *(['--kiosk'] if name != 'dino' else []), f'--user-data-dir={tempfile.mkdtemp(prefix="nggame")}', '--no-first-run', *([] if name == 'dino' else ['--guest']), '--no-default-browser-check', '--disable-background-timer-throttling', '--window-position=0,0', '--window-size=1600,900', url], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(5)
if name == 'dino': # Chrome opens this page only when it is typed
    f = out/'open.txt'; f.write_text('k ctrl+l\nt chrome://dino\\np 1200\ndone\n')
    subprocess.run([str(root/'target/release/noground'), 'run', 'open the game', '--script', str(f), '--apps', 'Google-chrome'], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=20)
rec = None if os.environ.get('NOREC') else subprocess.Popen(['docker', 'exec', '-i', BOX, 'ffmpeg', '-v', 'error', '-y', '-f', 'x11grab', '-draw_mouse', '1', '-framerate', '60', '-video_size', '1600x900', '-i', D, '-copyts', '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '14', '/tmp/video.mkv'], stdin=subprocess.PIPE)
time.sleep(1)
ng = subprocess.Popen([os.environ.get('NOGROUND_BIN', str(root/'target/release/noground')), 'run', TASK[name], '--apps', 'Google-chrome', '--record', str(out/'overlay.jsonl'), '--log', str(out/'log.jsonl')] + sys.argv[3:], env=env, stdin=subprocess.DEVNULL)
try: ng.wait(secs)
except subprocess.TimeoutExpired: ng.send_signal(2); ng.wait(8)
if rec: rec.stdin.write(b'q'); rec.stdin.flush(); rec.wait(20)
br.terminate()
if not rec: sys.exit(print(out))
subprocess.run(['docker', 'cp', '-q', f'{BOX}:/tmp/video.mkv', str(out/'video.mkv')], check=True)
print(out)
