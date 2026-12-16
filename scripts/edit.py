"""Edits the launch film from raw demo footage. Every number on screen is read from noground's log or the test page.
Usage: scripts/edit.py [--tall] [--music FILE] OUT.mp4    Needs media/raw/demo-*/ from scripts/demo.py."""
import argparse, json, math, pathlib, subprocess
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
root = pathlib.Path(__file__).parent.parent
p = argparse.ArgumentParser(); p.add_argument('--tall', action='store_true'); p.add_argument('--only', help='one clip on its own, for example clock'); p.add_argument('--hook', action='store_true', help='short cut that opens on the action'); p.add_argument('--music'); p.add_argument('--still'); p.add_argument('out'); a = p.parse_args()
W, H = (1080, 1920) if a.tall else (1920, 1080); FPS = 60
O, PAPER, INK = (255, 77, 0), (244, 241, 234), (11, 11, 14)
F = lambda s: ImageFont.truetype(str(root/'media/Poppins-SemiBold.ttf'), s)
def svg(f, w): 
    b = subprocess.run(['rsvg-convert', '-w', str(w), str(root/'media/logo'/f)], capture_output=True, check=True).stdout
    import io; return Image.open(io.BytesIO(b)).convert('RGBA')
# clip, seconds before the first action to show, seconds to keep, headline, small print, speed label
S = [
 ('grid', 1.2, 3.4, '84 targets. One look.', 'It reads the screen once and writes every click.', 'BATCH'),
 ('chase', 1.0, 8.5, 'Then it writes its own reflex.', 'The model boxes the target. Local code clicks it wherever it goes.', 'REFLEX (set by model)'),
 ('form', 1.2, 5.4, '27 fields. All correct.', 'Read from the note, typed and submitted.', 'BATCH'),
 ('paint', 1.0, 14.6, 'It draws, too.', 'A real mouse, real strokes, no image generator.', 'BATCH'),
]
if a.hook: S = [('chase', 0.5, 8.0, 'One look. Then its own reflex.', S[1][4], S[1][5]), S[0], ('form', 0.8, 4.6, *S[2][3:])]
S += [('clock', 0.4, 2.4, 'It reads the clock and draws the time.', 'A real mouse, drawing in a paint app.', 'BATCH'), ('clock', -7.77, 15.5, 'Then it ticks. On the second.', 'One look for all 45 ticks, planned ahead.', 'BATCH')]
if a.only: S = [x for x in S if x[0] == a.only]
else: S = [x for x in S if x[0] != 'clock']
def load(n):
    d = root/'media/raw'/f'demo-{n}'; v = d/'video.mkv'
    t0 = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=start_time', '-of', 'csv=p=0', str(v)], capture_output=True, text=True).stdout)
    ev = [json.loads(l) for l in open(d/'overlay.jsonl')]
    return v, [(e['t']/1000 - t0, e['v']) for e in ev]
def reader(v, start, dur):
    c = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(v), '-vf', f'setpts=PTS-STARTPTS,fps={FPS},trim=start={start}:duration={dur},setpts=PTS-STARTPTS,format=rgb24', '-f', 'rawvideo', '-'], stdout=subprocess.PIPE)
    while len(b := c.stdout.read(1600*900*3)) == 1600*900*3: yield np.frombuffer(b, np.uint8).reshape(900, 1600, 3)
ease = lambda x: 1 - (1 - min(max(x, 0), 1))**3
import tempfile; TMP = tempfile.mkdtemp(prefix='ngedit') + '/silent.mp4'; enc = None
def put(im):
    global enc
    if a.still: return
    if enc is None: enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', TMP], stdin=subprocess.PIPE)
    enc.stdin.write(np.asarray(im.convert('RGB')).tobytes()); put.n += 1
put.n = 0
def centre(d, y, s, f, c): d.text(((W - d.textlength(s, font=f))/2, y), s, font=f, fill=c)
def fit(d, s, size):
    while d.textlength(s, font=F(size)) > W - 100: size -= 2
    return F(size)
def card(secs, draw):
    for i in range(int(secs*FPS)): im = Image.new('RGB', (W, H), INK); draw(im, ImageDraw.Draw(im), i/FPS); put(im)
