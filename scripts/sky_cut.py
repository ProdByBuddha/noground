"""Cuts one clip from a scripts/sky.py recording, wide and tall. scripts/sky_cut.py NAME RUN_FOLDER [--music FILE] [--still SECONDS]
Scenes and words are in sky_scenes.py. The spoken words shown are the words in sky_demos.py."""
import argparse, io, json, pathlib, subprocess, sys, tempfile, numpy as np
from PIL import Image, ImageDraw, ImageFont
root = pathlib.Path(__file__).parent.parent; sys.path.insert(0, str(root/'scripts')); from sky_scenes import SCENES; from sky_demos import DEMOS
p = argparse.ArgumentParser(); p.add_argument('name'); p.add_argument('run'); p.add_argument('--music', default=str(root/'media/audio/bed-2.wav')); p.add_argument('--still', type=float); p.add_argument('--only', choices=['wide', 'tall']); a = p.parse_args()
C = SCENES[a.name]; d = pathlib.Path(a.run); FPS = 60; O, PAPER, INK, DIM = (255, 77, 0), (244, 241, 234), (11, 11, 14), (168, 164, 156)
F = lambda s: ImageFont.truetype(str(root/'media/Poppins-SemiBold.ttf'), s)
R = lambda f: [json.loads(l) for l in open(d/f)] if (d/f).exists() else []
v0 = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=start_time', '-of', 'csv=p=0', str(d/'video.mkv')], capture_output=True, text=True).stdout); V = lambda ms: ms/1000 - v0
ov = [(V(o['t']), o['v']) for o in R('overlay.jsonl')]; said = [(V(s['t']), s['secs'], DEMOS[a.name]['say'][i][1], i) for i, s in enumerate(R('mic/said.jsonl'))]
import re
wrote = ''.join(l['e'].get('delta', '') if 'delta' in l['e'] else '\n' if 'send' in l['e'] else '' for l in R('log.jsonl'))
# noground 0.3.0 loses a corner that sits exactly on the right edge (x = 768), so corners are read from what Claude wrote: 768 wide stands for 1600
boxes = iter([[[int(c[:3])/0.48, int(c[3:])/0.48] for c in m] for m in re.findall(r'^box (\d{6})(\d{6}) ', wrote, re.M)])
notes = []  # what Claude drew on the screen: marks and boxes stay until the program clears them
for t, v in ov:
    if 'mark' in v: x, y = v['mark']; notes.append((t, [x - 22, y - 22, x + 22, y + 22], v.get('text', ''), True))
    if 'box' in v and 'text' in v: (x0, y0), (x1, y1) = next(boxes); notes.append((t, [x0, y0, x1, y1], v.get('text', ''), False))
svg = lambda f, w: Image.open(io.BytesIO(subprocess.run(['rsvg-convert', '-w', str(w), str(root/'media/logo'/f)], capture_output=True, check=True).stdout)).convert('RGBA')
ease = lambda x: 1 - (1 - min(max(x, 0), 1))**3
def wrap(q, s, f, w):
    L = ['']
    for x in s.split(): L = L[:-1] + [(L[-1] + ' ' + x).strip()] if q.textlength((L[-1] + ' ' + x).strip(), font=f) <= w else L + [x]
    return L
