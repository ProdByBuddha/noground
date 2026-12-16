"""Cuts the dinosaur film from a scripts/game.py recording, drawing the exact boxes Claude chose. scripts/dino_cut.py RUN_FOLDER OUT.mp4 [MUSIC]
Cut times are for the recording of December 16, 2026; change S for a new take."""
import json, subprocess, sys, pathlib, io, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
root = pathlib.Path(__file__).parent.parent; TALL = '--tall' in sys.argv; argv = [a for a in sys.argv if a != '--tall']; d, out = pathlib.Path(argv[1]), argv[2]; music = argv[3] if len(argv) > 3 else None
W, H, FPS = (1080, 1920, 60) if TALL else (1920, 1080, 60); O, PAPER, INK, DIM = (255, 77, 0), (244, 241, 234), (11, 11, 14), (168, 164, 156)
F = lambda s: ImageFont.truetype(str(root/'media/Poppins-SemiBold.ttf'), s); M = lambda s: ImageFont.truetype('/System/Library/Fonts/Menlo.ttc', s)
S = [(8.0, 10.5, 'Claude plays the Chrome dinosaur game.', 'Game 1: it crashes at 47.'),
     (13.7, 20.0, 'So it writes a rule.', 'When something enters this box, jump.'),
     (59.5, 62.5, 'The game speeds up, so it moves the box.', 'Then a bird gets it at 534.'),
     (65.7, 68.2, 'So it adds a second rule.', 'When a bird enters this one, duck.'),
     (116.9, 120.0, 'And it ducks.', ''),
     (127.2, 134.6, 'Night turns to day. The rules still hold.', ''),
     (145.0, 151.2, 'Past 1,000, and still running.', 'Claude keeps moving the boxes as it speeds up.')]
ov = [json.loads(l) for l in open(d/'overlay.jsonl')]; lg = [json.loads(l) for l in open(d/'log.jsonl')]
start = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=start_time', '-of', 'csv=p=0', str(d/'video.mkv')], capture_output=True, text=True).stdout)
wrote = [x for x in ''.join(l['e'].get('delta', '') if 'delta' in l['e'] else '\n' if 'send' in l['e'] else '' for l in lg).split('\n') if x.startswith('when ') and ' k ' in x]
rules = [l for l in lg if 'rule' in l['e'] and 'box' in l['e']]; assert len(wrote) == len(rules), (len(wrote), len(rules))
for r, w in zip(rules, wrote): assert w.endswith(r['e']['does']); r['e']['line'] = w
off = next(o['t'] for o in ov if 'box' in o['v']) - rules[0]['t']; V = lambda ms: ms/1000 - start
# the rules that are on from each moment, in the order Claude wrote them (a new reply replaces the old set)
sets = []
for r in rules:
    t = V(r['t'] + off)
    if sets and t - sets[-1][0] < 0.6: sets[-1][1].append(r['e'])
    else: sets.append((t, [r['e']]))
fired = [(V(o['t']), o['v']['does']) for o in ov if 'fired' in o['v']]
logo = Image.open(io.BytesIO(subprocess.run(['rsvg-convert', '-w', '250', str(root/'media/logo/noground-logo.svg')], capture_output=True, check=True).stdout)).convert('RGBA')
# The vertical cut shows the left part of the game large, with the score enlarged above it.
Y0, CH, CW = (300, 300, 860) if TALL else (180, 460, 1600); K = W/CW; GY = 760 if TALL else 285; GH = round(CH*K); X0 = 60 if TALL else 80
SX, SY, SW, SH = 1040, 235, 540, 64
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-crf', '16', '-preset', 'medium', '-pix_fmt', 'yuv420p', '/tmp/dino-silent.mp4'], stdin=subprocess.PIPE)
def wrap(q, head, sub):
    y = 250
    for t, f, c, h in ((head, F(72), PAPER, 88), (sub, F(42), DIM, 56)):
        line = ''
        for w in t.split() + [None]:
            if w is None or q.textlength((line + ' ' + w).strip(), f) > W - 120: q.text((X0, y), line, c, f); y += h; line = w or ''
            else: line = (line + ' ' + w).strip()
        y += 14