logo = svg('noground-logo.svg', 900 if a.tall else 1000); mark = svg('noground-mark.svg', 64)
def opening(im, d, t):
    k = ease(t/0.5); l = logo.copy(); l.putalpha(l.getchannel('A').point(lambda v: int(v*k)))
    im.paste(l, ((W - l.width)//2, int(H*0.36 + (1-k)*60)), l)
    if t > 0.55: c = tuple(int(INK[i] + (PAPER[i]-INK[i])*ease((t-0.55)/0.4)) for i in range(3)); s = 'Claude, using a computer at full speed.'; centre(d, int(H*0.36) + l.height + 50, s, fit(d, s, 46), c)
def scene(n, lead, dur, head, sub, label):
    v, ev = load(n); taps = [(t, e) for t, e in ev if 'tap' in e]; t1 = taps[0][0]; start = max(0, t1 - lead)
    huds = [(t, e['hud']) for t, e in ev if 'hud' in e]
    sw = W if a.tall else 1520; sh = sw*900//1600; sx = (W - sw)//2; sy = (H - sh)//2 if a.tall else 138
    last = None
    for i, fr in enumerate(reader(v, start, dur)):
        t = start + i/FPS; fr = fr.copy(); ov = fr.copy()
        for tt, e in taps:
            g = (t - tt)/0.4
            if 0 <= g < 1:
                x, y = map(int, e['tap']); r = int(10 + 26*ease(g)); col = PAPER if 'REFLEX' in e['label'] else O
                cv2.circle(ov, (x, y), r, col, 4, cv2.LINE_AA)
        fr = cv2.addWeighted(ov, 0.85, fr, 0.15, 0)
        im = Image.new('RGB', (W, H), INK); sim = Image.fromarray(fr); sim = sim if sw == 1600 else sim.resize((sw, sh), Image.LANCZOS); im.paste(sim, (sx, sy)); d = ImageDraw.Draw(im)
        k = ease(i/FPS/0.35); hy = (sy - 250) if a.tall else 26
        im.paste(mark, (sx if not a.tall else (W - 64)//2, hy - (90 if a.tall else -8)), mark)
        if a.tall: centre(d, hy + int((1-k)*20), head, fit(d, head, 68), PAPER); centre(d, hy + 100, sub, fit(d, sub, 34), (170, 166, 158))
        else: d.text((sx + 84, hy - 4 + int((1-k)*16)), head, font=F(50), fill=PAPER); d.text((sx + 86, hy + 62), sub, font=F(26), fill=(170, 166, 158))
        done = sum(e['label'] != '' for tt, e in taps if tt <= t); sec = sum(1 for tt, e in taps if t - 1 < tt <= t); el = max(0, t - t1)
        acts = {'form': 'fields and clicks', 'paint': 'actions', 'clock': 'strokes'}.get(n, 'clicks')
        h = next((h for tt, h in reversed(huds) if tt <= t), None); looks = h['turns'] if h else 0
        if n == 'form': done = h['actions'] if h else 0
        by = sy + sh + (40 if a.tall else 14); bits = [(label, O), (f'{done} actions' if n == 'form' else f'{done} {acts}', PAPER), (f'{looks} look' + ('' if looks == 1 else 's'), PAPER), ('real time', (170, 166, 158))]
        f = F(34 if a.tall else 32)
        if a.tall:
            tw = sum(d.textlength(s, font=f) for s, _ in bits) + 40*(len(bits)-1); f = F(int(34*min(1, (W-80)/tw))); x = (W - sum(d.textlength(s, font=f) for s, _ in bits) - 36*(len(bits)-1))/2
        else: x = sx
        for s, c in bits: d.text((x, by), s, font=f, fill=c); x += d.textlength(s, font=f) + (36 if a.tall else 48)
        last = im; put(im)
        if a.still and i == int(a.still): im.save(f'{a.out}-{n}.png'); return
def speeds(im, d, t):
    s = 'How fast is that?'; centre(d, int(H*0.13), s, fit(d, s, 64), PAPER)
    rows = [('noground, reflex set by the model', 1156, O), ('Skydive Fastest, as claimed by OpenAI', 300, (120, 117, 110)), ('noground, a fresh look before every click', 90, (244, 190, 160))]
    y = int(H*0.29); bw = W - (140 if a.tall else 500); x0 = 70 if a.tall else 250; gap = 190 if a.tall else 170
    for i, (n, v, c) in enumerate(rows):
        k = ease((t - 0.25 - i*0.25)/0.8); d.text((x0, y), n, font=F(32 if a.tall else 36), fill=PAPER); w = max(8, int((bw - 190)*v/1156*k)); d.rounded_rectangle((x0, y+56, x0+w, y+112), 10, fill=c); d.text((x0+w+20, y+58), 'over 300' if v == 300 else f'{int(v*k):,}', font=F(38), fill=PAPER); y += gap
    for j, s in enumerate(['Clicks per minute on a moving or jumping target. Different test pages,', 'and a reflex is local code running the model\'s instruction.']): centre(d, y + 24 + j*40, s, fit(d, s, 27), (170, 166, 158))
def closing(im, d, t):
    l = logo.resize((logo.width*3//4, logo.height*3//4), Image.LANCZOS); im.paste(l, ((W - l.width)//2, int(H*0.30)), l)
    y = int(H*0.30) + l.height + 50
    for s, c in [('Runs on the Claude subscription you already have.', PAPER), ('No API keys. Mac and Linux.', PAPER), ('Move your mouse to take over. Escape twice to stop.', (170, 166, 158)), ('An independent project. Not affiliated with Anthropic or OpenAI.', (120, 117, 110))]: centre(d, y, s, fit(d, s, 42), c); y += 66
if not a.hook and not a.only: card(1.9, opening)
for s in S: scene(*s)
if a.still:
    for n, f, t in (('open', opening, 1.8), ('speed', speeds, 3), ('close', closing, 1)): im = Image.new('RGB', (W, H), INK); f(im, ImageDraw.Draw(im), t); im.save(f'{a.out}-{n}.png')
    raise SystemExit
if not a.only: card(5.2, speeds)
card(2.6 if a.hook or a.only else 3.6, closing)
enc.stdin.close(); enc.wait(); secs = put.n/FPS
m = ['-stream_loop', '-1', '-i', a.music, '-t', str(secs), '-af', f'loudnorm=I=-15:TP=-1.5,afade=t=out:st={secs-1.2}:d=1.2', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000'] if a.music else ['-an']
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', TMP] + m[:4] + ['-map', '0:v'] + (['-map', '1:a'] if a.music else []) + m[4:] + ['-c:v', 'copy', '-movflags', '+faststart', a.out], check=True)
print(a.out, round(secs, 1), 's')
