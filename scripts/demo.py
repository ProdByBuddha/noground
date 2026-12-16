"""Shoots one demo on the virtual Linux screen. Run on the Linux box: scripts/demo.py NAME [noground options]
Writes runs/demo-NAME/{video.mkv, overlay.jsonl, log.jsonl}. scripts/edit.py adds the counters and click marks afterwards."""
import http.server, json, os, pathlib, subprocess, sys, tempfile, threading, time
root = pathlib.Path(__file__).parent.parent; D = ':77'
DEMOS = {
 'chase': ('bench/arena.html?mode=moving&secs=20&size=70&speed=260', 'An orange circle moves around the dark area and jumps when clicked. Box it tightly with a hit line, max 5000 fires, for 24 seconds, so the program clicks it wherever it goes. Then w. Afterwards say done.', 34),
 'grid': ('bench/arena.html?mode=grid&n=84&size=58', 'Click every orange circle exactly once, all of them in one reply. Then say done.', 25),
 '2048': ('demos/2048.html', 'Play this 2048 game with the arrow keys. Keep the biggest tile in a bottom corner. Send about 8 to 12 moves per reply on one k line, use no w, and keep going until the biggest tile is at least 512 or the game is stuck, then say done.', 90),
 'paint': ('demos/paint.html', 'Draw a colourful sunset beach: a big sun touching the sea, sea with a few wave lines, sand, and a palm tree with a curved trunk and at least six leaves. Colours and brush sizes are on the left. Start your reply with free, and draw with long multi-point strokes. Use the huge brush to fill areas. Take at most 6 replies, then say done.', 100),
 'clock': ('demos/paint.html', 'Draw a wall clock that shows the real time right now, then make its second hand tick. Keys 1 to 8 pick a colour (1 black, 2 orange, 8 white) and a, s, d, f pick thin, mid, thick, huge, so use k lines for those instead of clicking. Start each reply with free. First reply: a big round face of at least 24 points, twelve hour marks, and correct hour and minute hands for the current time. Then the second hand: a thin orange line from the centre, short enough to stay clear of the marks and of nothing else. For each tick write: at N (N is the second it should show), then white (8) and size s over the old second hand, black hour and minute hands again if it crossed them, then orange (2) and size a for the new one at the right angle for second N. Write 45 ticks in that one reply, one for every second without a gap, starting about 5 seconds after the time in the status text. Then say done.', 95),
 'form': ('demos/form.html', 'Fill in this whole form from the note on the left, then submit it. Use one reply for all fields: click the first field, then type each value followed by a Tab, using t lines with \\t at the end. You are allowed to submit.', 60),
}
name = sys.argv[1]; page, task, limit = DEMOS[name]; out = root/'runs'/f'demo-{name}'; out.mkdir(parents=True, exist_ok=True)
for f in out.iterdir(): f.unlink()
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a): super().__init__(*a, directory=str(root))
    def do_POST(s): s.send_response(204); s.end_headers()
    def log_message(*_): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
env = dict(os.environ, DISPLAY=D)
br = subprocess.Popen(['/opt/google/chrome/chrome', '--ozone-platform=x11', '--disable-gpu', '--kiosk', f'--app=http://127.0.0.1:{srv.server_port}/{page}', f'--user-data-dir={tempfile.mkdtemp(prefix="ngdemo")}', '--no-first-run', '--disable-features=AutofillServerCommunication,AutofillEnableAccountWalletStorage', '--guest', '--no-default-browser-check', '--window-position=0,0', '--window-size=1600,900'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(4)
rec = subprocess.Popen(['docker', 'exec', '-i', 'noground-screen', 'ffmpeg', '-v', 'error', '-y', '-f', 'x11grab', '-draw_mouse', '1', '-framerate', '60', '-video_size', '1600x900', '-i', D, '-copyts', '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '14', '/tmp/video.mkv'], stdin=subprocess.PIPE)
time.sleep(1)
ng = subprocess.Popen([str(root/'target/release/noground'), 'run', task, '--apps', 'Google-chrome', '--record', str(out/'overlay.jsonl'), '--log', str(out/'log.jsonl')] + sys.argv[2:], env=env, stdin=subprocess.DEVNULL)
try: ng.wait(limit)
except subprocess.TimeoutExpired: ng.send_signal(2); ng.wait(5)
time.sleep(1.5)
rec.stdin.write(b'q'); rec.stdin.flush(); rec.wait(15); br.terminate()
subprocess.run(['docker', 'cp', '-q', 'noground-screen:/tmp/video.mkv', str(out/'video.mkv')], check=True)
print(out, (out/'video.mkv').stat().st_size)