def cut(tall):
    W, H = (1080, 1920) if tall else (1920, 1080); side = C.get('side') and not tall; out = root/'media/final'/f'sky-{a.name}{"-tall" if tall else ""}.mp4'; logo = svg('noground-logo.svg', 230); big = svg('noground-logo.svg', 800 if tall else 900)
    tmp = tempfile.mkdtemp(prefix='ngsky'); enc = None if a.still is not None else subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-crf', '17', '-preset', 'medium', '-pix_fmt', 'yuv420p', f'{tmp}/v.mp4'], stdin=subprocess.PIPE)
    n = 0; sound = []; foot = C.get('cut', 'Real time, cut for length.') + (' The voice is computer speech.' if said else '') + (' ' + C['foot'] if C.get('foot') else '')
    # the picture fills the width (tall), the right side (side) or everything between two text bars
    bx, by, bw, bh = (0, 330, 1080, 1200) if tall else (800, 0, 1120, 1080) if side else (0, 110, 1920, 850)
    for k, s in enumerate(C['scenes']):
        t0, t1 = s['at']; x0, y0, x1, y1 = s.get('tall' if tall else 'wide') or C.get('tall' if tall else 'wide') or (0, 0, 1600, 900)
        z = min(bw/(x1-x0), bh/(y1-y0)); sw, sh = round((x1-x0)*z)//2*2, round((y1-y0)*z)//2*2; sx, sy = bx + (bw-sw)//2, by + (bh-sh)//2
        crop = f'crop={x1-x0}:{y1-y0}:{x0}:{y0},scale={sw}:{sh}:flags=lanczos'
        if tall and 'stack' in s: # two parts of the screen, one above the other
            H2 = [round(W*(e - c)/(b - a_))//2*2 for a_, c, b, e in s['stack']]; sw, sh = W, sum(H2); sx, sy = 0, by + (bh - sh)//2
            crop = f'split={len(H2)}' + ''.join(f'[i{n_}]' for n_ in range(len(H2))) + ';' + ''.join(f'[i{n_}]crop={b-a_}:{e-c}:{a_}:{c},scale={W}:{h_}:flags=lanczos[o{n_}];' for n_, ((a_, c, b, e), h_) in enumerate(zip(s['stack'], H2))) + ''.join(f'[o{n_}]' for n_ in range(len(H2))) + f'vstack={len(H2)}'
        for st, secs, words, i in said:
            if t0 - 0.05 <= st < t1: sound.append((n/FPS + st - t0, i))
        if a.still is not None and not t0 <= a.still < t1: continue
        dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(d/'video.mkv'), '-vf', f'setpts=PTS-STARTPTS,trim=start={t0 if a.still is None else a.still}:end={t1},setpts=PTS-STARTPTS,fps={FPS},{crop}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE); j = 0
        while len(raw := dec.stdout.read(sw*sh*3)) == sw*sh*3:
            t = (t0 if a.still is None else a.still) + j/FPS; im = Image.new('RGB', (W, H), INK); q = ImageDraw.Draw(im)
            if side: q.rectangle([bx, 0, W, H], fill=C.get('back', INK))
            im.paste(Image.frombytes('RGB', (sw, sh), raw), (sx, sy))
            tags = []
            for nt, (bx0, by0, bx1, by1), text, dot in notes:
                if not (C.get('notes') and nt <= t < s.get('clear', 1e9) and nt >= s.get('notes_from', 0)): continue
                g = ease((t - nt)/0.25); P = [max(sx + 3, sx + (bx0-x0)*z), max(sy + 3, sy + (by0-y0)*z), min(sx + sw - 4, sx + (bx1-x0)*z), min(sy + sh - 4, sy + (by1-y0)*z)]
                if P[2] < P[0] + 8 or P[3] < P[1] + 8: continue
                (q.ellipse if dot else lambda b, **o: q.rounded_rectangle(b, 10, **o))(P, outline=O, width=6)
                f = F(30); tw = q.textlength(text, font=f); cx, pw, ph = (P[0] + P[2])/2, P[2] - P[0], P[3] - P[1]
                # a label sits in the middle of a big box, low beside a narrow one, and under a small or flat one
                ly = P[1] + ph*(0.45 if pw > tw + 40 else 0.25 if ph > 5*pw else 0.72) if ph > 130 else P[3] + 8 if P[3] + 56 < sy + sh else P[1] - 54
                lx = min(max(sx + 6, P[0] + 12 if ph < 130 and pw > 3*tw/2 else cx - tw/2 - 12), sx + sw - tw - 34)
                if text and g > 0.3: tags.append((lx, ly, tw, text, f))
            for lx, ly, tw, text, f in tags: q.rounded_rectangle([lx, ly, lx + tw + 24, ly + 46], 8, fill=O, outline=INK, width=2); q.text((lx + 12, ly + 1), text, INK, f) # labels go over every box
            now = next((x for x in reversed(said) if t0 - 0.05 <= x[0] <= t + 0.05), None); now = now if now and t < now[0] + now[1] + s.get('hold', 2.4) else None; spoken = f'\u201c{now[2]}\u201d' if now else ''
            if tall:
                f = F(62); hl = wrap(q, s['head'], f, W - 80); y = 225 - 37*len(hl)
                for l in hl: q.text((W/2, y), l, PAPER, f, anchor='ma'); y += 76
                f = F(50); y = sy + sh + 36
                for l in wrap(q, spoken, f, W - 80)[:4]: q.text((W/2, y), l, O, f, anchor='ma'); y += 64
                L = wrap(q, foot, F(25), W - 120)
                for m, l in enumerate(L): q.text((W/2, H - 60 - 34*(len(L) - m)), l, DIM, F(25), anchor='ma')
                im.paste(logo, ((W-logo.width)//2, 50), logo)
            elif side:
                im.paste(logo, (60, 60), logo); y = 230
                for l in wrap(q, s['head'], F(72), 690): q.text((60, y), l, PAPER, F(72)); y += 88
                y = max(y + 50, 480)
                for l in wrap(q, spoken, F(50), 690)[:5]: q.text((60, y), l, O, F(50)); y += 66
                L = wrap(q, foot, F(24), 680)
                for m, l in enumerate(L): q.text((60, H - 50 - 34*(len(L) - m)), l, DIM, F(24))
            else:
                q.text((50, 22), s['head'], PAPER, F(50)); im.paste(logo, (W - logo.width - 50, 32), logo); f = F(40)
                while q.textlength(spoken, font=f) > W - 100: f = F(f.size - 2)
                q.text((50, by + bh + 8), spoken, O, f); q.text((50, H - 44), foot, DIM, F(22))
            if a.still is not None: im.save(f'{out}.png'); dec.kill(); print(f'{out}.png'); return
            enc.stdin.write(np.asarray(im).tobytes()); j += 1; n += 1
        dec.wait()
    end = Image.new('RGB', (W, H), INK); q = ImageDraw.Draw(end); cy = H//2 - 140; end.paste(big, ((W-big.width)//2, cy - 60), big)
    q.text((W/2, cy + 260), 'Free and open source, for Mac and Linux', PAPER, F(42 if tall else 46), anchor='mm'); q.text((W/2, cy + 335), 'tcmartin.github.io/noground', O, F(40), anchor='mm')
    if C.get('credit'):
        for m, l in enumerate(wrap(q, C['credit'], F(24), W - 160)): q.text((W/2, H - 140 + m*34), l, DIM, F(24), anchor='mm')
    for _ in range(int(1.8*FPS)): enc.stdin.write(np.asarray(end).tobytes()); n += 1
    enc.stdin.close(); enc.wait(); secs = n/FPS; voice = root/'runs/sky-voice'/a.name
    ins = sum([['-i', str(voice/f'{i:02}-cut.wav')] for _, i in sound], []); lay = ''.join(f'[{m+2}:a]adelay={int(at*1000)}:all=1,volume=1.6[s{m}];' for m, (at, _) in enumerate(sound))
    quiet = '*'.join([f'(1-0.65*between(t,{at-0.15:.2f},{at + next(s[1] for s in said if s[3] == i) + 0.2:.2f}))' for at, i in sound]) or '1'
    mix = f"[1:a]aresample=48000,loudnorm=I=-24:TP=-2,aresample=48000,volume='{quiet}':eval=frame[m];{lay}[m]{''.join(f'[s{m}]' for m in range(len(sound)))}amix=inputs={len(sound)+1}:normalize=0,alimiter=limit=0.75:level=0,afade=t=out:st={secs-1.2}:d=1.2[o]"
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', f'{tmp}/v.mp4', '-stream_loop', '-1', '-i', a.music, *ins, '-filter_complex', mix, '-map', '0:v', '-map', '[o]', '-t', str(secs), '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-movflags', '+faststart', str(out)], check=True); print(out, round(secs, 1), 's')
for t in (False, True):
    if a.only != ('wide' if t else 'tall'): cut(t)