def words(does): k = does.split()[1].split('~')[0]; return {'space': 'jump', 'down': 'duck'}[k]
n = 0
for a, b, head, sub in S:
    dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(d/'video.mkv'), '-filter_complex' if TALL else '-vf', f'setpts=PTS-STARTPTS,trim=start={a}:end={b},setpts=PTS-STARTPTS,fps={FPS},crop=1600:700:0:200,split[a][b];[a]crop={CW}:{CH}:0:{Y0-200},scale={W}:{GH}:flags=neighbor[g];[b]crop={SW}:{SH}:{SX}:{SY-200},scale={W}:128:flags=neighbor[s];[g][s]vstack' if TALL else f'setpts=PTS-STARTPTS,trim=start={a}:end={b},setpts=PTS-STARTPTS,fps={FPS},crop=1600:{CH}:0:{Y0},scale={W}:{GH}:flags=neighbor', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
    i = 0
    FH = GH + (128 if TALL else 0)
    while len(raw := dec.stdout.read(W*FH*3)) == W*FH*3:
        t = a + i/FPS; im = Image.new('RGB', (W, H), INK); g = Image.frombytes('RGB', (W, FH), raw); im.paste(g.crop((0, 0, W, GH)), (0, GY)); q = ImageDraw.Draw(im)
        if TALL: im.paste(g.crop((0, GH, W, FH)), (0, GY - 128))
        (wrap(q, head, sub) if TALL else (q.text((80, 70), head, PAPER, F(64)), q.text((80, 168), sub, DIM, F(38))))
        on = next((s for s in reversed(sets) if s[0] <= t), None)
        if on:
            new = min(1, max(0, (t - on[0])/0.25)); y = GY + GH + 38
            for r in on[1]:
                x, yy, w, h = r['box']; hot = any(0 <= t - f < 0.22 and c == r['does'] for f, c in fired)
                R = [x*K, GY + (yy - Y0)*K, (x + w)*K, GY + (yy + h - Y0)*K]
                if hot: g2 = Image.new('RGBA', im.size, (0, 0, 0, 0)); ImageDraw.Draw(g2).rectangle(R, fill=O + (110,)); im.paste(g2, (0, 0), g2); q = ImageDraw.Draw(im)
                q.rectangle(R, outline=O, width=6 if hot else 4); q.text((R[0], R[1] - 42), words(r['does']), O, F(30))
                q.text((X0, y), next(l for l in r['line'].split('\n')) if 'line' in r else r['does'], O if hot else PAPER, M(34)); y += 54
        else: q.text((X0, GY + GH + 38), 'no rules yet', DIM, M(34))
        im.paste(logo, ((W - 250)//2, 120) if TALL else (W - 250 - 80, H - 120), logo)
        for k, t in enumerate(['Real time, cut for length.', 'Boxes drawn in editing, exactly where Claude put them.'] if TALL else ['Real time, cut for length. Boxes drawn in editing, exactly where Claude put them.']): q.text((X0, (1530 + 42*k) if TALL else H - 74), t, DIM, F(30 if TALL else 25))
        enc.stdin.write(np.asarray(im).tobytes()); i += 1; n += 1
    dec.wait()
end = Image.new('RGB', (W, H), INK); q = ImageDraw.Draw(end)
big = Image.open(io.BytesIO(subprocess.run(['rsvg-convert', '-w', '900', str(root/'media/logo/noground-logo.svg')], capture_output=True, check=True).stdout)).convert('RGBA'); E0 = 700 if TALL else 340; end.paste(big, ((W - 900)//2, E0), big)
q.text((W/2, E0 + 350), 'Free and open source, for Mac and Linux', PAPER, F(48), anchor='mm'); q.text((W/2, E0 + 430), 'tcmartin.github.io/noground', O, F(40), anchor='mm')
for _ in range(int(2.6*FPS)): enc.stdin.write(np.asarray(end).tobytes()); n += 1
enc.stdin.close(); enc.wait(); secs = n/FPS
snd = ['-stream_loop', '-1', '-i', music] if music else []
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', '/tmp/dino-silent.mp4', *snd, '-map', '0:v', *(['-map', '1:a', '-t', str(secs), '-af', f'loudnorm=I=-15:TP=-1.5,afade=t=out:st={secs-1.2}:d=1.2', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000'] if music else []), '-c:v', 'copy', '-movflags', '+faststart', out], check=True); print(out, round(secs, 1))
